"""FastAPI application entry point for Done — Turn Goals Into Action."""

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.common import HealthResponse

settings = get_settings()

OPENAPI_TAGS = [
    {
        "name": "Health",
        "description": "Service liveness, database connectivity, and AI engine status.",
    },
    {
        "name": "Authentication",
        "description": "User registration, email/password login, and JWT access/refresh token rotation.",
    },
    {
        "name": "Users",
        "description": "Authenticated user profile, weekly time budget, and timezone preferences.",
    },
    {
        "name": "Dashboard",
        "description": "'This Week' home overview: immediate tasks, overdue items, weekly completion rate, and unread nudges.",
    },
    {
        "name": "Goals & Milestones",
        "description": "Create goals with automatic AI breakdown, track roadmap progress, and manage milestones.",
    },
    {
        "name": "Tasks & Planning",
        "description": "Weekly task scheduling (`YYYY-WW` / `YYYY-Www`), status updates, and the 'I'm Stuck' micro-step nudge engine.",
    },
    {
        "name": "Accountability Partners",
        "description": "Generate shareable expiring invite links, view partnered users' shared goal progress, and send light nudges.",
    },
    {
        "name": "Weekly Reflections",
        "description": "End-of-week reviews logging wins, blockers, completion snapshots, and optional carry-over of incomplete tasks.",
    },
]

APP_DESCRIPTION = """
**Done** is a goal-execution REST API that helps users convert broad goals into manageable weekly actions, track progress, unblock stuck tasks, and stay accountable with peers.

### Quick Authentication Guide (Swagger UI)
1. Call **`POST /api/v1/auth/register`** or **`POST /api/v1/auth/login`**.
2. Copy the returned `access_token`.
3. Click **Authorize** at the top right and paste the token.

### Week Parameter Format
Endpoints accepting a `week` parameter (such as `GET /api/v1/tasks?week=2026-50`) accept both **`YYYY-WW`** (PRD shorthand) and **`YYYY-Www`** (canonical ISO 8601), normalizing internally to `YYYY-Www`.
"""


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=APP_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["Health"],
        summary="Health and readiness check",
    )
    def health_check(db: Session = Depends(get_db)) -> HealthResponse:
        db_status = "connected"
        overall = "ok"
        try:
            db.execute(text("SELECT 1"))
        except Exception:
            db_status = "error"
            overall = "degraded"

        ai_mode = "gemini" if settings.GEMINI_API_KEY.strip() else "fallback"
        return HealthResponse(
            status=overall,  # type: ignore[arg-type]
            app_name=settings.APP_NAME,
            version=settings.APP_VERSION,
            database=db_status,  # type: ignore[arg-type]
            ai_provider=ai_mode,  # type: ignore[arg-type]
        )

    application.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return application


app = create_app()
