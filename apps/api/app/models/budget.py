"""Budget model.

A budget is a recurring spending *limit* on a category that resets each
period (e.g. "≤ $300/month on FOOD_AND_DRINK"). You want spend to stay
below the limit — this is distinct from a Goal, which accumulates toward
a target.

Design decisions:
- `limit_amount` is DECIMAL(12,2) — no float arithmetic for money.
- `period` defaults to "monthly" but is a plain string so weekly/biweekly
  can be added without a schema migration.
- `active=False` is a soft-delete; we never hard-delete budgets so history
  is preserved for the monthly report.
- All queries must filter by `user_id` — this is a security invariant.
"""

import uuid
from decimal import Decimal

from sqlalchemy import DECIMAL, Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Budget(Base, TimestampMixin):
    __tablename__ = "budgets"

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

    # Matches Plaid's personal_finance_category.primary taxonomy,
    # e.g. "FOOD_AND_DRINK", "TRANSPORTATION", "ENTERTAINMENT".
    category: Mapped[str] = mapped_column(String(100), nullable=False)

    # The spending ceiling for this budget in the given period.
    limit_amount: Mapped[Decimal] = mapped_column(DECIMAL(12, 2), nullable=False)

    # Period granularity. "monthly" is the MVP default.
    # Future values: "weekly", "biweekly". Stored as a string so
    # new cadences can be added without schema changes.
    period: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly")

    # Soft-delete flag. active=False means the budget is archived but its
    # history is preserved for reports.
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __repr__(self) -> str:
        return (
            f"<Budget id={self.id} category={self.category!r} "
            f"limit={self.limit_amount} period={self.period}>"
        )
