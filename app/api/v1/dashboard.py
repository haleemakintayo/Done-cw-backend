"""'This Week' Dashboard summary endpoint."""

from datetime import date

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DBSession
from app.models.goal import Goal
from app.models.partner import Nudge
from app.models.task import Task
from app.schemas.task import DashboardResponse, TaskResponse
from app.services.week_utils import current_iso_week, normalize_week

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "",
    response_model=DashboardResponse,
    summary="Get 'This Week' dashboard summary",
    description=(
        "Returns tasks scheduled for the target week (defaulting to current ISO week), "
        "overdue incomplete tasks, active goal count, weekly completion rate, and unread partner nudges."
    ),
)
def get_dashboard(
    current_user: CurrentUser,
    db: DBSession,
    week: str | None = Query(
        default=None,
        description="Optional ISO week ('YYYY-WW' or 'YYYY-Www'). Defaults to current week.",
        examples=["2026-W50"],
    ),
) -> DashboardResponse:
    if week is not None:
        try:
            target_week = normalize_week(week)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
    else:
        target_week = current_iso_week()

    this_week_tasks = db.scalars(
        select(Task)
        .where(
            Task.user_id == current_user.id,
            Task.scheduled_week == target_week,
        )
        .order_by(Task.status.asc(), Task.due_date.asc(), Task.created_at.asc())
    ).all()

    today = date.today()
    incomplete_tasks = db.scalars(
        select(Task)
        .where(
            Task.user_id == current_user.id,
            Task.status.in_(["pending", "in_progress"]),
        )
        .order_by(Task.scheduled_week.asc(), Task.due_date.asc())
    ).all()

    overdue_tasks = [
        t
        for t in incomplete_tasks
        if t.scheduled_week < target_week
        or (t.due_date is not None and t.due_date < today and t.scheduled_week <= target_week)
    ]

    active_goals_count = (
        db.scalar(
            select(func.count(Goal.id)).where(
                Goal.user_id == current_user.id,
                Goal.status == "active",
            )
        )
        or 0
    )

    unread_nudges_count = (
        db.scalar(
            select(func.count(Nudge.id)).where(
                Nudge.recipient_id == current_user.id,
                Nudge.is_read.is_(False),
            )
        )
        or 0
    )

    weekly_total = len(this_week_tasks)
    weekly_completed = sum(1 for t in this_week_tasks if t.status == "completed")
    weekly_rate = (
        round((weekly_completed / weekly_total) * 100.0, 1) if weekly_total > 0 else 0.0
    )

    return DashboardResponse(
        current_week=target_week,
        this_week_tasks=[TaskResponse.model_validate(t) for t in this_week_tasks],
        overdue_tasks=[TaskResponse.model_validate(t) for t in overdue_tasks],
        active_goals_count=active_goals_count,
        weekly_completed_count=weekly_completed,
        weekly_total_count=weekly_total,
        weekly_completion_rate=weekly_rate,
        unread_nudges_count=unread_nudges_count,
    )
