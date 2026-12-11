"""Tests for accountability partner invites, shared goals, and nudges."""

from fastapi.testclient import TestClient


def test_partner_invite_accept_shared_goals_and_nudges(
    client: TestClient,
    auth_headers: dict[str, str],
    partner_headers: dict[str, str],
) -> None:
    # Owner creates a goal with tasks and completes one task
    goal = client.post(
        "/api/v1/goals",
        headers=auth_headers,
        json={"title": "Run a 5K", "auto_breakdown": True},
    ).json()
    first_task_id = goal["milestones"][0]["tasks"][0]["id"]
    client.patch(
        f"/api/v1/tasks/{first_task_id}",
        headers=auth_headers,
        json={"status": "completed"},
    )

    # Owner generates a shareable invite link
    invite_resp = client.post(
        "/api/v1/partners/invite",
        headers=auth_headers,
        json={"goal_id": goal["id"]},
    )
    assert invite_resp.status_code == 201
    invite = invite_resp.json()
    assert invite["token"] in invite["invite_url"]

    # Owner cannot accept their own invite
    self_accept = client.post(
        "/api/v1/partners/accept",
        headers=auth_headers,
        json={"token": invite["token"]},
    )
    assert self_accept.status_code == 400

    # Partner accepts the invite
    accept = client.post(
        "/api/v1/partners/accept",
        headers=partner_headers,
        json={"token": invite["token"]},
    )
    assert accept.status_code == 201
    partnership_id = accept.json()["id"]

    # Reusing an already accepted token returns 400
    reuse = client.post(
        "/api/v1/partners/accept",
        headers=partner_headers,
        json={"token": invite["token"]},
    )
    assert reuse.status_code == 400

    # Partner views shared goals progress
    shared = client.get("/api/v1/partners/shared-goals", headers=partner_headers)
    assert shared.status_code == 200
    items = shared.json()
    assert len(items) == 1
    assert items[0]["goal_id"] == goal["id"]
    assert items[0]["completed_tasks"] == 1
    assert items[0]["progress_percent"] > 0

    # Partner sends a nudge to owner
    nudge = client.post(
        "/api/v1/partners/nudges",
        headers=partner_headers,
        json={
            "partnership_id": partnership_id,
            "message": "Awesome progress on your 5K plan!",
        },
    )
    assert nudge.status_code == 201
    nudge_id = nudge.json()["id"]

    # Owner lists unread nudges and marks it read
    unread = client.get(
        "/api/v1/partners/nudges?unread_only=true", headers=auth_headers
    )
    assert unread.status_code == 200
    assert len(unread.json()) == 1

    read = client.patch(
        f"/api/v1/partners/nudges/{nudge_id}/read", headers=auth_headers
    )
    assert read.status_code == 200
    assert read.json()["is_read"] is True

    unread_after = client.get(
        "/api/v1/partners/nudges?unread_only=true", headers=auth_headers
    )
    assert len(unread_after.json()) == 0


def test_partner_invite_uses_request_origin_when_frontend_url_is_default(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    headers = {**auth_headers, "Origin": "https://done-app.vercel.app"}
    resp = client.post("/api/v1/partners/invite", headers=headers, json={})
    assert resp.status_code == 201
    invite = resp.json()
    assert invite["invite_url"].startswith(
        "https://done-app.vercel.app/partners/accept?token="
    )
