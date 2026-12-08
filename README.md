# Done — Backend API (FastAPI)

RESTful backend for **Done — Turn Goals Into Action**, built with **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, **Pydantic v2**, and a pluggable **Google Gemini** AI service (`google-genai` Interactions API) with automatic offline fallback.

---

## Core Capabilities

- **Authentication & Users:** Email/password signup & login with Argon2 password hashing (`pwdlib`), JWT access + refresh tokens (`PyJWT`), and user weekly time-budget/timezone preferences.
- **Goals, AI Breakdown & Milestones:** Creating a goal (`POST /api/v1/goals`) automatically generates structured milestones and realistic weekly tasks when `auto_breakdown=true` (default), plus on-demand regeneration (`POST /api/v1/goals/{goal_id}/breakdown`) and full CRUD.
- **Weekly Tasks & "I'm Stuck" Nudge:** Query weekly tasks using `YYYY-WW` (e.g. `2026-50`) or `YYYY-Www` (e.g. `2026-W50`), track completion with automatic milestone status syncing, and request 5–20 minute micro-step nudges (`POST /api/v1/tasks/{task_id}/stuck`) with optional auto-creation as a micro-step task.
- **"This Week" Dashboard:** Aggregated summary (`GET /api/v1/dashboard`) of this week's tasks, overdue tasks, active goals count, weekly completion rate, and unread partner nudges.
- **Accountability Partners:** Generate expiring shareable invite links (for one goal or all active goals), accept invites, inspect partners' shared goal progress, and send/read light encouragement nudges.
- **Weekly Reflections:** Log end-of-week wins, blockers, adjustments, and mood with automatic weekly task completion snapshots and optional carry-over of incomplete tasks to next week.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Web Framework | FastAPI + Uvicorn |
| ORM & Migrations | SQLAlchemy 2.0 + Alembic (SQLite locally, PostgreSQL-ready via `DATABASE_URL`) |
| Validation & Config | Pydantic v2 + `pydantic-settings` |
| Auth & Security | PyJWT (access + refresh tokens) + `pwdlib[argon2]` |
| AI Engine | `google-genai` (`gemini-4-hydrogen`, Interactions API) + deterministic rule-based fallback |
| Testing | Pytest + HTTPX (`TestClient`) |

---

## Quick Start

### 1. Prerequisites
- Python **3.11+**

### 2. Create Virtual Environment & Install Dependencies

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and update `SECRET_KEY` (and optionally `GEMINI_API_KEY` or `DATABASE_URL`):
```powershell
Copy-Item .env.example .env
```

### 4. Run Database Migrations
```powershell
alembic upgrade head
```

### 5. Start the Development Server
```powershell
uvicorn app.main:app --reload
```

The API will be available at `http://127.0.0.1:8000`:
- **Interactive Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc Reference:** `http://127.0.0.1:8000/redoc`
- **OpenAPI JSON:** `http://127.0.0.1:8000/openapi.json`
- **Health Check:** `http://127.0.0.1:8000/health`

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `Done API` | Service title shown in OpenAPI & `/health` |
| `APP_VERSION` | `1.0.0` | API version string |
| `ENVIRONMENT` | `development` | Runtime environment (`development`, `staging`, `production`) |
| `DEBUG` | `true` | Debug mode flag |
| `DATABASE_URL` | `sqlite:///./done.db` | SQLAlchemy connection string. Switch to `postgresql+psycopg://user:pass@host:5432/done` for PostgreSQL |
| `SECRET_KEY` | *(required in prod)* | HMAC secret for signing JWTs |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token TTL in minutes |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | Refresh token TTL in days |
| `CORS_ORIGINS` | `["http://localhost:3000","http://localhost:5173"]` | JSON list of allowed CORS origins |
| `FRONTEND_BASE_URL` | `http://localhost:3000` | Base URL used when building partner invite links |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini API key. When empty, the rule-based fallback provider is used automatically |
| `GEMINI_MODEL` | `gemini-4-hydrogen` | Gemini model name used by `GeminiAIProvider` |

---

## End-to-End Quick Test (`curl`)

```bash
# 1. Register a user
curl -X POST http://127.0.0.1:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "ada@university.edu",
    "full_name": "Ada Lovelace",
    "password": "StrongPassword123!",
    "weekly_time_budget_minutes": 300
  }'

# Export the returned access_token as TOKEN
export TOKEN="<paste access_token>"

# 2. Create a goal (auto-generates milestones & weekly tasks)
curl -X POST http://127.0.0.1:8000/api/v1/goals \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Build a FastAPI portfolio project",
    "target_date": "2027-02-01",
    "auto_breakdown": true
  }'

# 3. Fetch this week's dashboard
curl http://127.0.0.1:8000/api/v1/dashboard \
  -H "Authorization: Bearer $TOKEN"

# 4. Ask for an "I'm Stuck" nudge on a task
curl -X POST http://127.0.0.1:8000/api/v1/tasks/<task_id>/stuck \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "blocker_reason": "Not sure how to structure the database models",
    "apply_as_task": true
  }'
```

---

## Running Automated Tests

```powershell
pytest -v
```

Tests run against an isolated in-memory SQLite database with the deterministic fallback AI provider (plus mocked unit tests for `GeminiAIProvider`), requiring zero external services or API keys.

---

## Additional Documentation

- [**Architecture & Database Schema**](docs/ARCHITECTURE.md) — Folder layout, Mermaid ER diagram, JWT auth lifecycle, and SQLite → PostgreSQL migration guide.
- [**REST API Contract Guide**](docs/API.md) — Complete endpoint reference with request/response payloads and status codes for Frontend & Android teams.
- [**AI Integration & Handoff Guide**](docs/AI_INTEGRATION.md) — Guide for the AI Engineering team on `AIProvider`, Gemini Interactions API structured output, prompt customization, and fallback behavior.
- [**Railway Deployment Guide**](docs/DEPLOYMENT.md) — Step-by-step guide to deploy with Railway, managed PostgreSQL, and Docker.
