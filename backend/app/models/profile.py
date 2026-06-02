"""UserProfile model — 1:1 extension of the User table.

Stores per-user preferences and onboarding state that don't belong in the
core `users` table. A separate table keeps `users` clean and lets us add
profile fields without touching the auth-critical model.

Design decisions:
- `user_id` is both FK and UNIQUE — enforces the 1:1 relationship at the DB.
- `income_pattern` is a JSON blob: {sources: [...], cadence: "monthly", rough_monthly: 1500}.
  Deliberately schema-less so we can evolve the structure without a migration.
- `nudge_aggressiveness` controls the proactive agent cadence:
    "off"          — no proactive nudges
    "weekly"       — one nudge email per week (default)
    "daily-digest" — daily summary email
- `onboarded_at` is set by POST /onboarding/complete. NULL = not finished.
- `raw_onboarding` stores the verbatim wizard answers for later re-editing or
  debugging. Never displayed directly; used as a source of truth for re-populating
  the wizard.
- All queries are scoped to `user_id` — security invariant.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class UserProfile(Base, TimestampMixin):
    __tablename__ = "user_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # 1:1 with users. UNIQUE enforced at DB level.
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # JSON: {sources: [...], cadence: "bi-weekly", rough_monthly: 1500}
    # NULL until the user completes onboarding step 1.
    income_pattern: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Proactive agent cadence. Default: "weekly".
    nudge_aggressiveness: Mapped[str] = mapped_column(
        String(20), nullable=False, default="weekly"
    )

    # Set by POST /onboarding/complete. NULL = onboarding not finished.
    onboarded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Verbatim step answers from the onboarding wizard.
    # Schema: {step_1: {...}, step_2: {...}, ...}
    raw_onboarding: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<UserProfile user_id={self.user_id} "
            f"onboarded_at={self.onboarded_at} "
            f"nudge={self.nudge_aggressiveness!r}>"
        )
