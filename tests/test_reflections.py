"""Tests for weekly reflections and optional incomplete task carry-over."""

from fastapi.testclient import TestClient


def test_weekly_reflection_and_task_carry_over(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    goal = client.post(
        "/api/v1/goals",
        headers=auth_headers,
        json={"title": "Finish Capstone Paper", "auto_breakdown": False},
    ).json()
    ms = client.post(
        f"/api/v1/goals/{goal['id']}/milestones",
        headers=auth_headers,
        json={"title": "Drafting"},
    ).json()

    t_done = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={
            "milestone_id": ms["id"],
            "title": "Write introduction",
            "scheduled_week": "2026-W50",
        },
    ).json()
    t_pending = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={
            "milestone_id": ms["id"],
            "title": "Write methodology section",
            "scheduled_week": "2026-W50",
        },
    ).json()

    client.patch(
        f"/api/v1/tasks/{t_done['id']}",
        headers=auth_headers,
        json={"status": "completed"},
    )

    # Submit reflection with reschedule_incomplete_to_next_week=True
    refl = client.post(
        "/api/v1/reflections",
        headers=auth_headers,
        json={
            "week": "2026-50",
            "goal_id": goal["id"],
            "wins": "Finished the entire introduction section.",
            "blockers": "Lab work ran late on Thursday.",
            "next_week_adjustments": "Block 2 hours on Tuesday morning.",
            "mood_score": 4,
            "reschedule_incomplete_to_next_week": True,
        },
    )
    assert refl.status_code == 201
    data = refl.json()
    assert data["week"] == "2026-W50"
    assert data["total_tasks_count"] == 2
    assert data["completed_tasks_count"] == 1
    assert data["carried_over_count"] == 1

    # Pending task is now scheduled in 2026-W51; completed task stayed in 2026-W50
    moved_task = client.get(
        f"/api/v1/tasks/{t_pending['id']}", headers=auth_headers
    ).json()
    stayed_task = client.get(
        f"/api/v1/tasks/{t_done['id']}", headers=auth_headers
    ).json()
    assert moved_task["scheduled_week"] == "2026-W51"
    assert stayed_task["scheduled_week"] == "2026-W50"

    # List reflections
    listing = client.get("/api/v1/reflections?week=2026-50", headers=auth_headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 1
