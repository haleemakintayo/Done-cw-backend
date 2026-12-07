"""User profile and preference schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserResponse(BaseModel):
    """Public representation of the authenticated user profile."""

    model_config = ConfigDict(from_attributes=True)

    id: str = Field(description="Unique UUID of the user.")
    email: EmailStr = Field(examples=["ada@university.edu"])
    full_name: str = Field(examples=["Ada Lovelace"])
    weekly_time_budget_minutes: int = Field(
        description="Target weekly time budget across goals in minutes.",
        examples=[300],
    )
    timezone: str = Field(examples=["UTC"])
    is_active: bool = Field(examples=[True])
    created_at: datetime
    updated_at: datetime


class UserUpdateRequest(BaseModel):
    """Fields editable on the current user's profile and preferences."""

    full_name: Optional[str] = Field(
        default=None, min_length=1, max_length=120, examples=["Ada Lovelace"]
    )
    weekly_time_budget_minutes: Optional[int] = Field(
        default=None, ge=30, le=4200, examples=[360]
    )
    timezone: Optional[str] = Field(
        default=None, min_length=1, max_length=64, examples=["America/New_York"]
    )
