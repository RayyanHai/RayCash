"""Audit log service.

Single entry point for writing audit records. All sensitive operations
should call this rather than INSERTing into the table directly. Centralizing
the write path makes it easy to add cross-cutting concerns later (e.g.,
shipping audit events to a separate sink, tamper-evidence chaining).
"""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.audit import AuditLog

log = get_logger(__name__)


# Allowlist of known event names. Forces every new sensitive event to be
# named here explicitly rather than being typo'd inline.
KNOWN_EVENTS: set[str] = {
    "user.created",
    "token.created",
    "token.decrypted",
    "token.rotated",
    "account.linked",
    "account.unlinked",
    "data.exported",
}


async def record_audit_event(
    session: AsyncSession,
    *,
    event: str,
    user_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Write an audit log entry.

    Caller is responsible for committing the session. We don't commit
    here because audit events are often part of a larger transaction
    (e.g., creating a token AND recording its creation in one atomic op).

    Raises ValueError if `event` is not in KNOWN_EVENTS — fail loudly
    rather than silently accepting typos.
    """
    if event not in KNOWN_EVENTS:
        raise ValueError(
            f"Unknown audit event {event!r}. Add it to KNOWN_EVENTS in services/audit.py."
        )

    entry = AuditLog(
        user_id=user_id,
        event=event,
        metadata_=metadata or {},
    )
    session.add(entry)

    # Also log it — structured logs are easier to grep day-to-day, the
    # audit table is the system of record.
    # Note: we use `audit_event=` rather than `event=` because structlog's
    # first positional argument is already exposed in the log dict as `event`.
    # Passing both would collide.
    log.info(
        "audit.event",
        audit_event=event,
        user_id=str(user_id) if user_id else None,
        metadata=metadata,
    )
