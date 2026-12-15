"""
Weekly proactive nudge agent — fully wired implementation.

Pipeline (per eligible user):
1. GET /internal/nudge-eligible-users  → build work list
2. GET /budgets?user_id=...            → BudgetStatus list (computed)
3. GET /goals?user_id=...              → GoalStatus list (computed)
4. GET /reports/monthly?user_id=...    → MonthlyReport (computed)
5. Build `numbers` payload (no raw transactions sent to LLM)
6. Call Claude via LLMClient.create_message
7. Send nudge email via Resend
8. POST /internal/nudge-log            → persist for evals

Running locally:
    cd backend
    uv run python ../weekly_agent/nudge_agent.py --user-id <uuid>
    uv run python ../weekly_agent/nudge_agent.py --all           # all eligible users
    uv run python ../weekly_agent/nudge_agent.py --all --dry-run  # skip email + log

Azure Functions timer trigger: nudge_agent_func.py calls run_nudge_pipeline().
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from anthropic import NOT_GIVEN

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config (read from environment — same .env used by the backend)
# ---------------------------------------------------------------------------

BACKEND_URL = os.environ.get("RAYCASH_BACKEND_URL", "http://localhost:8000")
NUDGE_MODEL  = os.environ.get("NUDGE_MODEL", "claude-haiku-4-5-20251001")

_NUDGE_SYSTEM = (
    "You are a personal finance assistant generating a concise weekly nudge email "
    "for a college student. You are given structured financial numbers — budgets, "
    "goals, monthly spend. Do NOT hallucinate figures; only reference what is given. "
    "Be encouraging but honest. Use casual, direct language. "
    "Respond ONLY with valid JSON containing exactly two keys: "
    '"narrative" (2-4 plain-text sentences — no markdown) and '
    '"risk_flags" (array of short warning strings, empty array if everything looks fine).'
)


# ---------------------------------------------------------------------------
# LLM client bootstrap (imports from the backend's app package)
# ---------------------------------------------------------------------------

def _build_llm_client() -> Any:
    """Instantiate LLMClient from backend settings."""
    from app.core.config import get_settings
    from app.services.llm_client import get_llm_client
    return get_llm_client(get_settings())


# ---------------------------------------------------------------------------
# 1. List eligible users
# ---------------------------------------------------------------------------

async def _list_eligible_users(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    """GET /internal/nudge-eligible-users → [{user_id, email, nudge_aggressiveness}]"""
    resp = await client.get(f"{BACKEND_URL}/internal/nudge-eligible-users")
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# 2-4. Fetch user data and build the numbers payload
# ---------------------------------------------------------------------------

async def fetch_user_data(
    user_id: str, client: httpx.AsyncClient
) -> dict[str, Any]:
    """Fetch budget statuses, goal statuses, and monthly report from the backend.

    All numbers are pre-computed by the finance engine — we never send raw
    transactions to the LLM.
    """
    budgets_resp, goals_resp, report_resp = await asyncio.gather(
        client.get(f"{BACKEND_URL}/budgets", params={"user_id": user_id}),
        client.get(f"{BACKEND_URL}/goals",   params={"user_id": user_id}),
        client.get(f"{BACKEND_URL}/reports/monthly", params={"user_id": user_id}),
    )
    budgets_resp.raise_for_status()
    goals_resp.raise_for_status()
    report_resp.raise_for_status()

    budgets: list[dict] = budgets_resp.json()
    goals:   list[dict] = goals_resp.json()
    report:  dict       = report_resp.json()

    today = datetime.now(tz=timezone.utc).date()
    # Compute the coming Sunday (days_until_sunday=0 when today is already Sunday)
    days_until_sunday = (6 - today.weekday()) % 7
    week_ending = (today + timedelta(days=days_until_sunday)).isoformat()

    return {
        "user_id": user_id,
        "week_ending": week_ending,
        "period": report.get("period"),
        "total_spent_this_period": report.get("total_spent", 0),
        "vs_prior_month": report.get("vs_prior_month", {}),
        "budgets": [
            {
                "category": b["category"],
                "limit": b["limit"],
                "spent": b["spent"],
                "pct_used": b["pct_used"],
                "projected_end_of_period": b["projected_end_of_period"],
                "status": b["status"],
            }
            for b in budgets
        ],
        "goals": [
            {
                "name": g["name"],
                "target": g["target"],
                "saved": g["saved"],
                "pct": g["pct"],
                "on_track": g["on_track"],
                "weeks_left": g.get("weeks_left"),
                "required_weekly": g.get("required_weekly"),
            }
            for g in goals
        ],
        "top_categories": report.get("totals_by_category", {}),
    }


# ---------------------------------------------------------------------------
# 5-6. Generate nudge via LLM
# ---------------------------------------------------------------------------

async def generate_nudge(
    numbers: dict[str, Any], llm: Any
) -> dict[str, Any]:
    """Call Claude with the structured numbers. Returns {narrative, risk_flags}."""
    user_message = (
        "Here is the user's current financial snapshot. "
        "Write a concise weekly nudge.\n\n"
        + json.dumps(numbers, indent=2)
    )

    response = await llm.create_message(
        model=NUDGE_MODEL,
        max_tokens=512,
        system=_NUDGE_SYSTEM,
        messages=[{"role": "user", "content": user_message}],
        tools=NOT_GIVEN,
    )

    # Extract text — works for both Anthropic SDK objects and raw dicts (Azure path).
    raw_text = ""
    if hasattr(response, "content"):
        for block in response.content:
            if hasattr(block, "text"):
                raw_text += block.text
    elif isinstance(response, dict):
        for block in response.get("content", []):
            if block.get("type") == "text":
                raw_text += block.get("text", "")

    try:
        cleaned = raw_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        result: dict[str, Any] = json.loads(cleaned)
    except (json.JSONDecodeError, AttributeError):
        result = {"narrative": raw_text.strip(), "risk_flags": []}

    return result


# ---------------------------------------------------------------------------
# 7. Send email via Resend
# ---------------------------------------------------------------------------

def _build_email_html(nudge: dict[str, Any], numbers: dict[str, Any]) -> str:
    """Build a simple HTML email body."""
    narrative = nudge.get("narrative", "")
    risk_flags: list[str] = nudge.get("risk_flags", [])
    period = numbers.get("period", "this month")
    total = numbers.get("total_spent_this_period", 0)

    flags_html = ""
    if risk_flags:
        items = "".join(f"<li style='margin-bottom:6px'>{f}</li>" for f in risk_flags)
        flags_html = f"""
        <div style='background:#fff3cd;border-radius:6px;padding:12px 16px;margin-top:16px'>
          <strong style='color:#856404'>⚠️ Watch out</strong>
          <ul style='margin:8px 0 0;padding-left:20px;color:#533f03'>{items}</ul>
        </div>"""

    return f"""
    <div style='font-family:sans-serif;max-width:520px;margin:0 auto;color:#1a1a1a'>
      <div style='background:#6366f1;padding:20px 24px;border-radius:8px 8px 0 0'>
        <h1 style='color:#fff;margin:0;font-size:20px'>💰 Your RayCash Weekly Nudge</h1>
        <p style='color:#e0e7ff;margin:4px 0 0;font-size:13px'>{period}</p>
      </div>
      <div style='background:#fff;padding:24px;border:1px solid #e5e7eb;border-top:none;border-radius:0 0 8px 8px'>
        <p style='font-size:15px;line-height:1.6;margin:0 0 12px'>{narrative}</p>
        <p style='font-size:13px;color:#6b7280;margin:0'>
          Total spent so far: <strong style='color:#1a1a1a'>${float(total):.2f}</strong>
        </p>
        {flags_html}
        <hr style='border:none;border-top:1px solid #e5e7eb;margin:20px 0'>
        <p style='font-size:11px;color:#9ca3af;margin:0'>
          You're receiving this because you have weekly nudges enabled in RayCash.
          Turn them off in Settings → Profile.
        </p>
      </div>
    </div>
    """


async def send_nudge_email(
    email: str,
    nudge: dict[str, Any],
    numbers: dict[str, Any],
    dry_run: bool = False,
) -> bool:
    """Send the nudge email via the Resend API. Returns True if sent."""
    from app.core.config import get_settings
    settings = get_settings()
    api_key = settings.resend_api_key.get_secret_value()

    if not api_key:
        log.warning("send_nudge_email.skipped — RESEND_API_KEY not set")
        return False

    if dry_run:
        log.info("send_nudge_email.dry_run", extra={"to": email})
        return False

    period = numbers.get("period", "this period")
    html_body = _build_email_html(nudge, numbers)

    payload = {
        "from": settings.nudge_from_email,
        "to": [email],
        "subject": f"💰 Your RayCash weekly nudge — {period}",
        "html": html_body,
    }

    async with httpx.AsyncClient(timeout=15) as http:
        resp = await http.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )

    if resp.status_code in (200, 201):
        log.info("send_nudge_email.sent", extra={"to": email, "status": resp.status_code})
        return True
    else:
        log.error(
            "send_nudge_email.failed",
            extra={"to": email, "status": resp.status_code, "body": resp.text[:200]},
        )
        return False


# ---------------------------------------------------------------------------
# 8. Log to backend for evals
# ---------------------------------------------------------------------------

async def log_nudge_run(
    user_id: str,
    email_sent_to: str | None,
    numbers: dict[str, Any],
    nudge: dict[str, Any],
    client: httpx.AsyncClient,
) -> None:
    """POST /internal/nudge-log — persist run for offline eval comparison."""
    payload = {
        "user_id": user_id,
        "period": numbers.get("period", datetime.now(tz=timezone.utc).strftime("%Y-%m")),
        "numbers_snapshot": numbers,
        "narrative": nudge.get("narrative", ""),
        "risk_flags": nudge.get("risk_flags", []),
        "email_sent_to": email_sent_to,
    }
    try:
        resp = await client.post(f"{BACKEND_URL}/internal/nudge-log", json=payload)
        resp.raise_for_status()
        log.info("log_nudge_run.ok", extra={"user_id": user_id})
    except Exception as exc:  # noqa: BLE001
        # Logging failure must never crash the pipeline.
        log.warning("log_nudge_run.failed", extra={"user_id": user_id, "error": str(exc)})


# ---------------------------------------------------------------------------
# Top-level orchestrator
# ---------------------------------------------------------------------------

async def run_nudge_pipeline(dry_run: bool = False) -> None:
    """Iterate over eligible users and send nudges."""
    log.info("nudge_pipeline.start", extra={"dry_run": dry_run})
    llm = _build_llm_client()

    async with httpx.AsyncClient(timeout=30) as client:
        users = await _list_eligible_users(client)
        log.info("nudge_pipeline.users_found", extra={"count": len(users)})

        for user in users:
            user_id: str = str(user["user_id"])
            email: str = user["email"]
            try:
                numbers = await fetch_user_data(user_id, client)
                nudge   = await generate_nudge(numbers, llm)
                sent    = await send_nudge_email(email, nudge, numbers, dry_run=dry_run)
                email_sent_to = email if sent else None
                if not dry_run:
                    await log_nudge_run(user_id, email_sent_to, numbers, nudge, client)
                log.info("nudge_pipeline.user_done", extra={"user_id": user_id, "sent": sent})
            except Exception:  # noqa: BLE001
                log.exception("nudge_pipeline.user_error", extra={"user_id": user_id})

    log.info("nudge_pipeline.done", extra={"total_users": len(users)})


async def run_single_user(user_id: str, email: str, dry_run: bool = False) -> None:
    """Run the nudge pipeline for exactly one user — used for local testing."""
    log.info("nudge_single.start", extra={"user_id": user_id, "dry_run": dry_run})
    llm = _build_llm_client()

    async with httpx.AsyncClient(timeout=30) as client:
        numbers = await fetch_user_data(user_id, client)
        print("\n── numbers payload ──────────────────────────────")
        print(json.dumps(numbers, indent=2, default=str))

        nudge = await generate_nudge(numbers, llm)
        print("\n── nudge output ─────────────────────────────────")
        print(json.dumps(nudge, indent=2))

        sent = await send_nudge_email(email, nudge, numbers, dry_run=dry_run)
        email_sent_to = email if sent else None

        if not dry_run:
            await log_nudge_run(user_id, email_sent_to, numbers, nudge, client)

        print(f"\n✓ Done  (email_sent={sent}  dry_run={dry_run})")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-7s  %(message)s",
    )

    parser = argparse.ArgumentParser(description="RayCash weekly nudge agent")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--user-id", help="Run for a single user UUID")
    group.add_argument("--all", action="store_true", help="Run for all eligible users")
    parser.add_argument("--email", help="Email address (required with --user-id)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate nudge but skip email send and DB log",
    )
    args = parser.parse_args()

    # Ensure the backend package is importable when running from the repo root.
    backend_path = os.path.join(os.path.dirname(__file__), "..", "backend")
    if backend_path not in sys.path:
        sys.path.insert(0, os.path.abspath(backend_path))

    if args.user_id:
        if not args.email:
            parser.error("--email is required when using --user-id")
        asyncio.run(run_single_user(args.user_id, args.email, dry_run=args.dry_run))
    else:
        asyncio.run(run_nudge_pipeline(dry_run=args.dry_run))
