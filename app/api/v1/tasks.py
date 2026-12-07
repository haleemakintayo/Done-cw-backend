"""Tasks, weekly planning, and 'I'm Stuck' nudge endpoints."""

from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DBSession
from app.models.goal import Goal, Milestone
from app.models.task import StuckLog, Task
from app.schemas.task import (
    StuckRequest,
    StuckSuggestionResponse,
    TaskCreate,
    TaskResponse,
    TaskStatus,
    TaskUpdate,
)
from app.services.ai_service import AIProvider, get_ai_service
from app.services.goal_service import sync_milestone_status
from app.services.week_utils import current_iso_week, normalize_week, week_date_range

router = APIRouter(prefix="/tasks", tags=["Tasks & Planning"])

AIServiceDep = Annotated[AIProvider, Depends(get_ai_service)]


def _get_owned_task_or_404(db: DBSession, task_id: str, user_id: str) -> Task:
    stmt = (
        select(Task)
        .options(
            selectinload(Task.milestone).selectinload(Milestone.tasks),
            selectinload(Task.goal),
        )
        .where(Task.id == task_id, Task.user_id == user_id)
    )
    task = db.scalar(stmt)
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        )
    return task


@router.get(
    "",
    response_model=list[TaskResponse],
    summary="Fetch tasks scheduled for a specific week (or filtered list)",
    description=(
        "Fetches tasks for the authenticated user. Pass `week=YYYY-WW` (e.g. `2026-50`) "
        "or `week=YYYY-Www` (e.g. `2026-W50`) to filter by ISO week, or combine with "
        "`goal_id`, `status`, and `overdue=true`."
    ),
)
def list_tasks(
    current_user: CurrentUser,
    db: DBSession,
    week: str | None = Query(
        default=None,
        description="ISO week filter in 'YYYY-WW' (e.g. '2026-50') or 'YYYY-Www' (e.g. '2026-W50').",
        examples=["2026-50"],
    ),
    goal_id: str | None = Query(default=None, description="Filter by goal UUID."),
    task_status: TaskStatus | None = Query(
        default=None, alias="status", description="Filter by task status."
    ),
    overdue: bool = Query(
        default=False,
        description="When true, returns only incomplete tasks from earlier weeks or past their due date.",
    ),
) -> list[TaskResponse]:
    stmt = (
        select(Task)
        .where(Task.user_id == current_user.id)
        .order_by(Task.scheduled_week.asc(), Task.due_date.asc(), Task.created_at.asc())
    )

    if week is not None:
        try:
            normalized = normalize_week(week)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        stmt = stmt.where(Task.scheduled_week == normalized)

    if goal_id is not None:
        stmt = stmt.where(Task.goal_id == goal_id)

    if task_status is not None:
        stmt = stmt.where(Task.status == task_status)

    tasks = list(db.scalars(stmt).all())

    if overdue:
        this_week = current_iso_week()
        today = date.today()
        tasks = [
            t
            for t in tasks
            if t.status in ("pending", "in_progress")
            and (
                t.scheduled_week < this_week
                or (t.due_date is not None and t.due_date < today)
            )
        ]

    return [TaskResponse.model_validate(t) for t in tasks]


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new task under a milestone",
)
def create_task(
    payload: TaskCreate,
    current_user: CurrentUser,
    db: DBSession,
) -> TaskResponse:
    milestone = db.scalar(
        select(Milestone)
        .join(Goal, Milestone.goal_id == Goal.id)
        .options(selectinload(Milestone.tasks))
        .where(Milestone.id == payload.milestone_id, Goal.user_id == current_user.id)
    )
    if milestone is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Milestone not found.",
        )

    if payload.scheduled_week is not None:
        try:
            normalized_week = normalize_week(payload.scheduled_week)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
    else:
        normalized_week = current_iso_week()

    due_date = payload.due_date
    if due_date is None:
        _, due_date = week_date_range(normalized_week)

    task = Task(
        milestone_id=milestone.id,
        goal_id=milestone.goal_id,
        user_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        scheduled_week=normalized_week,
        due_date=due_date,
        estimated_minutes=payload.estimated_minutes,
        status="pending",
        is_micro_step=False,
    )
    db.add(task)
    db.flush()
    db.refresh(milestone)
    sync_milestone_status(milestone)
    db.commit()
    db.refresh(task)
    return TaskResponse.model_validate(task)


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Get a single task by ID",
)
def get_task(
    task_id: str,
    current_user: CurrentUser,
    db: DBSession,
) -> TaskResponse:
    task = _get_owned_task_or_404(db, task_id, current_user.id)
    return TaskResponse.model_validate(task)


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    summary="Update task details, reschedule, or mark completed",
    description=(
        "Updates any provided task fields. Marking a task `'completed'` automatically "
        "records `completed_at` and updates its parent milestone status."
    ),
)
def update_task(
    task_id: str,
    payload: TaskUpdate,
    current_user: CurrentUser,
    db: DBSession,
) -> TaskResponse:
    task = _get_owned_task_or_404(db, task_id, current_user.id)
    updates = payload.model_dump(exclude_unset=True)

    if "scheduled_week" in updates and updates["scheduled_week"] is not None:
        try:
            updates["scheduled_week"] = normalize_week(updates["scheduled_week"])
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    for field, value in updates.items():
        if isinstance(value, str) and field in ("title", "description"):
            value = value.strip()
        setattr(task, field, value)

    if "status" in updates:
        if updates["status"] == "completed":
            task.completed_at = task.completed_at or datetime.now(timezone.utc)
        else:
            task.completed_at = None

    db.flush()
    if task.milestone is not None:
        sync_milestone_status(task.milestone)

    db.commit()
    db.refresh(task)
    return TaskResponse.model_validate(task)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a task",
)
def delete_task(
    task_id: str,
    current_user: CurrentUser,
    db: DBSession,
) -> Response:
    task = _get_owned_task_or_404(db, task_id, current_user.id)
    milestone = task.milestone
    db.delete(task)
    db.flush()
    if milestone is not None:
        db.refresh(milestone)
        sync_milestone_status(milestone)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{task_id}/stuck",
    response_model=StuckSuggestionResponse,
    summary="Request an 'I'm Stuck' smaller next-step suggestion",
    description=(
        "Generates a concrete, low-friction micro-step (5-20 min) to unblock a stuck task, "
        "logs the event in `stuck_logs`, and optionally creates the suggestion as a new micro-step "
        "task when `apply_as_task=true`."
    ),
)
def task_stuck(
    task_id: str,
    payload: StuckRequest,
    current_user: CurrentUser,
    db: DBSession,
    ai_service: AIServiceDep,
) -> StuckSuggestionResponse:
    task = _get_owned_task_or_404(db, task_id, current_user.id)
    goal_title = task.goal.title if task.goal else "your goal"

    result = ai_service.generate_stuck_nudge(
        task_title=task.title,
        task_description=task.description,
        goal_title=goal_title,
        blocker_reason=payload.blocker_reason,
    )

    created_task: Task | None = None
    if payload.apply_as_task:
        created_task = Task(
            milestone_id=task.milestone_id,
            goal_id=task.goal_id,
            user_id=current_user.id,
            title=result.suggestion.suggested_step[:255],
            description=result.suggestion.explanation,
            scheduled_week=task.scheduled_week,
            due_date=task.due_date,
            estimated_minutes=result.suggestion.estimated_minutes,
            status="pending",
            is_micro_step=True,
            parent_task_id=task.id,
        )
        db.add(created_task)
        db.flush()

    stuck_log = StuckLog(
        task_id=task.id,
        user_id=current_user.id,
        blocker_reason=payload.blocker_reason.strip() if payload.blocker_reason else None,
        suggested_step=result.suggestion.suggested_step,
        explanation=result.suggestion.explanation,
        estimated_minutes=result.suggestion.estimated_minutes,
        ai_source=result.source,
        applied_task_id=created_task.id if created_task else None,
    )
    db.add(stuck_log)
    db.commit()

    if created_task is not None:
        db.refresh(created_task)

    return StuckSuggestionResponse(
        task_id=task.id,
        suggested_step=result.suggestion.suggested_step,
        explanation=result.suggestion.explanation,
        estimated_minutes=result.suggestion.estimated_minutes,
        encouragement=result.suggestion.encouragement,
        ai_source=result.source,
        created_task=TaskResponse.model_validate(created_task) if created_task else None,
    )
