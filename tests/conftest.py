"""Pytest fixtures providing isolated SQLite DB, TestClient, and authenticated users."""

from collections.abc import Generator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.database import Base, enable_sqlite_foreign_keys, get_db
from app.main import app as fastapi_app
from app.services.ai_service import FallbackRuleAIProvider, get_ai_service


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create a fresh in-memory SQLite database per test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    enable_sqlite_foreign_keys(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Return a FastAPI TestClient wired to the isolated test DB and fallback AI."""
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    fastapi_app.dependency_overrides[get_ai_service] = lambda: FallbackRuleAIProvider()
    with TestClient(fastapi_app) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()


def register_and_get_headers(
    client: TestClient,
    email: str,
    full_name: str = "Test User",
    password: str = "StrongPass123!",
) -> tuple[dict[str, str], dict]:
    """Helper to register a user and return `(auth_headers, auth_response_json)`."""
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": password,
            "weekly_time_budget_minutes": 300,
            "timezone": "UTC",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return headers, data


@pytest.fixture()
def auth_headers(client: TestClient) -> dict[str, str]:
    """Authenticated headers for primary test user."""
    headers, _ = register_and_get_headers(client, "ada@university.edu", "Ada Lovelace")
    return headers


@pytest.fixture()
def partner_headers(client: TestClient) -> dict[str, str]:
    """Authenticated headers for second test user (accountability partner)."""
    headers, _ = register_and_get_headers(client, "grace@university.edu", "Grace Hopper")
    return headers
