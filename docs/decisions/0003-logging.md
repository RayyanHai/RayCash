# ADR-0003: Structured logging with sensitive-field redaction

**Status:** Accepted
**Date:** 2026-05-23

## Context

Logs are the primary debugging tool for a backend service, but they're also a common source of data leaks. Default behavior of most logging libraries — including Python's stdlib `logging` — happily formats whatever object you hand it, including secrets in dict reprs or stack traces. A logging policy needs to be in place before any code that handles sensitive data ships.

## Decision

Use `structlog` for all application logging, with:

1. **JSON output in production**, pretty colored output in development.
2. **Event-name-first idiom**: `log.info("user.created", user_id=...)` instead of `log.info(f"Created user {user_id}")`. Stable event names make logs queryable; interpolated f-strings don't.
3. **A redaction processor** that masks values whose KEY matches a known-sensitive set (`access_token`, `password`, `api_key`, etc.). Case-insensitive.
4. **Explicit policy**: sensitive values do not appear in log calls at all, even at debug level. The redactor is a safety net, not the primary defense.

## Alternatives considered

- **Stdlib `logging` with a custom Formatter.** Works, but encourages f-string-based messages which lose structure and don't survive aggregation. Also harder to attach contextual fields (request IDs, user IDs) cleanly.
- **`loguru`.** Pleasant API, but its global-singleton style fights with FastAPI's dependency injection and makes per-request context harder.
- **No redaction at all, rely on developer discipline.** Discipline fails. The redactor catches mistakes that should never happen but inevitably will.
- **Content-based scanning (regex for high-entropy strings).** Too many false positives, too many ways to evade. Key-name matching is simple and reliable.

## Consequences

- Every log call uses the structlog style. The codebase doesn't sprinkle `logger.info(f"...")` calls.
- The redactor adds a small amount of overhead per log call (iterating event_dict keys). Negligible.
- The list of sensitive field names lives in `apps/api/app/core/logging.py` and has to be updated when new sensitive concepts enter the codebase. This is a recurring maintenance cost, but it's the right place to centralize the policy.
- JSON logs in production are not human-friendly without a tool (`jq`, log aggregator). Acceptable cost.

## Notes

- Implementation lives in `apps/api/app/core/logging.py`.
- Redactor is tested in `apps/api/tests/test_logging.py`.
- Audit log entries (separate from application logs) are written through `apps/api/app/services/audit.py`, which similarly never accepts the raw secret as a metadata value.
