# REST API Contract Guide

Base URL (local): `http://127.0.0.1:8000`
API Prefix: `/api/v1`
Interactive Docs: `/docs` (Swagger UI) and `/redoc` (ReDoc)

---

## Conventions

- **Authentication:** All endpoints except `/health` and `/api/v1/auth/*` require header `Authorization: Bearer <access_token>`.
- **Error Format:** JSON object `{ "detail": "<human-readable error message>" }`.
- **Week Format:** Any `week` query parameter or payload field accepts both **`YYYY-WW`** (e.g. `2026-50`) and **`YYYY-Www`** (e.g. `2026-W50`). All responses return canonical **`YYYY-Www`**. Invalid weeks return `422 Unprocessable Entity`.
- **Ownership:** Accessing another user's goal, milestone, task, or nudge returns `404 Not Found`.

---

## Endpoint Directory

### Health
| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/health` | No | Service health, DB connectivity, and active AI provider (`gemini` or `fallback`) |

### Authentication & Users
| Method | Path | Auth | Status | Description |
|---|---|---|---|---|
| `POST` | `/api/v1/auth/register` | No | `201` | Create account, returns `access_token`, `refresh_token`, and `user` |
| `POST` | `/api/v1/auth/login` | No | `200` | Authenticate with email/password, returns tokens and `user` |
| `POST` | `/api/v1/auth/refresh` | No | `200` | Exchange `refresh_token` for fresh token pair |
| `GET` | `/api/v1/users/me` | Yes | `200` | Retrieve current user profile, weekly time budget, and timezone |
| `PATCH` | `/api/v1/users/me` | Yes | `200` | Update `full_name`, `weekly_time_budget_minutes`, or `timezone` |

### Dashboard
| Method | Path | Auth | Status | Description |
|---|---|---|---|---|
| `GET` | `/api/v1/dashboard` | Yes | `200` | Optional `?week=YYYY-WW`. Returns `this_week_tasks`, `overdue_tasks`, `active_goals_count`, `weekly_completion_rate`, `unread_nudges_count` |

### Goals & Milestones
| Method | Path | Auth | Status | Description |
|---|---|---|---|---|
| `GET` | `/api/v1/goals` | Yes | `200` | List user goals (`?status=active` by default; pass `?status=all` for all statuses) |
| `POST` | `/api/v1/goals` | Yes | `201` | Create goal. When `auto_breakdown=true` (default), generates milestones & weekly tasks |
| `GET` | `/api/v1/goals/{goal_id}` | Yes | `200` | Full goal roadmap with milestones, nested tasks, and progress percentages |
| `PATCH` | `/api/v1/goals/{goal_id}` | Yes | `200` | Update goal title, description, target date, budget, or status |
| `DELETE` | `/api/v1/goals/{goal_id}` | Yes | `204` | Delete goal and cascade milestones/tasks |
| `POST` | `/api/v1/goals/{goal_id}/breakdown` | Yes | `200` | Generate (or replace with `replace_existing=true`) AI milestones & tasks |
| `POST` | `/api/v1/goals/{goal_id}/milestones` | Yes | `201` | Add a milestone to an existing goal |
| `PATCH` | `/api/v1/goals/{goal_id}/milestones/{milestone_id}` | Yes | `200` | Update milestone title, target date, order, or status |
| `DELETE` | `/api/v1/goals/{goal_id}/milestones/{milestone_id}` | Yes | `204` | Delete milestone and its tasks |

### Tasks & Planning
| Method | Path | Auth | Status | Description |
|---|---|---|---|---|
| `GET` | `/api/v1/tasks` | Yes | `200` | Filter by `?week=YYYY-WW`, `?goal_id=`, `?status=`, `?overdue=true` |
| `POST` | `/api/v1/tasks` | Yes | `201` | Create a new task under an owned milestone |
| `GET` | `/api/v1/tasks/{task_id}` | Yes | `200` | Fetch a single task |
| `PATCH` | `/api/v1/tasks/{task_id}` | Yes | `200` | Edit, reschedule `scheduled_week`, or mark `status: "completed"` |
| `DELETE` | `/api/v1/tasks/{task_id}` | Yes | `204` | Delete a task |
| `POST` | `/api/v1/tasks/{task_id}/stuck` | Yes | `200` | Get a smaller 5–20 min micro-step suggestion (`apply_as_task=true` saves it as a task) |

### Accountability Partners
| Method | Path | Auth | Status | Description |
|---|---|---|---|---|
| `POST` | `/api/v1/partners/invite` | Yes | `201` | Generate expiring invite token & URL (optional `goal_id`) |
| `GET` | `/api/v1/partners/invites` | Yes | `200` | List invites created by current user |
| `POST` | `/api/v1/partners/accept` | Yes | `201` | Redeem an invite `token` to start an active partnership |
| `GET` | `/api/v1/partners/shared-goals` | Yes | `200` | View progress summaries of goals shared with current user |
| `POST` | `/api/v1/partners/nudges` | Yes | `201` | Send a short encouragement message (`<=280` chars) on an active partnership |
| `GET` | `/api/v1/partners/nudges` | Yes | `200` | List nudges received by current user (`?unread_only=true`) |
| `PATCH` | `/api/v1/partners/nudges/{nudge_id}/read` | Yes | `200` | Mark a received nudge as read |

### Weekly Reflections
| Method | Path | Auth | Status | Description |
|---|---|---|---|---|
| `POST` | `/api/v1/reflections` | Yes | `201` | Submit weekly reflection (`reschedule_incomplete_to_next_week=true` carries over pending tasks) |
| `GET` | `/api/v1/reflections` | Yes | `200` | List past reflections (optional `?week=` and `?goal_id=`) |

---

## Sample Payloads

### Create Goal (`POST /api/v1/goals`)
**Request:**
```json
{
  "title": "Prepare for Algorithms Final Exam",
  "description": "Cover dynamic programming, graphs, and greedy algorithms",
  "category": "Academics",
  "target_date": "2027-01-20",
  "weekly_time_budget_minutes": 360,
  "auto_breakdown": true
}
```
**Response (`201 Created`):**
```json
{
  "id": "b1f2c3d4-...",
  "title": "Prepare for Algorithms Final Exam",
  "status": "active",
  "total_milestones": 3,
  "completed_milestones": 0,
  "total_tasks": 6,
  "completed_tasks": 0,
  "progress_percent": 0.0,
  "breakdown_source": "fallback",
  "milestones": [ ... ]
}
```

### "I'm Stuck" Nudge (`POST /api/v1/tasks/{task_id}/stuck`)
**Request:**
```json
{
  "blocker_reason": "Dynamic programming recurrence relations feel confusing",
  "apply_as_task": true
}
```
**Response (`200 OK`):**
```json
{
  "task_id": "a9e8d7c6-...",
  "suggested_step": "Spend 10 minutes writing 3 bullet points to isolate 'Dynamic programming recurrence relations feel confusing'...",
  "explanation": "Shrinking the task down to isolating the blocker removes overwhelm...",
  "estimated_minutes": 10,
  "encouragement": "Progress beats perfection — ten focused minutes is a real win.",
  "ai_source": "fallback",
  "created_task": {
    "id": "f4e3d2c1-...",
    "is_micro_step": true,
    "parent_task_id": "a9e8d7c6-...",
    "estimated_minutes": 10
  }
}
```
