"""Audit log model.

Why this exists:
- Sensitive operations (token created, token decrypted, account linked,
  data exported) leave a record. If something goes wrong, this is how
  I'd reconstruct what happened.
- The audit log is APPEND-ONLY. Nothing in the app should ever UPDATE
  or DELETE rows here. Enforced by convention now; by Postgres role
  permissions in production.
- Audit rows never contain the sensitive payload itself — only metadata
  about the operation. Logging the encrypted token would defeat the
  purpose of encrypting it.
"""

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuditLog(Base):
    __tablename__ = "audit_log"
    # No TimestampMixin — we only want `at`, not updated_at; this is append-only.

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )

    # Examples: "token.created", "token.decrypted", "account.linked".
    # Use dotted namespacing so we can group later.
    event: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    # Free-form metadata about the event. NEVER put the secret itself in here.
    # OK: {"item_id": "abc", "institution": "Chase"}
    # NOT OK: {"access_token": "..."}
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSON)

    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    def __repr__(self) -> str:
        return f"<AuditLog event={self.event} at={self.at}>"
