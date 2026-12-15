"""Anthropic tool-use agent with SSE streaming.

Agent loop:
1. Send the user message + history to Claude with tools attached.
2. Stream the response. Accumulate content blocks as they arrive.
3. If stop_reason is "tool_use": execute tools, append results, loop back to 1.
4. If stop_reason is "end_turn": we're done — text was already streamed live.

SSE event schema (each event is a JSON line: "data: {...}\\n\\n"):
  {"type": "tool_call",  "name": "<tool>"}          tool invoked
  {"type": "text",       "delta": "<token>"}         streamed text
  {"type": "done"}                                   stream complete
  {"type": "error",      "message": "<msg>"}         fatal error
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services import agent_tools
from app.services.llm_client import get_llm_client

log = get_logger(__name__)

MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 1024
MAX_TOOL_TURNS = 6  # guard against runaway loops

TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_transactions",
        "description": (
            "Fetch the user's transactions, optionally filtered by date range, "
            "category, or merchant. Returns individual rows: date, merchant, "
            "amount (negative = spend, positive = income), category, posted status."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "description": "YYYY-MM-DD. Optional."},
                "end_date":   {"type": "string", "description": "YYYY-MM-DD. Optional."},
                "category":   {"type": "string", "description": "Filter by category. Optional."},
                "limit":      {"type": "integer", "description": "Max rows (default 50, max 200)."},
            },
            "required": [],
        },
    },
    {
        "name": "get_spending_by_category",
        "description": (
            "Total spending grouped by category for a date range. "
            "Returns {category: total_spent} sorted by amount, debits only. "
            "Good for 'where is my money going?' questions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "description": "YYYY-MM-DD. Optional."},
                "end_date":   {"type": "string", "description": "YYYY-MM-DD. Optional."},
            },
            "required": [],
        },
    },
    {
        "name": "get_monthly_summary",
        "description": (
            "Rich monthly summary powered by the finance engine — same numbers shown "
            "on the dashboard. Returns total_spend, total_income, net, "
            "transaction_count, vs_prior_month delta/pct, top categories, and per-budget "
            "statuses (limit, spent, pct_used, status). "
            "Good for 'how am I doing this month?' or budget questions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "month": {"type": "string", "description": "YYYY-MM format. Defaults to current month."},
            },
            "required": [],
        },
    },
    {
        "name": "get_goal_statuses",
        "description": (
            "Return computed progress for all active savings goals. "
            "Each goal shows: name, target, saved, remaining, pct, deadline, "
            "weeks_left, required_weekly, on_track. "
            "Good for 'am I on track with my goals?' questions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_recurring_charges",
        "description": (
            "Return proposed recurring/subscription charges detected from transaction history "
            "(Netflix, Spotify, phone bill, etc.). "
            "Each item has merchant, typical_amount, cadence_label, confidence, sample_count. "
            "Good for 'what subscriptions do I have?' questions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]


def _system() -> str:
    today = date.today().isoformat()
    return (
        f"You are raycash, a personal finance assistant. Today is {today}. "
        "You have access to the user's real bank transaction data via the provided tools. "
        "Use tools to look up their data before answering — never guess numbers. "
        "Be specific and quantitative; quote exact dollar amounts from the data. "
        "Keep answers concise (2–4 sentences unless they ask for detail). "
        "If you don't have enough data to answer, say so clearly."
    )


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


async def run_agent_stream(
    session: AsyncSession,
    user_id: UUID,
    message: str,
    history: list[dict[str, str]],
) -> AsyncGenerator[str, None]:
    settings = get_settings()

    # For anthropic provider, ensure the API key is present before proceeding.
    if settings.llm_provider == "anthropic":
        api_key = settings.anthropic_api_key.get_secret_value()
        if not api_key:
            yield _sse({"type": "error", "message": "ANTHROPIC_API_KEY is not set. Add it to apps/api/.env."})
            yield _sse({"type": "done"})
            return

    llm = get_llm_client(settings)
    messages: list[dict[str, Any]] = [*history, {"role": "user", "content": message}]

    try:
        for _turn in range(MAX_TOOL_TURNS + 1):
            accumulated: list[dict[str, Any]] = []
            stop_reason: str | None = None

            async with llm.stream_messages(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=_system(),
                tools=TOOLS,
                messages=messages,
            ) as stream:
                async for event in stream:
                    if event.type == "content_block_start":
                        blk = event.content_block
                        if blk.type == "text":
                            accumulated.append({"type": "text", "text": ""})
                        elif blk.type == "tool_use":
                            accumulated.append({
                                "type": "tool_use",
                                "id": blk.id,
                                "name": blk.name,
                                "_raw": "",
                            })
                            yield _sse({"type": "tool_call", "name": blk.name})

                    elif event.type == "content_block_delta":
                        delta = event.delta
                        if not accumulated:
                            continue
                        if delta.type == "text_delta":
                            accumulated[-1]["text"] = accumulated[-1].get("text", "") + delta.text
                            yield _sse({"type": "text", "delta": delta.text})
                        elif delta.type == "input_json_delta":
                            accumulated[-1]["_raw"] = accumulated[-1].get("_raw", "") + delta.partial_json

                    elif event.type == "message_delta":
                        stop_reason = event.delta.stop_reason

            # Build the clean content list for the API (no internal "_raw" keys)
            content_for_api: list[dict[str, Any]] = []
            for blk in accumulated:
                if blk["type"] == "tool_use":
                    raw = blk.pop("_raw", "{}")
                    blk["input"] = json.loads(raw) if raw else {}
                clean = {k: v for k, v in blk.items() if not k.startswith("_")}
                content_for_api.append(clean)

            if stop_reason == "tool_use":
                tool_results: list[dict[str, Any]] = []
                for blk in content_for_api:
                    if blk["type"] == "tool_use":
                        result = await agent_tools.dispatch(
                            session, user_id, blk["name"], blk["input"]
                        )
                        log.info("agent.tool.done", tool=blk["name"])
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": blk["id"],
                            "content": json.dumps(result),
                        })
                messages.append({"role": "assistant", "content": content_for_api})
                messages.append({"role": "user", "content": tool_results})
            else:
                break

    except Exception as exc:  # noqa: BLE001
        log.error("agent.error", error=str(exc))
        yield _sse({"type": "error", "message": str(exc)})

    yield _sse({"type": "done"})
