"""Transaction endpoints."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.transaction import Transaction

router = APIRouter(prefix="/transactions", tags=["transactions"])


class TransactionOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    item_id: uuid.UUID | None  # null for manually-entered transactions
    plaid_transaction_id: str
    amount: Decimal
    merchant_name: str | None
    category: str | None
    date: str
    posted: bool


class ManualTransactionCreate(BaseModel):
    """Payload for a manually-entered (or planned/future) transaction.

    `amount` is signed: negative = expense, positive = income — matching the
    Plaid convention used throughout the app. `date` is YYYY-MM-DD and may be
    in the future (planned expenses). `posted=False` marks it as not-yet-final.
    """

    amount: Decimal = Field(..., description="Signed: negative = expense, positive = income")
    merchant_name: str | None = Field(None, max_length=255, description="Description / merchant")
    category: str | None = Field(None, max_length=100)
    date: str = Field(..., min_length=10, max_length=10, description="YYYY-MM-DD")
    posted: bool = Field(True, description="False for planned/pending entries")


def _to_out(t: Transaction) -> TransactionOut:
    return TransactionOut(
        id=t.id,
        user_id=t.user_id,
        item_id=t.item_id,
        plaid_transaction_id=t.plaid_transaction_id,
        amount=t.amount,
        merchant_name=t.merchant_name,
        category=t.category,
        date=t.date,
        posted=t.posted,
    )


@router.get("", response_model=list[TransactionOut])
async def list_transactions(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> list[TransactionOut]:
    """List transactions for a user, most recent first."""
    result = await db.execute(
        select(Transaction)
        .where(Transaction.user_id == user_id)
        .order_by(Transaction.date.desc(), Transaction.created_at.desc())
    )
    txns = result.scalars().all()
    return [_to_out(t) for t in txns]


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
async def create_manual_transaction(
    user_id: uuid.UUID,
    payload: ManualTransactionCreate,
    db: AsyncSession = Depends(get_session),
) -> TransactionOut:
    """Create a manually-entered transaction for this user.

    No Plaid Item is involved (item_id stays null); a synthetic
    "manual_<uuid>" id satisfies the unique/idempotency invariant.
    """
    txn = Transaction(
        user_id=user_id,
        item_id=None,
        plaid_transaction_id=f"manual_{uuid.uuid4()}",
        amount=payload.amount,
        merchant_name=payload.merchant_name,
        category=payload.category,
        date=payload.date,
        posted=payload.posted,
    )
    db.add(txn)
    await db.flush()
    return _to_out(txn)


@router.delete("/{transaction_id}", status_code=status.HTTP_200_OK)
async def delete_transaction(
    transaction_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> dict[str, bool]:
    """Delete a transaction. Scoped to user_id — 404 if it isn't theirs.

    Note: deleting a Plaid-synced row only removes the local copy; a future
    sync could re-add it. Manual entries are gone for good.
    """
    result = await db.execute(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == user_id,
        )
    )
    txn = result.scalar_one_or_none()
    if txn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    await db.delete(txn)
    await db.flush()
    return {"ok": True}
