"""Transaction sync service.

Handles the idempotent insert of transactions from Plaid's sync response.
"""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import Item
from app.models.transaction import Transaction


async def sync_item_transactions(
    session: AsyncSession,
    item_id: str,
    plaid_transaction_data: list[dict],
) -> int:
    """Insert transactions from a Plaid sync response.

    `plaid_transaction_data` is the list of transactions returned by the
    Plaid sync service. Each dict has:
    - transaction_id
    - merchant_name
    - amount
    - category
    - date
    - posted

    Returns the count of newly inserted transactions. Plaid transactions are
    idempotent by plaid_transaction_id (unique constraint), so duplicate
    syncs don't cause re-inserts.
    """
    # Get the Item to extract user_id. Item PK is UUID; convert from str.
    item = await session.get(Item, uuid.UUID(item_id) if isinstance(item_id, str) else item_id)
    if not item:
        raise ValueError(f"Item {item_id} not found.")

    inserted = 0
    for txn_data in plaid_transaction_data:
        # Check if we already have this transaction.
        existing = await session.scalar(
            select(Transaction).where(
                Transaction.plaid_transaction_id == txn_data["transaction_id"]
            )
        )
        if existing:
            # Already inserted; skip.
            continue

        # Insert new transaction.
        txn = Transaction(
            user_id=item.user_id,
            item_id=item.id,
            plaid_transaction_id=txn_data["transaction_id"],
            amount=Decimal(str(txn_data["amount"])),
            merchant_name=txn_data.get("merchant_name"),
            category=txn_data.get("category"),
            date=txn_data["date"],
            posted=txn_data.get("posted", False),
        )
        session.add(txn)
        inserted += 1

    return inserted
