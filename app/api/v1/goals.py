"""Goals, AI Goal Breakdown, and Milestones endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DBSession
from app.models.goal import Goal, Milestone
from app.schemas.goal import (
    GoalBreakdownRequest,
    GoalCreate,
    GoalDetailResponse,
    GoalSummaryResponse,
    GoalUpdate,
    MilestoneCreate,
    MilestoneResponse,
    MilestoneUpdate,
)
from app.schemas.task import TaskResponse
from app.services.ai_service import AIProvider, get_ai_service
from app.services.goal_service import (
    apply_breakdown_to_goal,
    compute_goal_progress,
    compute_milestone_progress,
)

router = APIRouter(prefix="/goals", tags=["Goals & Milestones"])

AIServiceDep = Annotated[AIProvider, Depends(get_ai_service)]


def _load_goal_or_404(db: DBSession, goal_id: str, user_id: str) -> Goal:
    stmt = (
        select(Goal)
        .options(
            selectinload(Goal.milestones).selectinload(Milestone.tasks),
            selectinload(Goal.tasks),
        )
        .where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = db.scalar(stmt)
    if goal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Goal not found.",
        )
    return goal


def _serialize_milestone(milestone: Milestone) -> MilestoneResponse:
    progress = compute_milestone_progress(milestone)
    return MilestoneResponse(
        id=milestone.id,
        goal_id=milestone.goal_id,
        title=milestone.title,
        description=milestone.description,
        target_date=milestone.target_date,
        order_index=milestone.order_index,
        status=milestone.status,  # type: ignore[arg-type]
        total_tasks=int(progress["total_tasks"]),
        completed_tasks=int(progress["completed_tasks"]),
        progress_percent=float(progress["progress_percent"]),
        tasks=[TaskResponse.model_validate(t) for t in milestone.tasks],
        created_at=milestone.created_at,
        updated_at=milestone.updated_at,
    )


def _serialize_goal_summary(goal: Goal) -> GoalSummaryResponse:
    progress = compute_goal_progress(goal)
    return GoalSummaryResponse(
        id=goal.id,
        user_id=goal.user_id,
        title=goal.title,
        description=goal.description,
        category=goal.category,
        target_date=goal.target_date,
        weekly_time_budget_minutes=goal.weekly_time_budget_minutes,
        status=goal.status,  # type: ignore[arg-type]
        total_milestones=int(progress["total_milestones"]),
        completed_milestones=int(progress["completed_milestones"]),
        total_tasks=int(progress["total_tasks"]),
        completed_tasks=int(progress["completed_tasks"]),
        progress_percent=float(progress["progress_percent"]),
        created_at=goal.created_at,
        updated_at=goal.updated_at,
    )


def _serialize_goal_detail(
    goal: Goal,
    breakdown_source: Literal["gemini", "fallback"] | None = None,
) -> GoalDetailResponse:
    summary = _serialize_goal_summary(goal)
    return GoalDetailResponse(
        **summary.model_dump(),
        milestones=[_serialize_milestone(m) for m in goal.milestones],
        breakdown_source=breakdown_source,
    )


@router.get(
    "",
    response_model=list[GoalSummaryResponse],
    summary="List goals for the authenticated user",
    description=(
        "Lists the user's active goals by default (matching the PRD). "
        "Pass `status=all` or a specific status (`active`, `completed`, `paused`, `archived`) to filter."
    ),
)
def list_goals(
    current_user: CurrentUser,
    db: DBSession,
    goal_status: Literal["active", "completed", "paused", "archived", "all"] = Query(
        default="active",
        alias="status",
        description="Filter goals by status, or pass 'all' to return every goal.",
    ),
) -> list[GoalSummaryResponse]:
    stmt = (
        select(Goal)
        .options(selectinload(Goal.milestones), selectinload(Goal.tasks))
        .where(Goal.user_id == current_user.id)
        .order_by(Goal.created_at.desc())
    )
    if goal_status != "all":
        stmt = stmt.where(Goal.status == goal_status)

    goals = db.scalars(stmt).all()
    return [_serialize_goal_summary(g) for g in goals]


@router.post(
    "",
    response_model=GoalDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new goal (with optional automatic AI breakdown)",
    description=(
        "Creates a new goal for the current user. When `auto_breakdown` is true (default), "
        "automatically generates milestones and realistic weekly tasks via the AI service."
    ),
)
def create_goal(
    payload: GoalCreate,
    current_user: CurrentUser,
    db: DBSession,
    ai_service: AIServiceDep,
) -> GoalDetailResponse:
    budget = payload.weekly_time_budget_minutes or current_user.weekly_time_budget_minutes
    goal = Goal(
        user_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        category=payload.category.strip() if payload.category else None,
        target_date=payload.target_date,
        weekly_time_budget_minutes=budget,
        status="active",
    )
    db.add(goal)
    db.flush()

    breakdown_source: Literal["gemini", "fallback"] | None = None
    if payload.auto_breakdown:
        result = ai_service.generate_goal_breakdown(
            title=goal.title,
            description=goal.description,
            target_date=goal.target_date,
            weekly_time_budget_minutes=budget,
        )
        apply_breakdown_to_goal(db=db, goal=goal, plan=result.plan, replace_existing=False)
        breakdown_source = result.source

    db.commit()
    loaded = _load_goal_or_404(db, goal.id, current_user.id)
    return _serialize_goal_detail(loaded, breakdown_source=breakdown_source)


@router.get(
    "/{goal_id}",
    response_model=GoalDetailResponse,
    summary="Get full details and progress of a specific goal",
    description="Returns the goal roadmap including all milestones, nested tasks, and progress percentages.",
)
def get_goal(
    goal_id: str,
    current_user: CurrentUser,
    db: DBSession,
) -> GoalDetailResponse:
    goal = _load_goal_or_404(db, goal_id, current_user.id)
    return _serialize_goal_detail(goal)


@router.patch(
    "/{goal_id}",
    response_model=GoalDetailResponse,
    summary="Update goal details or status",
)
def update_goal(
    goal_id: str,
    payload: GoalUpdate,
    current_user: CurrentUser,
    db: DBSession,
) -> GoalDetailResponse:
    goal = _load_goal_or_404(db, goal_id, current_user.id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(goal, field, value)
    db.commit()
    loaded = _load_goal_or_404(db, goal.id, current_user.id)
    return _serialize_goal_detail(loaded)


@router.delete(
    "/{goal_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a goal and its milestones/tasks",
)
def delete_goal(
    goal_id: str,
    current_user: CurrentUser,
    db: DBSession,
) -> Response:
    goal = _load_goal_or_404(db, goal_id, current_user.id)
    db.delete(goal)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{goal_id}/breakdown",
    response_model=GoalDetailResponse,
    summary="Generate or regenerate AI milestones and weekly tasks for a goal",
    description=(
        "Invokes the configured AI provider (Gemini or rule-based fallback) to generate "
        "structured milestones and weekly tasks. Set `replace_existing=true` to overwrite existing milestones."
    ),
)
def breakdown_goal(
    goal_id: str,
    payload: GoalBreakdownRequest,
    current_user: CurrentUser,
    db: DBSession,
    ai_service: AIServiceDep,
) -> GoalDetailResponse:
    goal = _load_goal_or_404(db, goal_id, current_user.id)
    budget = goal.weekly_time_budget_minutes or current_user.weekly_time_budget_minutes
    result = ai_service.generate_goal_breakdown(
        title=goal.title,
        description=goal.description,
        target_date=goal.target_date,
        weekly_time_budget_minutes=budget,
    )
    apply_breakdown_to_goal(
        db=db,
        goal=goal,
        plan=result.plan,
        replace_existing=payload.replace_existing,
    )
    db.commit()
    loaded = _load_goal_or_404(db, goal.id, current_user.id)
    return _serialize_goal_detail(loaded, breakdown_source=result.source)


@router.post(
    "/{goal_id}/milestones",
    response_model=MilestoneResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a milestone to an existing goal",
)
def create_milestone(
    goal_id: str,
    payload: MilestoneCreate,
    current_user: CurrentUser,
    db: DBSession,
) -> MilestoneResponse:
    goal = _load_goal_or_404(db, goal_id, current_user.id)
    next_index = (
        payload.order_index
        if payload.order_index is not None
        else len(goal.milestones)
    )
    milestone = Milestone(
        goal_id=goal.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        target_date=payload.target_date,
        order_index=next_index,
        status="pending",
    )
    db.add(milestone)
    db.commit()
    db.refresh(milestone)
    return _serialize_milestone(milestone)


@router.patch(
    "/{goal_id}/milestones/{milestone_id}",
    response_model=MilestoneResponse,
    summary="Update a milestone",
)
def update_milestone(
    goal_id: str,
    milestone_id: str,
    payload: MilestoneUpdate,
    current_user: CurrentUser,
    db: DBSession,
) -> MilestoneResponse:
    _load_goal_or_404(db, goal_id, current_user.id)
    stmt = (
        select(Milestone)
        .options(selectinload(Milestone.tasks))
        .where(Milestone.id == milestone_id, Milestone.goal_id == goal_id)
    )
    milestone = db.scalar(stmt)
    if milestone is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Milestone not found.",
        )

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(milestone, field, value)
    db.commit()
    db.refresh(milestone)
    return _serialize_milestone(milestone)


@router.delete(
    "/{goal_id}/milestones/{milestone_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a milestone and its tasks",
)
def delete_milestone(
    goal_id: str,
    milestone_id: str,
    current_user: CurrentUser,
    db: DBSession,
) -> Response:
    _load_goal_or_404(db, goal_id, current_user.id)
    milestone = db.scalar(
        select(Milestone).where(
            Milestone.id == milestone_id, Milestone.goal_id == goal_id
        )
    )
    if milestone is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Milestone not found.",
        )
    db.delete(milestone)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
