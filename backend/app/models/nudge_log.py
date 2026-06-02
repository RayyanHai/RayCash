"""NudgeLog model — append-only table for proactive-agent evals.

Every time the weekly nudge job runs for a user, one row is written here.
It records:
  - The numbers the model received (numbers_snapshot) — never changes.
  - The narrative + risk_flags the model generated.
  - When the nudge was generated.
  - The email it was sent to (for debugging).
  - actuals_captured_at — set later by a separate "compare forecast to actuals"
    job. While NULL it means the eval hasn't been run yet for this nudge.

This table is the foundation of the evals story:
  "Did the model's risk_flags predict what actually happened next month?"

NEVER update or delete rows — this is an audit trail.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NudgeLog(Base):
    __tablename__ = "nudge_log"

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

    # The YYYY-MM period this nudge covers.
    period: Mapped[str] = mapped_column(String(7), nullable=False)

    # Full structured payload passed to the LLM — never changes after write.
    # Lets you re-evaluate model quality offline without re-fetching data.
    numbers_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)

    # The model's output.
    narrative: Mapped[str] = mapped_column(Text, nullable=False)
    risk_flags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    # When this nudge was generated.
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # Email address the nudge was sent to (NULL if dry-run or send failed).
    email_sent_to: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Set by the evals job after month-end actuals are in.
    # NULL = eval not yet run for this nudge.
    actuals_captured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return (
            f"<NudgeLog user_id={self.user_id} period={self.period} "
            f"generated_at={self.generated_at}>"
        )
