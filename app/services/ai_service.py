"""Pluggable AI service for Goal Breakdown and 'I'm Stuck' suggestions.

Uses the Google Gemini Interactions API (`google-genai`) with structured JSON
output when `GEMINI_API_KEY` is configured, and automatically falls back to a
deterministic rule-based provider when no key is set or an upstream call fails.
"""

from abc import ABC, abstractmethod
from datetime import date
import logging
from typing import Literal

from pydantic import BaseModel, Field

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class PlannedTask(BaseModel):
    """Single actionable task generated inside a milestone."""

    title: str = Field(description="Short, concrete, actionable task title.")
    description: str = Field(description="Clear instructions on how to complete the task.")
    week_offset: int = Field(
        ge=0,
        le=24,
        description="0-indexed week offset from the start week (0 = this week).",
    )
    estimated_minutes: int = Field(
        ge=10,
        le=240,
        description="Realistic time estimate in minutes.",
    )


class PlannedMilestone(BaseModel):
    """Milestone grouping sequential tasks toward the goal."""

    title: str = Field(description="Milestone title representing a clear checkpoint.")
    description: str = Field(description="What achieving this milestone looks like.")
    tasks: list[PlannedTask] = Field(
        min_length=1,
        max_length=6,
        description="Concrete weekly tasks required to complete this milestone.",
    )


class GoalBreakdownPlan(BaseModel):
    """Structured goal breakdown returned by an AIProvider."""

    milestones: list[PlannedMilestone] = Field(
        min_length=1,
        max_length=6,
        description="Ordered milestones from foundation to completion.",
    )


class StuckSuggestionPlan(BaseModel):
    """Structured 'I'm Stuck' micro-step suggestion."""

    suggested_step: str = Field(
        description="A tiny, low-friction next step that can be started immediately."
    )
    explanation: str = Field(
        description="Why this smaller step helps overcome the current blocker."
    )
    estimated_minutes: int = Field(
        ge=5,
        le=30,
        description="Short duration in minutes (typically 5-20 minutes).",
    )
    encouragement: str = Field(
        description="Brief, supportive nudge to help the user regain momentum."
    )


class GoalBreakdownResult(BaseModel):
    """Breakdown plan bundled with the engine source metadata."""

    plan: GoalBreakdownPlan
    source: Literal["gemini", "fallback"]


class StuckSuggestionResult(BaseModel):
    """Stuck suggestion bundled with the engine source metadata."""

    suggestion: StuckSuggestionPlan
    source: Literal["gemini", "fallback"]


class AIProvider(ABC):
    """Abstract interface for goal breakdown and stuck-nudge engines."""

    @abstractmethod
    def generate_goal_breakdown(
        self,
        title: str,
        description: str | None,
        target_date: date | None,
        weekly_time_budget_minutes: int,
    ) -> GoalBreakdownResult:
        """Break a broad goal into milestones and realistic weekly tasks."""

    @abstractmethod
    def generate_stuck_nudge(
        self,
        task_title: str,
        task_description: str | None,
        goal_title: str,
        blocker_reason: str | None,
    ) -> StuckSuggestionResult:
        """Suggest a smaller, realistic next step for a blocked task."""


class FallbackRuleAIProvider(AIProvider):
    """Deterministic, zero-dependency fallback provider for offline dev & resilience."""

    def generate_goal_breakdown(
        self,
        title: str,
        description: str | None,
        target_date: date | None,
        weekly_time_budget_minutes: int,
    ) -> GoalBreakdownResult:
        total_weeks = 4
        if target_date is not None:
            days_left = (target_date - date.today()).days
            if days_left > 0:
                total_weeks = max(2, min(8, (days_left + 6) // 7))

        session_minutes = max(20, min(60, weekly_time_budget_minutes // 3))
        short_title = title.strip()
        context_note = f" ({description.strip()})" if description else ""

        m2_start = max(1, total_weeks // 3)
        m3_start = max(m2_start + 1, (2 * total_weeks) // 3)

        plan = GoalBreakdownPlan(
            milestones=[
                PlannedMilestone(
                    title=f"Foundation & Setup for {short_title}",
                    description=f"Define scope, gather core resources, and build initial momentum{context_note}.",
                    tasks=[
                        PlannedTask(
                            title=f"Outline success criteria and resources for {short_title}",
                            description="Write down what 'done' looks like and bookmark 2-3 high-signal resources.",
                            week_offset=0,
                            estimated_minutes=session_minutes,
                        ),
                        PlannedTask(
                            title=f"Complete first focused starter session on {short_title}",
                            description="Set up your environment or workspace and finish one small introductory exercise.",
                            week_offset=0,
                            estimated_minutes=session_minutes,
                        ),
                    ],
                ),
                PlannedMilestone(
                    title=f"Core Execution & Practice: {short_title}",
                    description="Work through the main body of the goal in steady weekly increments.",
                    tasks=[
                        PlannedTask(
                            title=f"Build core deliverable #1 for {short_title}",
                            description="Focus on the highest-impact concept or component without aiming for perfection.",
                            week_offset=m2_start,
                            estimated_minutes=session_minutes,
                        ),
                        PlannedTask(
                            title=f"Review progress and tackle weak spots in {short_title}",
                            description="Identify what felt hardest so far and complete a targeted practice block.",
                            week_offset=min(total_weeks - 1, m2_start + 1),
                            estimated_minutes=session_minutes,
                        ),
                    ],
                ),
                PlannedMilestone(
                    title=f"Wrap-Up & Review: {short_title}",
                    description="Consolidate your work, polish outputs, and validate that the goal is complete.",
                    tasks=[
                        PlannedTask(
                            title=f"Complete final milestone check for {short_title}",
                            description="Test, review, or ship your final output against your initial success criteria.",
                            week_offset=min(total_weeks - 1, m3_start),
                            estimated_minutes=session_minutes,
                        ),
                        PlannedTask(
                            title=f"Document key takeaways from {short_title}",
                            description="Summarize what worked, what you learned, and potential next steps.",
                            week_offset=total_weeks - 1,
                            estimated_minutes=max(15, session_minutes // 2),
                        ),
                    ],
                ),
            ]
        )
        return GoalBreakdownResult(plan=plan, source="fallback")

    def generate_stuck_nudge(
        self,
        task_title: str,
        task_description: str | None,
        goal_title: str,
        blocker_reason: str | None,
    ) -> StuckSuggestionResult:
        clean_task = task_title.strip()
        if blocker_reason and blocker_reason.strip():
            step = (
                f"Spend 10 minutes writing 3 bullet points to isolate '{blocker_reason.strip()}' "
                f"and complete just the first sub-piece of '{clean_task}'."
            )
            explanation = (
                "Shrinking the task down to isolating the blocker removes overwhelm and "
                "turns an ambiguous obstacle into a concrete next action."
            )
        else:
            step = (
                f"Set a 10-minute timer and do only the smallest starting piece of '{clean_task}' "
                f"(open your workspace, draft an outline, or complete step 1)."
            )
            explanation = (
                f"Starting with a 10-minute micro-step lowers activation energy while keeping "
                f"your '{goal_title}' momentum alive."
            )

        suggestion = StuckSuggestionPlan(
            suggested_step=step,
            explanation=explanation,
            estimated_minutes=10,
            encouragement="Progress beats perfection — ten focused minutes is a real win.",
        )
        return StuckSuggestionResult(suggestion=suggestion, source="fallback")


class GeminiAIProvider(AIProvider):
    """Google Gemini Interactions API provider with automatic fallback on errors."""

    def __init__(self, api_key: str, model: str = "gemini-4-hydrogen") -> None:
        self._api_key = api_key
        self._model = model
        self._fallback = FallbackRuleAIProvider()

    def _create_client(self):
        from google import genai

        return genai.Client(api_key=self._api_key)

    def generate_goal_breakdown(
        self,
        title: str,
        description: str | None,
        target_date: date | None,
        weekly_time_budget_minutes: int,
    ) -> GoalBreakdownResult:
        target_info = target_date.isoformat() if target_date else "not specified (assume 4 weeks)"
        prompt = (
            f"Break down the following personal goal into 3 to 4 practical milestones with "
            f"realistic weekly tasks.\n"
            f"Goal title: {title}\n"
            f"Description: {description or 'None provided'}\n"
            f"Target date: {target_info}\n"
            f"Weekly time budget: {weekly_time_budget_minutes} minutes\n"
            f"Keep tasks concrete, sized within the weekly time budget, and assign week_offset "
            f"starting from 0 (this week)."
        )
        try:
            client = self._create_client()
            interaction = client.interactions.create(
                model=self._model,
                system_instruction=(
                    "You are an expert productivity coach for Done, an app helping university "
                    "students and early-career professionals turn broad goals into realistic "
                    "weekly actions. Return strictly valid JSON matching the requested schema."
                ),
                input=prompt,
                store=False,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": GoalBreakdownPlan.model_json_schema(),
                },
            )
            if not interaction.output_text:
                raise ValueError("Empty output_text returned by Gemini Interactions API")
            plan = GoalBreakdownPlan.model_validate_json(interaction.output_text)
            return GoalBreakdownResult(plan=plan, source="gemini")
        except Exception as exc:
            logger.warning(
                "Gemini goal breakdown failed (%s); falling back to rule-based provider.",
                exc,
            )
            return self._fallback.generate_goal_breakdown(
                title=title,
                description=description,
                target_date=target_date,
                weekly_time_budget_minutes=weekly_time_budget_minutes,
            )

    def generate_stuck_nudge(
        self,
        task_title: str,
        task_description: str | None,
        goal_title: str,
        blocker_reason: str | None,
    ) -> StuckSuggestionResult:
        prompt = (
            f"A user is stuck on a task and needs one tiny, realistic next step (5-20 minutes) "
            f"to regain momentum.\n"
            f"Goal: {goal_title}\n"
            f"Task: {task_title}\n"
            f"Task details: {task_description or 'None provided'}\n"
            f"Blocker reason: {blocker_reason or 'Not specified'}\n"
            f"Suggest a single concrete micro-step, briefly explain why it helps, estimate "
            f"minutes, and add one short encouraging sentence."
        )
        try:
            client = self._create_client()
            interaction = client.interactions.create(
                model=self._model,
                system_instruction=(
                    "You are a practical, empathetic productivity coach for Done. "
                    "Help blocked users take one small, concrete, low-friction next step. "
                    "Return strictly valid JSON matching the requested schema."
                ),
                input=prompt,
                store=False,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": StuckSuggestionPlan.model_json_schema(),
                },
            )
            if not interaction.output_text:
                raise ValueError("Empty output_text returned by Gemini Interactions API")
            suggestion = StuckSuggestionPlan.model_validate_json(interaction.output_text)
            return StuckSuggestionResult(suggestion=suggestion, source="gemini")
        except Exception as exc:
            logger.warning(
                "Gemini stuck nudge failed (%s); falling back to rule-based provider.",
                exc,
            )
            return self._fallback.generate_stuck_nudge(
                task_title=task_title,
                task_description=task_description,
                goal_title=goal_title,
                blocker_reason=blocker_reason,
            )


def get_ai_service() -> AIProvider:
    """FastAPI dependency returning GeminiAIProvider when configured, else fallback."""
    settings = get_settings()
    if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip():
        return GeminiAIProvider(
            api_key=settings.GEMINI_API_KEY.strip(),
            model=settings.GEMINI_MODEL,
        )
    return FallbackRuleAIProvider()
