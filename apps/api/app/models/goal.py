"""Goal and GoalContribution models.

A goal is a *savings target* that accumulates toward an amount, optionally
by a deadline (e.g. "save $500 for spring break by March"). You want
`saved` to climb toward `target_amount` — the opposite direction of a budget.

Design decisions:
- Goal progress is tracked via explicit GoalContribution rows, not derived
  from transactions. `saved = sum(contributions.amount)`. Explicit contributions
  are always correct; auto-derivation from transactions can be layered on later.
- `deadline` is nullable — an open-ended goal has no due date.
- `status` is a plain string enum: "active" | "achieved" | "archived".
  Stored as a string for forward-compat without a schema migration.
- GoalContribution.date is a real DATE column (not a string) — contributions
  are user-entered events, not Plaid-imported data.
- All queries must filter by `user_id` (via Goal join) — security invariant.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import DECIMAL, Date, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Goal(Base, TimestampMixin):
    __tablename__ = "goals"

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

    # Human-readable name, e.g. "Spring break trip" or "Emergency fund".
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    # The savings target in USD.
    target_amount: Mapped[Decimal] = mapped_column(DECIMAL(12, 2), nullable=False)

    # Optional target completion date. NULL = open-ended.
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Lifecycle status. Values: "active" | "achieved" | "archived".
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    def __repr__(self) -> str:
        return (
            f"<Goal id={self.id} name={self.name!r} "
            f"target={self.target_amount} deadline={self.deadline}>"
        )


class GoalContribution(Base):
    """A single logged contribution toward a Goal.

    Each row represents one explicit save event (e.g. "I moved $50 to
    savings today"). The finance engine sums these to derive GoalStatus.saved.

    This model is append-only: no updated_at, no soft-delete. To reverse
    a contribution, log a negative-amount row.
    """

    __tablename__ = "goal_contributions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    goal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("goals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Amount saved in this contribution (positive = save, negative = reversal).
    amount: Mapped[Decimal] = mapped_column(DECIMAL(12, 2), nullable=False)

    # The date the user considers this contribution to have happened.
    # User-entered; not necessarily today.
    date: Mapped[date] = mapped_column(Date, nullable=False)

    # Optional freeform note, e.g. "birthday money from grandma".
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Append-only — only created_at, no updated_at.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"<GoalContribution goal_id={self.goal_id} "
            f"amount={self.amount} date={self.date}>"
        )
