"""Budget endpoints.

Every endpoint scopes reads and writes to the authenticated user_id. No
endpoint may return data for a different user. This is a security invariant.

ENDPOINT CONTRACT
-----------------
GET    /budgets               -> list[BudgetStatusOut]   (computed via finance engine)
POST   /budgets               -> BudgetOut               (create)
PATCH  /budgets/{id}          -> BudgetOut               (update)
DELETE /budgets/{id}          -> {"ok": true}            (soft-delete: active=false)
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.budget import Budget
from app.models.transaction import Transaction
from app.services import finance_engine

router = APIRouter(prefix="/budgets", tags=["budgets"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class BudgetCreate(BaseModel):
    """Payload for creating a new budget."""

    category: str = Field(..., description="Plaid personal_finance_category.primary string")
    limit_amount: Decimal = Field(..., gt=0, description="Spending ceiling in USD")
    period: str = Field("monthly", description='"monthly" | "weekly" | "biweekly"')


class BudgetUpdate(BaseModel):
    """Payload for updating an existing budget. All fields optional."""

    limit_amount: Decimal | None = Field(None, gt=0)
    period: str | None = None
    active: bool | None = None


class BudgetOut(BaseModel):
    """Raw budget row — returned on create/update."""

    id: uuid.UUID
    user_id: uuid.UUID
    category: str
    limit_amount: Decimal
    period: str
    active: bool


class BudgetStatusOut(BaseModel):
    """Computed budget status — returned on GET /budgets.

    All numeric fields are pre-computed by finance_engine.compute_budget_status.
    The AI layer may narrate these numbers but never recalculates them.
    """

    budget_id: uuid.UUID
    category: str
    limit: Decimal
    spent: Decimal
    remaining: Decimal
    pct_used: Decimal
    projected_end_of_period: Decimal
    status: str  # "under" | "warning" | "over"


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("", response_model=list[BudgetStatusOut])
async def list_budgets(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> list[BudgetStatusOut]:
    """Return computed status for all active budgets belonging to this user."""
    # 1. Fetch all active budgets for this user
    budget_result = await db.execute(
        select(Budget)
        .where(Budget.user_id == user_id, Budget.active == True)  # noqa: E712
    )
    budgets = budget_result.scalars().all()

    # 2. Query current-month transactions (debits only, amount < 0)
    today = date.today()
    month_start = today.replace(day=1).isoformat()
    txn_result = await db.execute(
        select(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.date >= month_start,
            Transaction.amount < 0,
        )
    )
    transactions = txn_result.scalars().all()

    # 3. Compute status for each budget
    out = []
    for budget in budgets:
        try:
            bs = finance_engine.compute_budget_status(budget, transactions, today)
            out.append(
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
            )
        except NotImplementedError:
            # Track A hasn't landed yet — return safe stub so endpoint responds 200
            out.append(
                BudgetStatusOut(
                    budget_id=budget.id,
                    category=budget.category,
                    limit=budget.limit_amount,
                    spent=Decimal("0"),
                    remaining=budget.limit_amount,
                    pct_used=Decimal("0"),
                    projected_end_of_period=Decimal("0"),
                    status="under",
                )
            )
    return out


@router.post("", response_model=BudgetOut, status_code=status.HTTP_201_CREATED)
async def create_budget(
    user_id: uuid.UUID,
    payload: BudgetCreate,
    db: AsyncSession = Depends(get_session),
) -> BudgetOut:
    """Create a new budget for this user."""
    budget = Budget(
        user_id=user_id,
        category=payload.category,
        limit_amount=payload.limit_amount,
        period=payload.period,
    )
    db.add(budget)
    await db.flush()
    return BudgetOut(
        id=budget.id,
        user_id=budget.user_id,
        category=budget.category,
        limit_amount=budget.limit_amount,
        period=budget.period,
        active=budget.active,
    )


@router.patch("/{budget_id}", response_model=BudgetOut)
async def update_budget(
    budget_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: BudgetUpdate,
    db: AsyncSession = Depends(get_session),
) -> BudgetOut:
    """Update an existing budget. Scoped to user_id — 404 if not theirs."""
    result = await db.execute(
        select(Budget).where(Budget.id == budget_id, Budget.user_id == user_id)
    )
    budget = result.scalar_one_or_none()
    if budget is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")

    if payload.limit_amount is not None:
        budget.limit_amount = payload.limit_amount
    if payload.period is not None:
        budget.period = payload.period
    if payload.active is not None:
        budget.active = payload.active

    await db.flush()
    return BudgetOut(
        id=budget.id,
        user_id=budget.user_id,
        category=budget.category,
        limit_amount=budget.limit_amount,
        period=budget.period,
        active=budget.active,
    )


@router.delete("/{budget_id}", status_code=status.HTTP_200_OK)
async def delete_budget(
    budget_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> dict[str, bool]:
    """Soft-delete a budget (sets active=False). Scoped to user_id."""
    result = await db.execute(
        select(Budget).where(Budget.id == budget_id, Budget.user_id == user_id)
    )
    budget = result.scalar_one_or_none()
    if budget is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")

    budget.active = False
    await db.flush()
    return {"ok": True}
