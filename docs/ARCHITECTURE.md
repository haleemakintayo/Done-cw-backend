# Architecture & Database Design

## 1. Layered Project Layout

```text
Done(cw)backend/
├── alembic/                  # Database migrations (SQLite batch mode + PostgreSQL compatible)
├── app/
│   ├── main.py               # FastAPI app factory, CORS, OpenAPI metadata, /health
│   ├── core/                 # Settings (pydantic-settings), SQLAlchemy engine, JWT + Argon2 security
│   ├── models/               # SQLAlchemy 2.0 ORM models (UUID4 string primary keys, UTC timestamps)
│   ├── schemas/              # Pydantic v2 request/response contracts with OpenAPI examples
│   ├── services/             # Business logic: ISO week utils, pluggable AI service, progress & partner logic
│   └── api/
│       ├── deps.py           # HTTPBearer auth dependency & DB session alias
│       └── v1/               # Versioned REST routers mounted at /api/v1
├── docs/                     # Architecture, API contract, and AI integration guides
└── tests/                    # Pytest integration & unit test suite
```

### Design Principles
- **Thin Routers, Reusable Services:** Route handlers validate input, enforce ownership, and delegate computation (progress math, AI breakdown persistence, ISO week parsing, partner queries) to `app/services/`.
- **Database Portability:** All primary keys are `String(36)` UUID4 values, timestamps are timezone-aware UTC, SQLite enforces `PRAGMA foreign_keys=ON`, and Alembic uses `render_as_batch=True` only when `DATABASE_URL` starts with `sqlite`.
- **Resilient AI Abstraction:** Endpoints depend on `AIProvider` via FastAPI `Depends(get_ai_service)`, decoupling route contracts from the underlying LLM SDK.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ GOALS : owns
    USERS ||--o{ TASKS : owns
    USERS ||--o{ WEEKLY_REFLECTIONS : writes
    USERS ||--o{ PARTNER_INVITES : creates
    USERS ||--o{ PARTNERSHIPS : "owner or partner"
    USERS ||--o{ NUDGES : "sends or receives"
    GOALS ||--o{ MILESTONES : contains
    GOALS ||--o{ TASKS : tracks
    MILESTONES ||--o{ TASKS : groups
    TASKS ||--o{ STUCK_LOGS : records
    TASKS ||--o{ TASKS : "parent_task_id (micro-step)"
    PARTNERSHIPS ||--o{ NUDGES : carries

    USERS {
        string id PK
        string email UK
        string full_name
        string hashed_password
        int weekly_time_budget_minutes
        string timezone
        bool is_active
    }
    GOALS {
        string id PK
        string user_id FK
        string title
        string status
        date target_date
        int weekly_time_budget_minutes
    }
    MILESTONES {
        string id PK
        string goal_id FK
        string title
        int order_index
        string status
        date target_date
    }
    TASKS {
        string id PK
        string milestone_id FK
        string goal_id FK
        string user_id FK
        string title
        string scheduled_week
        date due_date
        int estimated_minutes
        string status
        bool is_micro_step
        string parent_task_id FK
    }
    STUCK_LOGS {
        string id PK
        string task_id FK
        string user_id FK
        string blocker_reason
        string suggested_step
        string ai_source
        string applied_task_id FK
    }
    PARTNER_INVITES {
        string id PK
        string inviter_id FK
        string goal_id FK
        string token UK
        string status
        datetime expires_at
    }
    PARTNERSHIPS {
        string id PK
        string owner_id FK
        string partner_id FK
        string goal_id FK
        string status
    }
    NUDGES {
        string id PK
        string partnership_id FK
        string sender_id FK
        string recipient_id FK
        string goal_id FK
        string message
        bool is_read
    }
    WEEKLY_REFLECTIONS {
        string id PK
        string user_id FK
        string goal_id FK
        string week
        string wins
        string blockers
        int completed_tasks_count
        int total_tasks_count
        int carried_over_count
    }
```

---

## 3. Authentication & Token Lifecycle

1. Client calls `POST /api/v1/auth/register` or `POST /api/v1/auth/login`.
2. Server hashes/verifies password with **Argon2** (`pwdlib`) and signs two JWTs (`PyJWT`):
   - **Access Token** (`type="access"`, default 30 min TTL) — sent in `Authorization: Bearer <token>`.
   - **Refresh Token** (`type="refresh"`, default 7 day TTL) — exchanged via `POST /api/v1/auth/refresh` for a fresh pair.
3. `app/api/deps.py::get_current_user` rejects missing, expired, malformed, or wrong-type (e.g., refresh token passed as bearer) tokens with `401 Unauthorized`.

---

## 4. Switching from SQLite to PostgreSQL

No code changes are required:
1. Provision a PostgreSQL database.
2. Update `.env`:
   ```env
   DATABASE_URL=postgresql+psycopg://postgres:password@localhost:5432/done
   ```
3. Apply migrations:
   ```bash
   alembic upgrade head
   ```
