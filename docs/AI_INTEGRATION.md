# AI Integration & Handoff Guide

This guide is for the **AI Engineering** team iterating on **Goal Breakdown** and the **"I'm Stuck" Nudge** engine without breaking backend or client contracts.

---

## 1. Architecture Overview

All AI logic is isolated in [`app/services/ai_service.py`](../app/services/ai_service.py) behind the abstract base class `AIProvider`:

```python
class AIProvider(ABC):
    @abstractmethod
    def generate_goal_breakdown(
        self,
        title: str,
        description: str | None,
        target_date: date | None,
        weekly_time_budget_minutes: int,
    ) -> GoalBreakdownResult: ...

    @abstractmethod
    def generate_stuck_nudge(
        self,
        task_title: str,
        task_description: str | None,
        goal_title: str,
        blocker_reason: str | None,
    ) -> StuckSuggestionResult: ...
```

### Built-In Implementations
1. **`GeminiAIProvider`** (active whenever `GEMINI_API_KEY` is non-empty):
   - Uses the current **`google-genai`** SDK (`from google import genai`) and the **Interactions API** (`client.interactions.create(...)`).
   - Defaults to model **`gemini-4-hydrogen`** (configurable via `GEMINI_MODEL`).
   - Enforces strict JSON output using `response_format={"type": "text", "mime_type": "application/json", "schema": Model.model_json_schema()}` and validates responses into `GoalBreakdownPlan` / `StuckSuggestionPlan` Pydantic models.
   - Sets `store=False` for stateless privacy-preserving requests.
   - Automatically catches network, quota, or schema errors and falls back to `FallbackRuleAIProvider` so user flows never fail with 500s.
2. **`FallbackRuleAIProvider`** (active when `GEMINI_API_KEY` is empty):
   - Generates a deterministic 3-milestone, multi-week breakdown respecting `target_date` and `weekly_time_budget_minutes`.
   - Generates a concrete 10-minute micro-step tailored to the task title and optional `blocker_reason`.

---

## 2. Response Provenance (`source` / `ai_source`)

Every breakdown and stuck suggestion response includes which engine produced it:
- `"gemini"` — live Gemini model output
- `"fallback"` — deterministic rule-based fallback

This is also stored in `stuck_logs.ai_source` for analytics and evaluation.

---

## 3. How to Customize or Swap the AI Engine

### Option A: Tune Prompts or Model
- Change `GEMINI_MODEL` in `.env` (e.g., `gemini-4-hydrogen`, `gemini-4-argon`, or `gemini-3.5-flash-lite`).
- Edit the `system_instruction` and user `prompt` templates inside `GeminiAIProvider` in `app/services/ai_service.py`.

### Option B: Plug in a Custom Provider or External AI Microservice
1. Subclass `AIProvider` and return `GoalBreakdownResult` / `StuckSuggestionResult` conforming to the Pydantic schemas (`GoalBreakdownPlan`, `StuckSuggestionPlan`).
2. Return your new provider from `get_ai_service()` in `app/services/ai_service.py`.
3. Zero changes are needed in `app/api/v1/goals.py` or `app/api/v1/tasks.py`.

---

## 4. Enabling Live Gemini Locally

1. Obtain a Gemini API key from Google AI Studio.
2. Set it in `.env`:
   ```env
   GEMINI_API_KEY=your-api-key-here
   GEMINI_MODEL=gemini-4-hydrogen
   ```
3. Restart `uvicorn` and verify `GET /health` reports `"ai_provider": "gemini"`.
