"""Weekly Reflection request and response schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ReflectionCreate(BaseModel):
    """Payload to submit an end-of-week reflection log."""

    week: Optional[str] = Field(
        default=None,
        description="Week being reflected on ('YYYY-WW' or 'YYYY-Www'). Defaults to current week.",
        examples=["2026-W50"],
    )
    goal_id: Optional[str] = Field(
        default=None,
        description="Optional goal UUID if this reflection focuses on one goal.",
    )
    wins: str = Field(
        min_length=1,
        max_length=2000,
        examples=["Completed all 3 FastAPI tutorial exercises and set up Alembic."],
    )
    blockers: str = Field(
        min_length=1,
        max_length=2000,
        examples=["Midterm exam prep took up Thursday and Friday evenings."],
    )
    next_week_adjustments: Optional[str] = Field(
        default=None,
        max_length=2000,
        examples=["Schedule shorter 25-minute morning blocks instead of late nights."],
    )
    mood_score: Optional[int] = Field(
        default=None,
        ge=1,
        le=5,
        description="Optional 1-5 confidence/energy rating for the week.",
        examples=[4],
    )
    reschedule_incomplete_to_next_week: bool = Field(
        default=False,
        description="When true, automatically carries over pending/in-progress tasks from this week to next week.",
    )


class ReflectionResponse(BaseModel):
    """Serialized weekly reflection log with task completion snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    goal_id: Optional[str] = None
    week: str = Field(examples=["2026-W50"])
    wins: str
    blockers: str
    next_week_adjustments: Optional[str] = None
    mood_score: Optional[int] = None
    completed_tasks_count: int
    total_tasks_count: int
    carried_over_count: int
    created_at: datetime
    updated_at: datetime
