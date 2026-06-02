"""Transaction endpoints."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.transaction import Transaction

router = APIRouter(prefix="/transactions", tags=["transactions"])


class TransactionOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    item_id: uuid.UUID
    plaid_transaction_id: str
    amount: Decimal
    merchant_name: str | None
    category: str | None
    date: str
    posted: bool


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
    return [
        TransactionOut(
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
        for t in txns
    ]
