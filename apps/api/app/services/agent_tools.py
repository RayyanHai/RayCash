"""Agent tool implementations.

Each function is a direct DB query that the agent can call. They are
intentionally simple — fetch data, run it through the finance engine,
return the result. The agent decides which tools to call and how to
interpret the results; the engine decides what the numbers are.

ONE SOURCE OF TRUTH rule (Phase 4):
All tools that return aggregate financial figures now run those figures
through `finance_engine` — the same functions the dashboard uses. This
means chat answers and dashboard numbers will always agree.

All functions are async and scoped to a single user_id so they can never
read another user's data regardless of what the agent requests.
"""

from __future__ import annotations

from datetime import date as _date
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.budget import Budget
from app.models.goal import Goal, GoalContribution
from app.models.transaction import Transaction
from app.services.finance_engine import (
    build_monthly_report,
    compute_goal_status,
    detect_recurring,
)

_LIMIT_CAP = 200  # hard cap — the agent can't pull unbounded data in one call


async def get_transactions(
    session: AsyncSession,
    user_id: UUID,
    start_date: str | None = None,
    end_date: str | None = None,
    category: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Return individual transactions for the user."""
    query = (
        select(Transaction)
        .where(Transaction.user_id == user_id)
        .order_by(Transaction.date.desc())
        .limit(max(1, min(limit, _LIMIT_CAP)))
    )
    if start_date:
        query = query.where(Transaction.date >= start_date)
    if end_date:
        query = query.where(Transaction.date <= end_date)
    if category:
        query = query.where(Transaction.category == category)

    rows = (await session.execute(query)).scalars().all()
    return [
        {
            "date": t.date,
            "merchant": t.merchant_name or "Unknown",
            "amount": float(t.amount),
            "category": t.category or "Uncategorized",
            "posted": t.posted,
        }
        for t in rows
    ]


async def get_spending_by_category(
    session: AsyncSession,
    user_id: UUID,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, float]:
    """Return total spending per category (debits only), sorted by amount.

    For arbitrary date ranges (not aligned to a calendar month) we query
    directly — the engine's compute functions are period-based. For
    month-aligned queries, prefer get_monthly_summary which uses the engine.
    """
    query = select(Transaction).where(
        Transaction.user_id == user_id,
        Transaction.amount < 0,
    )
    if start_date:
        query = query.where(Transaction.date >= start_date)
    if end_date:
        query = query.where(Transaction.date <= end_date)

    rows = (await session.execute(query)).scalars().all()
    totals: dict[str, float] = {}
    for t in rows:
        cat = t.category or "Uncategorized"
        totals[cat] = totals.get(cat, 0.0) + abs(float(t.amount))

    return {k: round(v, 2) for k, v in sorted(totals.items(), key=lambda x: -x[1])}


async def get_monthly_summary(
    session: AsyncSession,
    user_id: UUID,
    month: str | None = None,
) -> dict[str, Any]:
    """Return a rich monthly summary using the finance engine.

    Now powered by `build_monthly_report` so the numbers this tool returns
    exactly match what the dashboard shows — one source of truth.

    Returns month, total_spend, total_income, net, transaction_count,
    vs_prior_month delta/pct, top spending categories, and budget statuses.
    """
    today = _date.today()
    if not month:
        month = today.strftime("%Y-%m")

    # Fetch all transactions (engine needs current + prior month for delta)
    txn_result = await session.execute(
        select(Transaction).where(Transaction.user_id == user_id)
    )
    transactions = txn_result.scalars().all()

    # Fetch active budgets
    budget_result = await session.execute(
        select(Budget).where(Budget.user_id == user_id, Budget.active == True)  # noqa: E712
    )
    budgets = budget_result.scalars().all()

    # Use today's date as the reference for period boundary calcs.
    # For a past period the projection fields will be based on a full month.
    ref_date = today
    if month != today.strftime("%Y-%m"):
        # For historical periods use the last day of that period as reference
        # so projected_end_of_period == spent (past month is fully elapsed).
        year, m = int(month[:4]), int(month[5:])
        import calendar as _cal
        last_day = _cal.monthrange(year, m)[1]
        ref_date = _date(year, m, last_day)

    report = build_monthly_report(transactions, budgets, ref_date, period=month)

    # Derive income for the period directly (engine tracks debits only)
    income = sum(
        float(t.amount)
        for t in transactions
        if float(t.amount) > 0 and t.date.startswith(month)
    )
    total_spend = float(report.total_spent)
    net = round(income - total_spend, 2)
    txn_count = sum(1 for t in transactions if t.date.startswith(month))

    return {
        "month": report.period,
        "total_spend": round(total_spend, 2),
        "total_income": round(income, 2),
        "net": net,
        "transaction_count": txn_count,
        "vs_prior_month": {
            "delta": float(report.vs_prior_month["delta"]),
            "pct": float(report.vs_prior_month["pct"]),
        },
        "top_categories": {
            k: round(float(v), 2)
            for k, v in sorted(report.totals_by_category.items(), key=lambda x: x[1], reverse=True)[:8]
        },
        "budgets": [
            {
                "category": bs.category,
                "limit": float(bs.limit),
                "spent": float(bs.spent),
                "remaining": float(bs.remaining),
                "pct_used": float(bs.pct_used),
                "status": bs.status,
            }
            for bs in report.budgets
        ],
    }


async def get_goal_statuses(
    session: AsyncSession,
    user_id: UUID,
) -> list[dict[str, Any]]:
    """Return computed status for all non-archived goals (active + achieved).

    Powered by finance_engine.compute_goal_status — same numbers as the
    Goals tab in the dashboard.
    """
    today = _date.today()
    goal_result = await session.execute(
        select(Goal).where(Goal.user_id == user_id, Goal.status != "archived")
    )
    goals = goal_result.scalars().all()

    out = []
    for goal in goals:
        contrib_result = await session.execute(
            select(GoalContribution).where(GoalContribution.goal_id == goal.id)
        )
        contributions = contrib_result.scalars().all()
        gs = compute_goal_status(goal, contributions, today)
        out.append(
            {
                "name": gs.name,
                "target": float(gs.target),
                "saved": float(gs.saved),
                "remaining": float(gs.remaining),
                "pct": float(gs.pct),
                "deadline": gs.deadline.isoformat() if gs.deadline else None,
                "weeks_left": gs.weeks_left,
                "required_weekly": float(gs.required_weekly) if gs.required_weekly else None,
                "on_track": gs.on_track,
            }
        )
    return out


async def get_recurring_charges(
    session: AsyncSession,
    user_id: UUID,
) -> list[dict[str, Any]]:
    """Return proposed recurring/subscription charges detected from history.

    Powered by finance_engine.detect_recurring. Returns only high-confidence
    candidates (>= 0.6) to keep the agent output focused.
    """
    txn_result = await session.execute(
        select(Transaction).where(Transaction.user_id == user_id)
    )
    transactions = txn_result.scalars().all()

    candidates = detect_recurring(transactions)
    return [
        {
            "merchant": c.merchant,
            "typical_amount": float(c.typical_amount),
            "cadence_days": c.cadence_days,
            "cadence_label": (
                "Weekly" if c.cadence_days <= 10
                else "Bi-weekly" if c.cadence_days <= 18
                else "Monthly" if c.cadence_days <= 35
                else "Quarterly"
            ),
            "confidence": round(c.confidence, 2),
            "sample_count": c.sample_count,
        }
        for c in candidates
        if c.confidence >= 0.6
    ]


async def dispatch(
    session: AsyncSession,
    user_id: UUID,
    name: str,
    inputs: dict[str, Any],
) -> Any:
    """Route a named tool call to the right function."""
    if name == "get_transactions":
        return await get_transactions(session, user_id, **inputs)
    if name == "get_spending_by_category":
        return await get_spending_by_category(session, user_id, **inputs)
    if name == "get_monthly_summary":
        return await get_monthly_summary(session, user_id, **inputs)
    if name == "get_goal_statuses":
        return await get_goal_statuses(session, user_id)
    if name == "get_recurring_charges":
        return await get_recurring_charges(session, user_id)
    return {"error": f"Unknown tool: {name}"}
