"""Reports and insights endpoints.

ENDPOINT CONTRACT
-----------------
GET  /reports/monthly?period=YYYY-MM   -> MonthlyReportOut     (pure engine, no LLM)
GET  /insights/recurring               -> list[RecurringCandidateOut]
GET  /insights/forecast                -> ForecastOut           (engine + AI narration, Track E)
"""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_session
from app.models.budget import Budget
from app.models.goal import Goal, GoalContribution
from app.models.transaction import Transaction
from app.services import finance_engine
from app.services.llm_client import get_llm_client

router = APIRouter(tags=["reports"])

_FORECAST_MODEL = "claude-haiku-4-5-20251001"  # fast + cheap for narration
_FORECAST_MAX_TOKENS = 600


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class BudgetStatusOut(BaseModel):
    """Inline budget status used within the monthly report."""

    budget_id: uuid.UUID
    category: str
    limit: Decimal
    spent: Decimal
    remaining: Decimal
    pct_used: Decimal
    projected_end_of_period: Decimal
    status: str  # "under" | "warning" | "over"


class TopMoverOut(BaseModel):
    """A category with a large absolute spending delta vs. prior month."""

    category: str
    current: Decimal
    prior: Decimal
    delta: Decimal
    pct: Decimal


class MonthlyReportOut(BaseModel):
    """Full monthly report — completely deterministic, no LLM involved.

    All numbers come from finance_engine.build_monthly_report. The AI
    narration layer may *wrap* this output but never recalculates it.
    """

    period: str = Field(..., description="YYYY-MM")
    totals_by_category: dict[str, Decimal]
    total_spent: Decimal
    vs_prior_month: dict[str, Any]  # {"delta": Decimal, "pct": Decimal}
    budgets: list[BudgetStatusOut]
    top_movers: list[TopMoverOut]


class RecurringCandidateOut(BaseModel):
    """A proposed recurring charge — user must confirm before it's treated as real."""

    merchant: str
    typical_amount: Decimal
    cadence_days: int
    confidence: float
    sample_count: int


class ForecastOut(BaseModel):
    """AI-narrated forecast grounded in engine-computed figures.

    The `numbers` block contains all the deterministic data the model
    received. The `narrative` is the model's explanation. The frontend
    may display them separately so the user can trust the source.
    """

    period: str
    numbers: dict[str, Any]  # engine-computed figures passed to the LLM
    narrative: str            # AI-generated explanation (student-framed)
    risk_flags: list[str]     # short bullet warnings the model flagged


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/reports/monthly", response_model=MonthlyReportOut)
async def monthly_report(
    user_id: uuid.UUID,
    period: str | None = None,
    db: AsyncSession = Depends(get_session),
) -> MonthlyReportOut:
    """Return the monthly report for this user.

    `period` is YYYY-MM. Defaults to the current calendar month.
    Pure computation from the finance engine — no LLM call.
    """
    today = date.today()

    # Default period to current YYYY-MM
    if period is None:
        period = today.strftime("%Y-%m")

    # Query ALL transactions for user (engine needs both current + prior month for deltas)
    txn_result = await db.execute(
        select(Transaction).where(Transaction.user_id == user_id)
    )
    transactions = txn_result.scalars().all()

    # Query all active budgets
    budget_result = await db.execute(
        select(Budget).where(Budget.user_id == user_id, Budget.active == True)  # noqa: E712
    )
    budgets = budget_result.scalars().all()

    # For historical periods use the last day of that period as reference so
    # compute_budget_status sees the correct period boundaries (not today's month).
    import calendar as _cal
    ref_year, ref_month = int(period[:4]), int(period[5:7])
    last_day_of_period = _cal.monthrange(ref_year, ref_month)[1]
    ref_date = date(ref_year, ref_month, last_day_of_period) if period != today.strftime("%Y-%m") else today

    try:
        report = finance_engine.build_monthly_report(transactions, budgets, ref_date, period)

        # Convert BudgetStatus dataclasses -> BudgetStatusOut Pydantic models
        budgets_out = [
            BudgetStatusOut(
                budget_id=bs.budget_id,
                category=bs.category,
                limit=bs.limit,
                spent=bs.spent,
                remaining=bs.remaining,
                pct_used=bs.pct_used,
                projected_end_of_period=bs.projected_end_of_period,
                status=bs.status,
            )
            for bs in report.budgets
        ]

        # Convert top_movers dicts -> TopMoverOut Pydantic models
        movers_out = [
            TopMoverOut(
                category=m["category"],
                current=m.get("current", Decimal("0")),
                prior=m.get("prior", Decimal("0")),
                delta=m["delta"],
                pct=m["pct"],
            )
            for m in report.top_movers
        ]

        return MonthlyReportOut(
            period=report.period,
            totals_by_category=report.totals_by_category,
            total_spent=report.total_spent,
            vs_prior_month=report.vs_prior_month,
            budgets=budgets_out,
            top_movers=movers_out,
        )
    except NotImplementedError:
        # Track A hasn't landed yet — return safe empty report
        return MonthlyReportOut(
            period=period,
            totals_by_category={},
            total_spent=Decimal("0"),
            vs_prior_month={"delta": Decimal("0"), "pct": Decimal("0")},
            budgets=[],
            top_movers=[],
        )


@router.get("/insights/recurring", response_model=list[RecurringCandidateOut])
async def recurring_insights(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> list[RecurringCandidateOut]:
    """Propose recurring/subscription charges detected from transaction history.

    Uses finance_engine.detect_recurring — purely algorithmic, no LLM.
    The user confirms/labels/ignores each candidate in the UI.
    """
    txn_result = await db.execute(
        select(Transaction).where(Transaction.user_id == user_id)
    )
    transactions = txn_result.scalars().all()

    try:
        candidates = finance_engine.detect_recurring(transactions)
        return [
            RecurringCandidateOut(
                merchant=c.merchant,
                typical_amount=c.typical_amount,
                cadence_days=c.cadence_days,
                confidence=c.confidence,
                sample_count=c.sample_count,
            )
            for c in candidates
        ]
    except NotImplementedError:
        # Track A hasn't landed yet — return empty list
        return []


@router.get("/insights/forecast", response_model=ForecastOut)
async def forecast(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> ForecastOut:
    """Return an AI-narrated financial forecast grounded in engine output.

    Pipeline:
    1. Fetch transactions (last 60 days), active budgets, and active goals.
    2. Compute BudgetStatus + GoalStatus + MonthlyReport via finance_engine.
    3. Pass the computed numbers (never raw transactions) to Claude.
    4. Model returns a student-framed narrative + risk_flags in JSON.
    5. Return both numbers and narrative so the UI can show the source.

    The model never calculates — it only interprets pre-computed figures.
    """
    settings = get_settings()
    # Verify at least one LLM provider is configured
    has_anthropic = bool(settings.anthropic_api_key.get_secret_value())
    has_azure = bool(settings.azure_foundry_api_key.get_secret_value())
    if not has_anthropic and not has_azure:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No LLM provider configured. Set ANTHROPIC_API_KEY or AZURE_FOUNDRY_API_KEY.",
        )

    today = date.today()
    cutoff = (today - timedelta(days=62)).isoformat()  # 2 months for delta

    # --- Fetch ---
    txn_result = await db.execute(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.date >= cutoff,
        )
    )
    transactions = txn_result.scalars().all()

    budget_result = await db.execute(
        select(Budget).where(Budget.user_id == user_id, Budget.active == True)  # noqa: E712
    )
    budgets = budget_result.scalars().all()

    goal_result = await db.execute(
        select(Goal).where(Goal.user_id == user_id, Goal.status == "active")
    )
    goals = goal_result.scalars().all()

    # --- Compute via engine ---
    report = finance_engine.build_monthly_report(transactions, budgets, today)

    goal_statuses = []
    for goal in goals:
        contrib_result = await db.execute(
            select(GoalContribution).where(GoalContribution.goal_id == goal.id)
        )
        contributions = contrib_result.scalars().all()
        goal_statuses.append(
            finance_engine.compute_goal_status(goal, contributions, today)
        )

    # --- Build the numbers dict (what the model will receive) ---
    numbers: dict[str, Any] = {
        "period": report.period,
        "total_spent": float(report.total_spent),
        "vs_prior_month": {
            "delta": float(report.vs_prior_month["delta"]),
            "pct": float(report.vs_prior_month["pct"]),
        },
        "top_categories": {
            k: float(v)
            for k, v in sorted(report.totals_by_category.items(), key=lambda x: x[1], reverse=True)[:6]
        },
        "budgets": [
            {
                "category": bs.category,
                "limit": float(bs.limit),
                "spent": float(bs.spent),
                "pct_used": float(bs.pct_used),
                "projected_end_of_period": float(bs.projected_end_of_period),
                "status": bs.status,
            }
            for bs in report.budgets
        ],
        "goals": [
            {
                "name": gs.name,
                "target": float(gs.target),
                "saved": float(gs.saved),
                "pct": float(gs.pct),
                "on_track": gs.on_track,
                "weeks_left": gs.weeks_left,
                "required_weekly": float(gs.required_weekly) if gs.required_weekly else None,
            }
            for gs in goal_statuses
        ],
    }

    # --- Ask the LLM to narrate (model never calculates — only interprets) ---
    system_prompt = (
        "You are a personal finance assistant for a college student. "
        "You have received pre-computed financial figures from a deterministic engine. "
        "Your job is to write a concise, honest, student-friendly interpretation. "
        "Rules: (1) Do NOT recalculate or change any numbers — use only what is given. "
        "(2) Be direct and specific. (3) Use casual but professional tone. "
        "(4) Respond ONLY with valid JSON containing exactly two keys: "
        '"narrative" (2-3 sentences) and '
        '"risk_flags" (array of short warning strings, empty array if none).'
    )
    user_prompt = (
        f"Here are the pre-computed figures for the user's finances:\n"
        f"{json.dumps(numbers, indent=2)}\n\n"
        "Write the forecast JSON now."
    )

    llm = get_llm_client(settings)
    response = await llm.create_message(
        model=_FORECAST_MODEL,
        max_tokens=_FORECAST_MAX_TOKENS,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
        tools=[],
    )

    # Extract text from response (works for both Anthropic SDK objects and dicts)
    raw_text = ""
    if hasattr(response, "content"):
        for block in response.content:
            if hasattr(block, "text"):
                raw_text += block.text
    elif isinstance(response, dict):
        for block in response.get("content", []):
            if block.get("type") == "text":
                raw_text += block.get("text", "")

    # Parse the model's JSON response (with graceful fallback)
    narrative = raw_text.strip()
    risk_flags: list[str] = []
    try:
        # Strip markdown code fences if the model added them
        cleaned = raw_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(cleaned)
        narrative = parsed.get("narrative", raw_text)
        risk_flags = parsed.get("risk_flags", [])
    except (json.JSONDecodeError, AttributeError):
        pass  # narrative already set to raw_text above

    return ForecastOut(
        period=report.period,
        numbers=numbers,
        narrative=narrative,
        risk_flags=risk_flags,
    )
