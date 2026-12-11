"""Accountability partner invite token and shared-goal progress helpers."""

from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.models.goal import Goal
from app.models.partner import PartnerInvite, Partnership
from app.services.goal_service import compute_goal_progress


def generate_invite_token() -> str:
    """Return a cryptographically secure URL-safe invite token."""
    return secrets.token_urlsafe(24)


_LOCAL_DEFAULTS = {"http://localhost:3000", "http://127.0.0.1:3000"}


def build_invite_url(token: str, request_origin: str | None = None) -> str:
    """Build the frontend shareable invite URL for a token.

    Uses `FRONTEND_BASE_URL` when explicitly configured. If it is still at the
    local development default and the request includes a valid `Origin` header,
    falls back to that origin so deployed frontends work even before setting
    `FRONTEND_BASE_URL`.
    """
    settings = get_settings()
    base = settings.FRONTEND_BASE_URL.rstrip("/")
    if base in _LOCAL_DEFAULTS and request_origin:
        origin = request_origin.strip().rstrip("/")
        if origin.startswith(("http://", "https://")):
            base = origin
    return f"{base}/partners/accept?token={token}"


def compute_invite_expiry(expires_in_days: int | None = None) -> datetime:
    """Return UTC expiration timestamp for a partner invite."""
    settings = get_settings()
    days = expires_in_days if expires_in_days is not None else settings.PARTNER_INVITE_EXPIRE_DAYS
    return datetime.now(timezone.utc) + timedelta(days=days)


def is_invite_expired(invite: PartnerInvite) -> bool:
    """Check whether an invite has passed its expiration timestamp."""
    expires_at = invite.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) > expires_at


def get_shared_goals_for_partner(db: Session, partner_user_id: str) -> list[dict]:
    """Return progress summaries for all goals shared with `partner_user_id`."""
    stmt = (
        select(Partnership)
        .options(selectinload(Partnership.owner))
        .where(
            Partnership.partner_id == partner_user_id,
            Partnership.status == "active",
        )
        .order_by(Partnership.created_at.desc())
    )
    partnerships = db.scalars(stmt).all()

    results: list[dict] = []
    seen_goal_ids: set[tuple[str, str]] = set()

    for partnership in partnerships:
        if partnership.goal_id:
            goal_stmt = (
                select(Goal)
                .options(selectinload(Goal.milestones), selectinload(Goal.tasks))
                .where(Goal.id == partnership.goal_id)
            )
            goals = db.scalars(goal_stmt).all()
        else:
            goal_stmt = (
                select(Goal)
                .options(selectinload(Goal.milestones), selectinload(Goal.tasks))
                .where(Goal.user_id == partnership.owner_id, Goal.status == "active")
                .order_by(Goal.created_at.desc())
            )
            goals = db.scalars(goal_stmt).all()

        for goal in goals:
            key = (partnership.id, goal.id)
            if key in seen_goal_ids:
                continue
            seen_goal_ids.add(key)

            progress = compute_goal_progress(goal)
            recent_completed = sorted(
                [t for t in goal.tasks if t.status == "completed"],
                key=lambda t: t.completed_at or t.updated_at,
                reverse=True,
            )[:3]

            results.append(
                {
                    "partnership_id": partnership.id,
                    "owner_id": partnership.owner_id,
                    "owner_name": partnership.owner.full_name,
                    "goal_id": goal.id,
                    "goal_title": goal.title,
                    "goal_status": goal.status,
                    "target_date": goal.target_date,
                    "progress_percent": progress["progress_percent"],
                    "completed_tasks": progress["completed_tasks"],
                    "total_tasks": progress["total_tasks"],
                    "recent_completed_tasks": [t.title for t in recent_completed],
                }
            )

    return results
