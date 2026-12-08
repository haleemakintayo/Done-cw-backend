"""Tests for /health, authentication, token refresh, and /users/me endpoints."""

from fastapi.testclient import TestClient

from app.core.config import Settings


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["ai_provider"] in ("gemini", "fallback")


def test_register_login_refresh_and_user_profile(client: TestClient) -> None:
    # Register
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Student@Example.edu",
            "full_name": "Alex Rivera",
            "password": "MyPassword123!",
            "weekly_time_budget_minutes": 240,
            "timezone": "America/New_York",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["token_type"] == "bearer"
    assert reg_data["user"]["email"] == "student@example.edu"
    assert reg_data["user"]["weekly_time_budget_minutes"] == 240

    # Duplicate email returns 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "student@example.edu",
            "full_name": "Alex Duplicate",
            "password": "MyPassword123!",
        },
    )
    assert dup.status_code == 409

    # Wrong password returns 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "student@example.edu", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "student@example.edu", "password": "MyPassword123!"},
    )
    assert login.status_code == 200
    tokens = login.json()

    # Refresh token cannot be used as Bearer access token
    wrong_type = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
    )
    assert wrong_type.status_code == 401

    # Refresh endpoint issues fresh tokens
    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refreshed.status_code == 200
    new_access = refreshed.json()["access_token"]

    # GET /users/me
    me = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert me.status_code == 200
    assert me.json()["full_name"] == "Alex Rivera"

    # PATCH /users/me
    updated = client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {new_access}"},
        json={"weekly_time_budget_minutes": 420, "timezone": "Europe/London"},
    )
    assert updated.status_code == 200
    assert updated.json()["weekly_time_budget_minutes"] == 420
    assert updated.json()["timezone"] == "Europe/London"


def test_unauthenticated_access_rejected(client: TestClient) -> None:
    assert client.get("/api/v1/users/me").status_code == 401
    assert client.get("/api/v1/goals").status_code == 401
    assert client.get("/api/v1/tasks").status_code == 401


def test_settings_normalizes_railway_database_url_and_cors() -> None:
    s1 = Settings(
        DATABASE_URL="postgres://user:pass@host:5432/done",
        CORS_ORIGINS="https://done.vercel.app, http://localhost:3000",
    )
    assert s1.DATABASE_URL == "postgresql+psycopg://user:pass@host:5432/done"
    assert s1.CORS_ORIGINS == ["https://done.vercel.app", "http://localhost:3000"]

    s2 = Settings(
        DATABASE_URL="postgresql://user:pass@host:5432/done",
        CORS_ORIGINS='["https://done.vercel.app"]',
    )
    assert s2.DATABASE_URL == "postgresql+psycopg://user:pass@host:5432/done"
    assert s2.CORS_ORIGINS == ["https://done.vercel.app"]
