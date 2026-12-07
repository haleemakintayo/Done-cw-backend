"""Tests for goals, AI auto-breakdown, manual breakdown, milestones, and ownership."""

from fastapi.testclient import TestClient


def test_create_goal_with_auto_breakdown_and_milestones(
    client: TestClient,
    auth_headers: dict[str, str],
    partner_headers: dict[str, str],
) -> None:
    # Create goal with auto_breakdown=True (default)
    create_resp = client.post(
        "/api/v1/goals",
        headers=auth_headers,
        json={
            "title": "Learn FastAPI & Ship Backend",
            "description": "Build REST endpoints and tests",
            "category": "Coding",
            "target_date": "2027-02-01",
            "auto_breakdown": True,
        },
    )
    assert create_resp.status_code == 201
    goal = create_resp.json()
    assert goal["breakdown_source"] == "fallback"
    assert goal["total_milestones"] == 3
    assert goal["total_tasks"] >= 6
    assert goal["progress_percent"] == 0.0
    assert len(goal["milestones"]) == 3

    goal_id = goal["id"]

    # List active goals
    list_resp = client.get("/api/v1/goals", headers=auth_headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    # Add a custom milestone
    ms_resp = client.post(
        f"/api/v1/goals/{goal_id}/milestones",
        headers=auth_headers,
        json={"title": "Deploy to Cloud", "description": "Set up CI/CD and Postgres"},
    )
    assert ms_resp.status_code == 201
    ms_id = ms_resp.json()["id"]

    # Update milestone
    patch_ms = client.patch(
        f"/api/v1/goals/{goal_id}/milestones/{ms_id}",
        headers=auth_headers,
        json={"status": "in_progress"},
    )
    assert patch_ms.status_code == 200
    assert patch_ms.json()["status"] == "in_progress"

    # Cross-user access returns 404
    other_get = client.get(f"/api/v1/goals/{goal_id}", headers=partner_headers)
    assert other_get.status_code == 404

    # Pause goal and verify active vs all filtering
    patch_goal = client.patch(
        f"/api/v1/goals/{goal_id}",
        headers=auth_headers,
        json={"status": "paused"},
    )
    assert patch_goal.status_code == 200
    assert len(client.get("/api/v1/goals", headers=auth_headers).json()) == 0
    assert len(client.get("/api/v1/goals?status=all", headers=auth_headers).json()) == 1

    # Delete milestone & goal
    assert (
        client.delete(
            f"/api/v1/goals/{goal_id}/milestones/{ms_id}", headers=auth_headers
        ).status_code
        == 204
    )
    assert (
        client.delete(f"/api/v1/goals/{goal_id}", headers=auth_headers).status_code
        == 204
    )
    assert client.get(f"/api/v1/goals/{goal_id}", headers=auth_headers).status_code == 404


def test_create_goal_without_breakdown_then_trigger_breakdown(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    resp = client.post(
        "/api/v1/goals",
        headers=auth_headers,
        json={"title": "Read Clean Architecture", "auto_breakdown": False},
    )
    assert resp.status_code == 201
    goal = resp.json()
    assert goal["total_milestones"] == 0
    assert goal["breakdown_source"] is None

    bd = client.post(
        f"/api/v1/goals/{goal['id']}/breakdown",
        headers=auth_headers,
        json={"replace_existing": True},
    )
    assert bd.status_code == 200
    assert bd.json()["total_milestones"] == 3
    assert bd.json()["breakdown_source"] == "fallback"
