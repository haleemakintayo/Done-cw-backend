"""Weekly Reflection submission and history endpoints."""

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DBSession
from app.models.goal import Goal
from app.models.reflection import WeeklyReflection
from app.models.task import Task
from app.schemas.reflection import ReflectionCreate, ReflectionResponse
from app.services.week_utils import add_weeks, current_iso_week, normalize_week, week_date_range

router = APIRouter(prefix="/reflections", tags=["Weekly Reflections"])


@router.post(
    "",
    response_model=ReflectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a weekly reflection log (wins, blockers, and optional task carry-over)",
    description=(
        "Records a weekly reflection with an automatic snapshot of completed vs. total tasks "
        "for that week. Set `reschedule_incomplete_to_next_week=true` to automatically carry over "
        "pending or in-progress tasks into next week."
    ),
)
def create_reflection(
    payload: ReflectionCreate,
    current_user: CurrentUser,
    db: DBSession,
) -> ReflectionResponse:
    if payload.week is not None:
        try:
            target_week = normalize_week(payload.week)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
    else:
        target_week = current_iso_week()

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

    task_stmt = select(Task).where(
        Task.user_id == current_user.id,
        Task.scheduled_week == target_week,
    )
    if payload.goal_id is not None:
        task_stmt = task_stmt.where(Task.goal_id == payload.goal_id)

    week_tasks = list(db.scalars(task_stmt).all())
    total_tasks_count = len(week_tasks)
    completed_tasks_count = sum(1 for t in week_tasks if t.status == "completed")

    carried_over_count = 0
    if payload.reschedule_incomplete_to_next_week:
        next_week = add_weeks(target_week, 1)
        _, next_week_sunday = week_date_range(next_week)
        for task in week_tasks:
            if task.status in ("pending", "in_progress"):
                task.scheduled_week = next_week
                task.due_date = next_week_sunday
                carried_over_count += 1

    reflection = WeeklyReflection(
        user_id=current_user.id,
        goal_id=payload.goal_id,
        week=target_week,
        wins=payload.wins.strip(),
        blockers=payload.blockers.strip(),
        next_week_adjustments=(
            payload.next_week_adjustments.strip()
            if payload.next_week_adjustments
            else None
        ),
        mood_score=payload.mood_score,
        completed_tasks_count=completed_tasks_count,
        total_tasks_count=total_tasks_count,
        carried_over_count=carried_over_count,
    )
    db.add(reflection)
    db.commit()
    db.refresh(reflection)
    return ReflectionResponse.model_validate(reflection)


@router.get(
    "",
    response_model=list[ReflectionResponse],
    summary="List past weekly reflections",
)
def list_reflections(
    current_user: CurrentUser,
    db: DBSession,
    week: str | None = Query(
        default=None,
        description="Optional ISO week filter ('YYYY-WW' or 'YYYY-Www').",
    ),
    goal_id: str | None = Query(default=None, description="Optional goal UUID filter."),
) -> list[ReflectionResponse]:
    stmt = (
        select(WeeklyReflection)
        .where(WeeklyReflection.user_id == current_user.id)
        .order_by(WeeklyReflection.week.desc(), WeeklyReflection.created_at.desc())
    )
    if week is not None:
        try:
            normalized = normalize_week(week)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        stmt = stmt.where(WeeklyReflection.week == normalized)

    if goal_id is not None:
        stmt = stmt.where(WeeklyReflection.goal_id == goal_id)

    reflections = db.scalars(stmt).all()
    return [ReflectionResponse.model_validate(r) for r in reflections]
