"""Transaction model.

Transactions are line items from a Plaid Item (bank account connection).
They're immutable once posted — Plaid's `transaction_id` is the natural
key, and we only ever INSERT (never UPDATE) for posted transactions. Pending
transactions can change (amount, description) until they post.

Design:
- Foreign key to Item so transactions know which account they came from.
- Denormalized `user_id` for efficient queries like "all of my transactions."
- `plaid_transaction_id` is unique + indexed for idempotency (Plaid sync is
  idempotent: you can call it twice with the same cursor and get no new
  transactions, but if you sync with two different cursors they might overlap).
- `amount` is stored as a signed decimal (negative = debit, positive = credit).
- `category` is a single denormalized string for MVP (Plaid gives you a
  detailed hierarchy; we'll normalize later if needed).
- `posted` tracks whether Plaid has marked the transaction final. Pending
  transactions can be updated on future syncs; posted ones are immutable.
"""

import uuid
from decimal import Decimal

from sqlalchemy import DECIMAL, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Transaction(Base, TimestampMixin):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Null for manually-entered transactions (no Plaid account behind them).
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("items.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # Plaid's stable identifier. For manual entries we synthesize a
    # "manual_<uuid>" value so the unique/idempotency invariant still holds.
    plaid_transaction_id: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )

    # Amount in USD. Negative = debit (money out), positive = credit (money in).
    amount: Mapped[Decimal] = mapped_column(DECIMAL(10, 2), nullable=False, index=True)

    # Merchant name as reported by Plaid (may be user-edited on pending transactions).
    merchant_name: Mapped[str | None] = mapped_column(String(255))

    # Category (Plaid's `personal_finance_category.primary`). Denormalized;
    # examples: "FOOD_AND_DRINK", "TRANSFER", "PAYROLL".
    category: Mapped[str | None] = mapped_column(String(100), index=True)

    # Transaction date in YYYY-MM-DD format (Plaid's local date, not timezone-aware).
    date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)

    # Whether Plaid considers this transaction final. False = pending, True = posted.
    # Pending transactions can change amount/merchant on future syncs.
    posted: Mapped[bool] = mapped_column(default=False, index=True)

    def __repr__(self) -> str:
        return f"<Transaction id={self.id} merchant={self.merchant_name!r} amount={self.amount}>"
