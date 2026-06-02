"""
Azure Functions timer-trigger pipeline for the weekly proactive nudge.

Pipeline:
1. For each user with nudge_aggressiveness != "off":
   a. Fetch their active budgets + goals from the backend API (HTTP call)
   b. Compute BudgetStatus + GoalStatus via finance_engine (shared code)
   c. Build a structured "numbers" payload (no raw transactions sent to LLM)
   d. Call Claude via get_llm_client() with the numbers payload
   e. Parse the model's nudge text + risk flags
   f. Send via Resend email API
   g. Log the run (nudge_text, numbers_snapshot, user_id, timestamp) for evals

This module contains the pure async pipeline logic.
The Azure Function binding (timer trigger) lives in nudge_agent_func.py.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

import httpx

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Backend API base URL — set RAYCASH_BACKEND_URL in the Azure Function config.
# ---------------------------------------------------------------------------
BACKEND_URL = os.environ.get("RAYCASH_BACKEND_URL", "http://localhost:8000")


# ---------------------------------------------------------------------------
# LLM client bootstrap
# ---------------------------------------------------------------------------

def _build_llm_client():
    """Instantiate LLMClient from environment variables.

    The weekly_agent is a separate deployment from the backend, so we
    re-read settings inline rather than importing from app.core.config
    (which would drag in SQLAlchemy, Alembic, etc.).
    """
    from app.core.config import get_settings
    from app.services.llm_client import get_llm_client

    return get_llm_client(get_settings())


# ---------------------------------------------------------------------------
# Prompt template
# ---------------------------------------------------------------------------

_NUDGE_SYSTEM = (
    "You are a personal finance assistant generating a concise weekly nudge email. "
    "You are given structured numbers — budgets, goals, spending totals. "
    "Do NOT hallucinate figures; only reference the numbers provided. "
    "Respond with a JSON object: {\"narrative\": \"<2-4 sentences>\", \"risk_flags\": [\"<flag>\", ...]}. "
    "risk_flags should be an empty list if nothing is concerning."
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def run_nudge_pipeline() -> None:
    """Top-level orchestrator.  Iterates over eligible users and sends nudges."""
    log.info("nudge_pipeline.start")

    # Stub: replace with real user enumeration from the backend API.
    user_ids: list[str] = await _list_eligible_users()

    llm = _build_llm_client()

    for user_id in user_ids:
        try:
            numbers = await fetch_user_data(user_id)
            nudge = await generate_nudge(numbers, llm)
            await send_nudge_email(user_id, nudge)
            await log_nudge_run(user_id, numbers, nudge)
            log.info("nudge_pipeline.user_done", user_id=user_id)
        except Exception:  # noqa: BLE001
            log.exception("nudge_pipeline.user_error", extra={"user_id": user_id})

    log.info("nudge_pipeline.done", total_users=len(user_ids))


async def fetch_user_data(user_id: str) -> dict[str, Any]:
    """Fetch active budgets + goals, compute BudgetStatus/GoalStatus, return
    a structured numbers payload safe to send to the LLM.

    Stub implementation — returns mock data.  Replace with real backend
    HTTP calls and finance_engine computations.
    """
    # TODO: replace with:
    #   async with httpx.AsyncClient() as client:
    #       budgets_resp = await client.get(f"{BACKEND_URL}/budgets/{user_id}")
    #       goals_resp   = await client.get(f"{BACKEND_URL}/goals/{user_id}")
    #   ... compute BudgetStatus, GoalStatus via finance_engine ...
    return {
        "user_id": user_id,
        "week_ending": datetime.now(tz=timezone.utc).date().isoformat(),
        "total_spend_this_week": 0.0,
        "budget_statuses": [],   # list[{category, budgeted, spent, pct_used}]
        "goal_statuses": [],     # list[{name, target, current, on_track: bool}]
        "nudge_aggressiveness": "normal",
    }


async def generate_nudge(numbers: dict[str, Any], llm: Any) -> dict[str, Any]:
    """Call the LLM with the structured numbers payload.

    Returns {"narrative": str, "risk_flags": list[str]}.
    """
    import json

    from app.services.llm_client import LLMClient

    assert isinstance(llm, LLMClient), "llm must be an LLMClient instance"

    user_message = (
        "Here is the user's weekly financial summary.  "
        "Generate a friendly nudge.\n\n"
        + json.dumps(numbers, indent=2)
    )

    response = await llm.create_message(
        model=os.environ.get("NUDGE_MODEL", "claude-haiku-4-5"),
        max_tokens=512,
        system=_NUDGE_SYSTEM,
        messages=[{"role": "user", "content": user_message}],
        tools=[],
    )

    # Extract text from Anthropic SDK response object or raw dict (Azure path).
    if hasattr(response, "content"):
        raw_text = response.content[0].text
    else:
        raw_text = response["content"][0]["text"]

    try:
        result: dict[str, Any] = json.loads(raw_text)
    except json.JSONDecodeError:
        # If the model didn't return valid JSON, wrap the raw text.
        result = {"narrative": raw_text, "risk_flags": []}

    return result


async def send_nudge_email(user_id: str, nudge: dict[str, Any]) -> None:
    """Send the nudge email via the Resend API.

    Stub implementation.  Replace with:
      - Fetch user email address from backend
      - POST to https://api.resend.com/emails with Resend API key
      - Handle rate limits / bounces

    Environment variables expected (when implemented):
      RESEND_API_KEY  — Resend API key
      NUDGE_FROM_EMAIL — sender address (e.g. nudge@raycash.app)
    """
    # TODO: implement real email dispatch via Resend SDK or httpx.
    log.info(
        "send_nudge_email.stub",
        extra={"user_id": user_id, "narrative_preview": nudge.get("narrative", "")[:80]},
    )


async def log_nudge_run(
    user_id: str,
    numbers: dict[str, Any],
    nudge: dict[str, Any],
) -> None:
    """Persist the nudge run for offline evals.

    Logs: user_id, numbers_snapshot (what the model saw), nudge_text, timestamp.
    Compare nudge predictions against actual month-end outcomes to measure accuracy.

    Stub implementation.  Replace with:
      - POST to backend /internal/nudge-log endpoint, OR
      - Write directly to a DB table / Azure Table Storage / JSONL eval file
    """
    # TODO: implement real persistence.
    log.info(
        "log_nudge_run.stub",
        extra={
            "user_id": user_id,
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "risk_flags": nudge.get("risk_flags", []),
        },
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

async def _list_eligible_users() -> list[str]:
    """Return user IDs where nudge_aggressiveness != 'off'.

    Stub: returns an empty list until the backend endpoint is wired.
    Replace with a GET /internal/nudge-eligible-users call.
    """
    # TODO: async with httpx.AsyncClient() as client:
    #           resp = await client.get(f"{BACKEND_URL}/internal/nudge-eligible-users")
    #           return resp.json()["user_ids"]
    return []
