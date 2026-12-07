"""Tests for tasks, week filtering, 'I'm Stuck', dashboard, and GeminiAIProvider."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.services.ai_service import GeminiAIProvider, GoalBreakdownPlan, StuckSuggestionPlan


def test_tasks_week_filter_completion_stuck_and_dashboard(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    # Create goal + milestone
    goal = client.post(
        "/api/v1/goals",
        headers=auth_headers,
        json={"title": "Master Algorithms", "auto_breakdown": False},
    ).json()
    milestone = client.post(
        f"/api/v1/goals/{goal['id']}/milestones",
        headers=auth_headers,
        json={"title": "Dynamic Programming"},
    ).json()

    # Create a task using PRD shorthand YYYY-WW
    t1 = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={
            "milestone_id": milestone["id"],
            "title": "Solve 5 DP problems",
            "scheduled_week": "2026-50",
            "estimated_minutes": 60,
        },
    )
    assert t1.status_code == 201
    task1 = t1.json()
    assert task1["scheduled_week"] == "2026-W50"

    # Create an overdue task in an earlier week
    t2 = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={
            "milestone_id": milestone["id"],
            "title": "Review recursion basics",
            "scheduled_week": "2026-W48",
            "estimated_minutes": 30,
        },
    )
    assert t2.status_code == 201

    # Query with both YYYY-WW and YYYY-Www
    by_short = client.get("/api/v1/tasks?week=2026-50", headers=auth_headers)
    by_iso = client.get("/api/v1/tasks?week=2026-W50", headers=auth_headers)
    assert by_short.status_code == 200
    assert by_iso.status_code == 200
    assert len(by_short.json()) == 1
    assert by_short.json()[0]["id"] == by_iso.json()[0]["id"]

    # Invalid week returns 422
    bad_week = client.get("/api/v1/tasks?week=2026-99", headers=auth_headers)
    assert bad_week.status_code == 422

    # Request "I'm Stuck" without auto-creating a task
    stuck_preview = client.post(
        f"/api/v1/tasks/{task1['id']}/stuck",
        headers=auth_headers,
        json={"blocker_reason": "State transitions are confusing", "apply_as_task": False},
    )
    assert stuck_preview.status_code == 200
    assert stuck_preview.json()["ai_source"] == "fallback"
    assert stuck_preview.json()["created_task"] is None

    # Request "I'm Stuck" with apply_as_task=True
    stuck_apply = client.post(
        f"/api/v1/tasks/{task1['id']}/stuck",
        headers=auth_headers,
        json={"blocker_reason": "Too big", "apply_as_task": True},
    )
    assert stuck_apply.status_code == 200
    created_micro = stuck_apply.json()["created_task"]
    assert created_micro is not None
    assert created_micro["is_micro_step"] is True
    assert created_micro["parent_task_id"] == task1["id"]

    # Mark task1 completed -> sets completed_at and updates progress
    done = client.patch(
        f"/api/v1/tasks/{task1['id']}",
        headers=auth_headers,
        json={"status": "completed"},
    )
    assert done.status_code == 200
    assert done.json()["status"] == "completed"
    assert done.json()["completed_at"] is not None

    # Dashboard for 2026-W50 shows 2 tasks (1 completed = 50%), 1 overdue task
    dash = client.get("/api/v1/dashboard?week=2026-50", headers=auth_headers)
    assert dash.status_code == 200
    dash_data = dash.json()
    assert dash_data["current_week"] == "2026-W50"
    assert dash_data["weekly_total_count"] == 2
    assert dash_data["weekly_completed_count"] == 1
    assert dash_data["weekly_completion_rate"] == 50.0
    assert len(dash_data["overdue_tasks"]) == 1


def test_gemini_ai_provider_uses_interactions_api_and_falls_back_on_error() -> None:
    provider = GeminiAIProvider(api_key="test-key", model="gemini-4-hydrogen")

    # 1. Verify happy path structured output with mocked google.genai Client
    mock_plan_json = GoalBreakdownPlan(
        milestones=[
            {
                "title": "M1",
                "description": "Start",
                "tasks": [
                    {
                        "title": "T1",
                        "description": "Do T1",
                        "week_offset": 0,
                        "estimated_minutes": 30,
                    }
                ],
            }
        ]
    ).model_dump_json()

    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=mock_plan_json
    )

    with patch.object(provider, "_create_client", return_value=mock_client):
        result = provider.generate_goal_breakdown(
            title="Learn Rust",
            description=None,
            target_date=None,
            weekly_time_budget_minutes=240,
        )

    assert result.source == "gemini"
    assert result.plan.milestones[0].title == "M1"
    call_kwargs = mock_client.interactions.create.call_args.kwargs
    assert call_kwargs["model"] == "gemini-4-hydrogen"
    assert call_kwargs["store"] is False
    assert call_kwargs["response_format"]["mime_type"] == "application/json"

    # 2. Verify automatic fallback when Gemini API raises an error
    failing_client = MagicMock()
    failing_client.interactions.create.side_effect = RuntimeError("API unavailable")

    with patch.object(provider, "_create_client", return_value=failing_client):
        stuck_res = provider.generate_stuck_nudge(
            task_title="Write unit tests",
            task_description=None,
            goal_title="Ship API",
            blocker_reason="Mocking feels hard",
        )

    assert stuck_res.source == "fallback"
    assert isinstance(stuck_res.suggestion, StuckSuggestionPlan)
