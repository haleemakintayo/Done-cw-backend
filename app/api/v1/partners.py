"""Accountability Partner invites, shared goals, and nudges endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DBSession
from app.models.goal import Goal
from app.models.partner import Nudge, PartnerInvite, Partnership
from app.schemas.partner import (
    NudgeCreate,
    NudgeResponse,
    PartnerAcceptRequest,
    PartnerInviteCreate,
    PartnerInviteResponse,
    PartnershipResponse,
    SharedGoalProgressResponse,
)
from app.services.partner_service import (
    build_invite_url,
    compute_invite_expiry,
    generate_invite_token,
    get_shared_goals_for_partner,
    is_invite_expired,
)

router = APIRouter(prefix="/partners", tags=["Accountability Partners"])


def _serialize_invite(
    invite: PartnerInvite, request_origin: str | None = None
) -> PartnerInviteResponse:
    return PartnerInviteResponse(
        id=invite.id,
        inviter_id=invite.inviter_id,
        goal_id=invite.goal_id,
        token=invite.token,
        invite_url=build_invite_url(invite.token, request_origin=request_origin),
        status=invite.status,
        expires_at=invite.expires_at,
        accepted_by_id=invite.accepted_by_id,
        accepted_at=invite.accepted_at,
        created_at=invite.created_at,
    )


@router.post(
    "/invite",
    response_model=PartnerInviteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a shareable accountability partner invite link",
    description=(
        "Creates an expiring invite token and shareable URL. Pass `goal_id` to share "
        "a single goal, or omit it to share all active goals."
    ),
)
def create_partner_invite(
    payload: PartnerInviteCreate,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> PartnerInviteResponse:
    if payload.goal_id is not None:
        goal = db.scalar(
            select(Goal).where(
                Goal.id == payload.goal_id, Goal.user_id == current_user.id
            )
        )
        if goal is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Goal not found.",
            )

    invite = PartnerInvite(
        inviter_id=current_user.id,
        goal_id=payload.goal_id,
        token=generate_invite_token(),
        status="pending",
        expires_at=compute_invite_expiry(payload.expires_in_days),
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)
    return _serialize_invite(invite, request_origin=request.headers.get("origin"))


@router.get(
    "/invites",
    response_model=list[PartnerInviteResponse],
    summary="List partner invites created by the current user",
)
def list_partner_invites(
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> list[PartnerInviteResponse]:
    invites = db.scalars(
        select(PartnerInvite)
        .where(PartnerInvite.inviter_id == current_user.id)
        .order_by(PartnerInvite.created_at.desc())
    ).all()
    origin = request.headers.get("origin")
    return [_serialize_invite(inv, request_origin=origin) for inv in invites]


@router.post(
    "/accept",
    response_model=PartnershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Accept an accountability partner invite token",
    responses={
        400: {"description": "Invite is expired, already used, or created by yourself."},
        404: {"description": "Invite token not found."},
    },
)
def accept_partner_invite(
    payload: PartnerAcceptRequest,
    current_user: CurrentUser,
    db: DBSession,
) -> PartnershipResponse:
    invite = db.scalar(
        select(PartnerInvite).where(PartnerInvite.token == payload.token.strip())
    )
    if invite is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invite token not found.",
        )

    if invite.inviter_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot accept your own accountability partner invite.",
        )

    if invite.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invite is no longer active (status: {invite.status}).",
        )

    if is_invite_expired(invite):
        invite.status = "expired"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invite link has expired.",
        )

    existing_partnership = db.scalar(
        select(Partnership).where(
            Partnership.owner_id == invite.inviter_id,
            Partnership.partner_id == current_user.id,
            Partnership.goal_id == invite.goal_id,
            Partnership.status == "active",
        )
    )
    if existing_partnership is not None:
        invite.status = "accepted"
        invite.accepted_by_id = current_user.id
        invite.accepted_at = datetime.now(timezone.utc)
        db.commit()
        return PartnershipResponse.model_validate(existing_partnership)

    partnership = Partnership(
        owner_id=invite.inviter_id,
        partner_id=current_user.id,
        goal_id=invite.goal_id,
        status="active",
    )
    invite.status = "accepted"
    invite.accepted_by_id = current_user.id
    invite.accepted_at = datetime.now(timezone.utc)

    db.add(partnership)
    db.commit()
    db.refresh(partnership)
    return PartnershipResponse.model_validate(partnership)


@router.get(
    "/shared-goals",
    response_model=list[SharedGoalProgressResponse],
    summary="View the progress of partnered users' shared goals",
)
def get_shared_goals(
    current_user: CurrentUser,
    db: DBSession,
) -> list[SharedGoalProgressResponse]:
    items = get_shared_goals_for_partner(db, current_user.id)
    return [SharedGoalProgressResponse(**item) for item in items]


@router.post(
    "/nudges",
    response_model=NudgeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a light encouragement nudge to a partnered user",
)
def send_nudge(
    payload: NudgeCreate,
    current_user: CurrentUser,
    db: DBSession,
) -> NudgeResponse:
    partnership = db.scalar(
        select(Partnership).where(
            Partnership.id == payload.partnership_id,
            Partnership.status == "active",
        )
    )
    if partnership is None or current_user.id not in (
        partnership.owner_id,
        partnership.partner_id,
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active partnership not found.",
        )

    recipient_id = (
        partnership.owner_id
        if current_user.id == partnership.partner_id
        else partnership.partner_id
    )

    nudge = Nudge(
        partnership_id=partnership.id,
        sender_id=current_user.id,
        recipient_id=recipient_id,
        goal_id=payload.goal_id or partnership.goal_id,
        message=payload.message.strip(),
        is_read=False,
    )
    db.add(nudge)
    db.commit()
    db.refresh(nudge)
    return NudgeResponse.model_validate(nudge)


@router.get(
    "/nudges",
    response_model=list[NudgeResponse],
    summary="List accountability nudges received by the current user",
)
def list_received_nudges(
    current_user: CurrentUser,
    db: DBSession,
    unread_only: bool = Query(
        default=False, description="When true, returns only unread nudges."
    ),
) -> list[NudgeResponse]:
    stmt = (
        select(Nudge)
        .where(Nudge.recipient_id == current_user.id)
        .order_by(Nudge.created_at.desc())
    )
    if unread_only:
        stmt = stmt.where(Nudge.is_read.is_(False))
    nudges = db.scalars(stmt).all()
    return [NudgeResponse.model_validate(n) for n in nudges]


@router.patch(
    "/nudges/{nudge_id}/read",
    response_model=NudgeResponse,
    summary="Mark a received nudge as read",
)
def mark_nudge_read(
    nudge_id: str,
    current_user: CurrentUser,
    db: DBSession,
) -> NudgeResponse:
    nudge = db.scalar(
        select(Nudge).where(
            Nudge.id == nudge_id, Nudge.recipient_id == current_user.id
        )
    )
    if nudge is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Nudge not found.",
        )
    nudge.is_read = True
    db.commit()
    db.refresh(nudge)
    return NudgeResponse.model_validate(nudge)
