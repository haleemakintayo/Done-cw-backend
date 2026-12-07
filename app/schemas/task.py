"""Task, 'I'm Stuck' nudge, and Dashboard schemas."""

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

TaskStatus = Literal["pending", "in_progress", "completed", "skipped"]


class TaskCreate(BaseModel):
    """Payload to create a new task under an existing milestone."""

    milestone_id: str = Field(description="UUID of the milestone this task belongs to.")
    title: str = Field(
        min_length=1,
        max_length=255,
        examples=["Complete Python dictionaries exercises"],
    )
    description: Optional[str] = Field(
        default=None,
        examples=["Finish exercises 1 through 10 and push solutions to GitHub."],
    )
    scheduled_week: Optional[str] = Field(
        default=None,
        description="Target ISO week in 'YYYY-WW' (e.g. '2026-50') or 'YYYY-Www' (e.g. '2026-W50'). Defaults to current week.",
        examples=["2026-W50"],
    )
    due_date: Optional[date] = Field(default=None, examples=["2026-12-13"])
    estimated_minutes: int = Field(default=30, ge=5, le=480, examples=[45])


class TaskUpdate(BaseModel):
    """Payload to update, reschedule, or mark a task complete."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None)
    scheduled_week: Optional[str] = Field(
        default=None,
        description="Reschedule to another ISO week ('YYYY-WW' or 'YYYY-Www').",
        examples=["2026-W51"],
    )
    due_date: Optional[date] = Field(default=None)
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=480)
    status: Optional[TaskStatus] = Field(default=None, examples=["completed"])


class TaskResponse(BaseModel):
    """Serialized task resource."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    milestone_id: str
    goal_id: str
    user_id: str
    title: str
    description: Optional[str] = None
    scheduled_week: str = Field(examples=["2026-W50"])
    due_date: Optional[date] = None
    estimated_minutes: int
    status: TaskStatus
    completed_at: Optional[datetime] = None
    is_micro_step: bool = False
    parent_task_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class StuckRequest(BaseModel):
    """Payload for requesting an 'I'm Stuck' smaller next-step nudge."""

    blocker_reason: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional short description of what is blocking progress.",
        examples=["The chapter feels too long and I don't know where to start."],
    )
    apply_as_task: bool = Field(
        default=False,
        description="If true, automatically saves the suggested micro-step as a new task in the same week.",
    )


class StuckSuggestionResponse(BaseModel):
    """AI-generated smaller next step to unblock a task."""

    task_id: str
    suggested_step: str
    explanation: str
    estimated_minutes: int
    encouragement: str
    ai_source: Literal["gemini", "fallback"]
    created_task: Optional[TaskResponse] = None


class DashboardResponse(BaseModel):
    """'This Week' dashboard summary payload."""

    current_week: str = Field(examples=["2026-W50"])
    this_week_tasks: list[TaskResponse]
    overdue_tasks: list[TaskResponse]
    active_goals_count: int
    weekly_completed_count: int
    weekly_total_count: int
    weekly_completion_rate: float = Field(
        description="Percentage (0.0-100.0) of this week's tasks completed.",
        examples=[66.7],
    )
    unread_nudges_count: int
