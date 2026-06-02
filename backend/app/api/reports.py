"""Reports and insights endpoints.

ENDPOINT CONTRACT
-----------------
GET  /reports/monthly?period=YYYY-MM   -> MonthlyReportOut     (pure engine, no LLM)
GET  /insights/recurring               -> list[RecurringCandidateOut]
GET  /insights/forecast                -> ForecastOut           (engine + AI narration, Track E)
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.budget import Budget
from app.models.transaction import Transaction
from app.services import finance_engine

router = APIRouter(tags=["reports"])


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

    try:
        report = finance_engine.build_monthly_report(transactions, budgets, today, period)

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

    Pipeline (Track E implements):
    1. Compute BudgetStatus + GoalStatus for the user via finance_engine.
    2. Pass the computed numbers to Claude (not the raw transactions).
    3. Model returns a short, student-framed explanation + risk flags.
    4. Return both the raw numbers and the narrative so the UI can show
       the source of truth alongside the explanation.
    """
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Track E: implement forecast narration")
