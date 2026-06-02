"""Agent tool implementations.

Each function is a direct DB query that the agent can call. They are
intentionally simple — no business logic, just data retrieval. The agent
decides which tools to call and how to interpret the results.

All functions are async and scoped to a single user_id so they can never
read another user's data regardless of what the agent requests.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transaction import Transaction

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
    """Return total spending per category (debits only), sorted by amount."""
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
    """Return total spend, income, and net for a calendar month (YYYY-MM)."""
    from datetime import date as _date

    if not month:
        month = _date.today().strftime("%Y-%m")

    year, m = int(month[:4]), int(month[5:])
    next_year, next_m = (year + 1, 1) if m == 12 else (year, m + 1)
    start = f"{month}-01"
    end = f"{next_year}-{next_m:02d}-01"

    query = select(Transaction).where(
        Transaction.user_id == user_id,
        Transaction.date >= start,
        Transaction.date < end,
    )
    rows = (await session.execute(query)).scalars().all()

    spend = sum(abs(float(t.amount)) for t in rows if float(t.amount) < 0)
    income = sum(float(t.amount) for t in rows if float(t.amount) > 0)

    return {
        "month": month,
        "total_spend": round(spend, 2),
        "total_income": round(income, 2),
        "net": round(income - spend, 2),
        "transaction_count": len(rows),
    }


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
    return {"error": f"Unknown tool: {name}"}
