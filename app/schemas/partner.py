"""Accountability partner invites, partnerships, shared goals, and nudges schemas."""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class PartnerInviteCreate(BaseModel):
    """Payload to generate a shareable accountability partner invite link."""

    goal_id: Optional[str] = Field(
        default=None,
        description="Optional goal UUID to share exclusively. Omit to share all active goals.",
    )
    expires_in_days: int = Field(
        default=7,
        ge=1,
        le=30,
        description="Number of days until the invite link expires.",
    )


class PartnerInviteResponse(BaseModel):
    """Generated invite link metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    inviter_id: str
    goal_id: Optional[str] = None
    token: str
    invite_url: str = Field(
        examples=["http://localhost:3000/partners/accept?token=abc123"]
    )
    status: str
    expires_at: datetime
    accepted_by_id: Optional[str] = None
    accepted_at: Optional[datetime] = None
    created_at: datetime


class PartnerAcceptRequest(BaseModel):
    """Payload to redeem an invite token and become an accountability partner."""

    token: str = Field(min_length=8, description="Invite token from the shareable link.")


class PartnershipResponse(BaseModel):
    """Active accountability partnership record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    partner_id: str
    goal_id: Optional[str] = None
    status: str
    created_at: datetime


class SharedGoalProgressResponse(BaseModel):
    """Progress summary of a partnered user's shared goal."""

    partnership_id: str
    owner_id: str
    owner_name: str
    goal_id: str
    goal_title: str
    goal_status: str
    target_date: Optional[date] = None
    progress_percent: float
    completed_tasks: int
    total_tasks: int
    recent_completed_tasks: list[str] = Field(default_factory=list)


class NudgeCreate(BaseModel):
    """Payload to send a light encouragement nudge to an accountability partner."""

    partnership_id: str = Field(description="UUID of the active partnership.")
    goal_id: Optional[str] = Field(
        default=None, description="Optional goal UUID this nudge relates to."
    )
    message: str = Field(
        min_length=1,
        max_length=280,
        examples=["You're one task away from hitting your weekly goal — keep going!"],
    )


class NudgeResponse(BaseModel):
    """Serialized accountability nudge."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    partnership_id: str
    sender_id: str
    recipient_id: str
    goal_id: Optional[str] = None
    message: str
    is_read: bool
    created_at: datetime
