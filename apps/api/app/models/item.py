"""Plaid Item model.

A Plaid "Item" represents one user's connection to one financial
institution. One Item can encompass multiple Accounts (checking, savings,
credit card) — those land in Phase 1b.

Security properties:
- `access_token` is encrypted at rest via `EncryptedString`. The
  application sees plaintext when it reads the column; Postgres stores
  ciphertext. Decryption is transparent.
- `plaid_item_id` is Plaid's stable identifier — not a secret, safe to
  log, used for idempotency on re-link attempts.
- The link event is recorded in the audit log (`account.linked`) inside
  the same transaction that creates the Item row, so the two either both
  land or neither does.
"""

import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import EncryptedString


class Item(Base, TimestampMixin):
    __tablename__ = "items"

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

    # Plaid's stable identifier for this connection. Unique across all items.
    plaid_item_id: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )

    # Bank metadata. Denormalized from Plaid for convenience — these change
    # only if Plaid changes them, and there's no near-term feature that
    # needs an `institutions` table.
    institution_id: Mapped[str | None] = mapped_column(String(50))
    institution_name: Mapped[str | None] = mapped_column(String(200))

    # The Plaid access_token — long-lived credential for this connection.
    # Encrypted at rest via the EncryptedString TypeDecorator. The column
    # length is for the ciphertext, not the plaintext (Fernet ~1.3x + header).
    access_token: Mapped[str] = mapped_column(EncryptedString(500), nullable=False)

    # Opaque cursor returned by /transactions/sync. NULL means "never synced."
    # Populated in Phase 1b. Don't try to interpret the value.
    transactions_cursor: Mapped[str | None] = mapped_column(String(500))

    def __repr__(self) -> str:
        return f"<Item id={self.id} institution={self.institution_name!r}>"
