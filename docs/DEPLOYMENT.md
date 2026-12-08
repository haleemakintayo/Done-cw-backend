# Deploying Done Backend to Railway

This repository is pre-configured for zero-ops deployment on **Railway** using [`Dockerfile`](../Dockerfile) and [`railway.toml`](../railway.toml).

---

## 1. Prerequisites

- Code pushed to your GitHub repository.
- A [Railway](https://railway.app) account connected to your GitHub account.

---

## 2. Step-by-Step Railway Setup

### Step 1: Create a Project & Add PostgreSQL
1. In the Railway dashboard, click **New Project** → **Deploy from GitHub repo** and select `Done(cw)backend`.
2. Inside the project canvas, click **+ New** → **Database** → **Add PostgreSQL**.

### Step 2: Configure Environment Variables on the Backend Service
Open your backend service → **Variables** tab → add the following variables:

| Variable | Value | Notes |
|---|---|---|
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` | References Railway's Postgres service; `config.py` automatically normalizes `postgres://` / `postgresql://` to `postgresql+psycopg://` |
| `SECRET_KEY` | *(long random string)* | Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `ENVIRONMENT` | `production` | |
| `DEBUG` | `false` | |
| `CORS_ORIGINS` | `https://your-frontend.vercel.app,http://localhost:3000` | Comma-separated or JSON array of allowed frontend origins |
| `FRONTEND_BASE_URL` | `https://your-frontend.vercel.app` | Base URL used when generating partner invite links |
| `GEMINI_API_KEY` | *(optional)* | Add your Google AI Studio key for live Gemini breakdowns, or leave blank to use the rule-based fallback |
| `GEMINI_MODEL` | `gemini-4-hydrogen` | Optional override |

> [!NOTE]
> Railway automatically injects `PORT`. The `Dockerfile` runs `alembic upgrade head` before starting `uvicorn` on `0.0.0.0:$PORT`, and `railway.toml` monitors `/health`.

### Step 3: Generate a Public Domain & Verify
1. Go to **Settings** → **Networking** → **Generate Domain**.
2. Once deployed, verify:
   - `GET https://<your-app>.up.railway.app/health` → returns `"status": "ok"` and `"database": "connected"`.
   - `https://<your-app>.up.railway.app/docs` → interactive Swagger UI.

---

## 3. Testing the Production Container Locally (Optional)

If you have Docker Desktop installed, you can test the exact PostgreSQL + Docker setup locally:

```powershell
docker compose up --build
```

This starts PostgreSQL 16 on port `5432` and the FastAPI app on `http://127.0.0.1:8000` (running `alembic upgrade head` automatically).
