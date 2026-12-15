"""Structured logging setup.

Why structlog over the stdlib logging module:
- Emits JSON in production by default — machine-parseable, easy to grep
  and to ship to a log aggregator later.
- Pretty console output in development — colored, readable.
- Composable processors — we use one to redact sensitive fields.

Usage in app code:

    from app.core.logging import get_logger
    log = get_logger(__name__)

    log.info("user.created", user_id=str(user.id))
    log.warning("plaid.sync.cursor_reset", item_id=item.id)
    log.error("encryption.decrypt_failed")  # never log the ciphertext

Note the structlog idiom: the first argument is a stable EVENT NAME,
not a free-form message. This makes log queries reliable.
"""

import logging
import sys
from typing import Any

import structlog

# Field names that should be redacted in log output, no matter where they
# appear. Add new ones here as new sensitive concepts enter the codebase.
SENSITIVE_FIELDS: set[str] = {
    "access_token",
    "public_token",
    "fernet_key",
    "fernet_old_keys",
    "password",
    "secret",
    "api_key",
    "authorization",
    "cookie",
}


def _redact_sensitive(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """structlog processor that replaces sensitive values with '***'.

    Matches on key NAMES (case-insensitive). Doesn't try to detect
    secrets by content — that's a losing game. If you find yourself
    needing to log a sensitive value to debug something, you have a
    problem with your debugging, not with the redactor.
    """
    for key in list(event_dict.keys()):
        if key.lower() in SENSITIVE_FIELDS:
            event_dict[key] = "***"
    return event_dict


def configure_logging(level: str = "INFO", json_format: bool = False) -> None:
    """Configure structlog and the stdlib logging it bridges to.

    Call this once at app startup.
    """
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=level,
    )

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        _redact_sensitive,
    ]

    if json_format:
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(level)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Get a logger. Pass __name__ from the calling module."""
    return structlog.get_logger(name)
