"""Goal and milestone progress computation and AI breakdown persistence helpers."""

from sqlalchemy.orm import Session

from app.models.goal import Goal, Milestone
from app.models.task import Task
from app.services.ai_service import GoalBreakdownPlan
from app.services.week_utils import add_weeks, current_iso_week, week_date_range


def compute_milestone_progress(milestone: Milestone) -> dict[str, int | float]:
    """Calculate task counts and completion percentage for a milestone."""
    tasks = milestone.tasks or []
    total_tasks = len(tasks)
    completed_tasks = sum(1 for task in tasks if task.status == "completed")
    progress_percent = (
        round((completed_tasks / total_tasks) * 100.0, 1) if total_tasks > 0 else 0.0
    )
    return {
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "progress_percent": progress_percent,
    }


def compute_goal_progress(goal: Goal) -> dict[str, int | float]:
    """Calculate aggregate milestone/task counts and completion percentage for a goal."""
    milestones = goal.milestones or []
    tasks = goal.tasks or []
    total_milestones = len(milestones)
    completed_milestones = sum(1 for m in milestones if m.status == "completed")
    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.status == "completed")
    progress_percent = (
        round((completed_tasks / total_tasks) * 100.0, 1) if total_tasks > 0 else 0.0
    )
    return {
        "total_milestones": total_milestones,
        "completed_milestones": completed_milestones,
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "progress_percent": progress_percent,
    }


def sync_milestone_status(milestone: Milestone) -> None:
    """Automatically update milestone status based on its tasks."""
    tasks = milestone.tasks or []
    if not tasks:
        return
    completed_count = sum(1 for t in tasks if t.status == "completed")
    if completed_count == len(tasks):
        milestone.status = "completed"
    elif completed_count > 0 or any(t.status == "in_progress" for t in tasks):
        milestone.status = "in_progress"
    else:
        milestone.status = "pending"


def apply_breakdown_to_goal(
    db: Session,
    goal: Goal,
    plan: GoalBreakdownPlan,
    start_week: str | None = None,
    replace_existing: bool = False,
) -> list[Milestone]:
    """Persist a structured GoalBreakdownPlan as Milestone and Task rows."""
    base_week = start_week or current_iso_week()

    if replace_existing:
        for existing in list(goal.milestones):
            db.delete(existing)
        db.flush()
        starting_order = 0
    else:
        starting_order = len(goal.milestones)

    created_milestones: list[Milestone] = []
    for idx, planned_milestone in enumerate(plan.milestones):
        max_offset = max((t.week_offset for t in planned_milestone.tasks), default=idx)
        _, milestone_due = week_date_range(add_weeks(base_week, max_offset))

        milestone = Milestone(
            goal_id=goal.id,
            title=planned_milestone.title,
            description=planned_milestone.description,
            target_date=milestone_due,
            order_index=starting_order + idx,
            status="pending",
        )
        db.add(milestone)
        db.flush()

        for planned_task in planned_milestone.tasks:
            scheduled_week = add_weeks(base_week, planned_task.week_offset)
            _, task_due = week_date_range(scheduled_week)
            task = Task(
                milestone_id=milestone.id,
                goal_id=goal.id,
                user_id=goal.user_id,
                title=planned_task.title,
                description=planned_task.description,
                scheduled_week=scheduled_week,
                due_date=task_due,
                estimated_minutes=planned_task.estimated_minutes,
                status="pending",
                is_micro_step=False,
            )
            db.add(task)

        created_milestones.append(milestone)

    db.flush()
    return created_milestones
