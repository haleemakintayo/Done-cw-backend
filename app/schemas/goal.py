"""Goal and Milestone request/response schemas."""

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.task import TaskResponse

GoalStatus = Literal["active", "completed", "paused", "archived"]
MilestoneStatus = Literal["pending", "in_progress", "completed"]


class MilestoneCreate(BaseModel):
    """Payload to add a milestone to an existing goal."""

    title: str = Field(
        min_length=1, max_length=200, examples=["Master Python Fundamentals"]
    )
    description: Optional[str] = Field(
        default=None, examples=["Variables, control flow, functions, and data structures."]
    )
    target_date: Optional[date] = Field(default=None, examples=["2027-01-15"])
    order_index: Optional[int] = Field(default=None, ge=0)


class MilestoneUpdate(BaseModel):
    """Payload to update an existing milestone."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None)
    target_date: Optional[date] = Field(default=None)
    order_index: Optional[int] = Field(default=None, ge=0)
    status: Optional[MilestoneStatus] = Field(default=None)


class MilestoneResponse(BaseModel):
    """Milestone with nested tasks and computed progress."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    goal_id: str
    title: str
    description: Optional[str] = None
    target_date: Optional[date] = None
    order_index: int
    status: MilestoneStatus
    total_tasks: int = 0
    completed_tasks: int = 0
    progress_percent: float = 0.0
    tasks: list[TaskResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class GoalCreate(BaseModel):
    """Payload to create a new goal with optional automatic AI breakdown."""

    title: str = Field(
        min_length=1,
        max_length=200,
        examples=["Learn FastAPI and build a portfolio backend"],
    )
    description: Optional[str] = Field(
        default=None,
        examples=["Build and deploy a production-ready REST API before finals."],
    )
    category: Optional[str] = Field(
        default=None, max_length=64, examples=["Career & Coding"]
    )
    target_date: Optional[date] = Field(default=None, examples=["2027-02-01"])
    weekly_time_budget_minutes: Optional[int] = Field(
        default=None,
        ge=30,
        le=4200,
        description="Optional goal-specific weekly time budget in minutes (falls back to user's default).",
        examples=[240],
    )
    auto_breakdown: bool = Field(
        default=True,
        description="When true, automatically generates milestones and weekly tasks using the AI service.",
    )


class GoalUpdate(BaseModel):
    """Payload to update goal fields or status."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None)
    category: Optional[str] = Field(default=None, max_length=64)
    target_date: Optional[date] = Field(default=None)
    weekly_time_budget_minutes: Optional[int] = Field(default=None, ge=30, le=4200)
    status: Optional[GoalStatus] = Field(default=None)


class GoalSummaryResponse(BaseModel):
    """Compact goal representation with aggregate progress metrics."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    title: str
    description: Optional[str] = None
    category: Optional[str] = None
    target_date: Optional[date] = None
    weekly_time_budget_minutes: Optional[int] = None
    status: GoalStatus
    total_milestones: int = 0
    completed_milestones: int = 0
    total_tasks: int = 0
    completed_tasks: int = 0
    progress_percent: float = 0.0
    created_at: datetime
    updated_at: datetime


class GoalDetailResponse(GoalSummaryResponse):
    """Full goal roadmap including ordered milestones, tasks, and AI breakdown source."""

    milestones: list[MilestoneResponse] = Field(default_factory=list)
    breakdown_source: Optional[Literal["gemini", "fallback"]] = Field(
        default=None,
        description="Populated when milestones/tasks were generated in this request.",
    )


class GoalBreakdownRequest(BaseModel):
    """Options for generating or regenerating an AI breakdown on an existing goal."""

    replace_existing: bool = Field(
        default=False,
        description="If true, replaces existing milestones and tasks before generating a fresh plan.",
    )
