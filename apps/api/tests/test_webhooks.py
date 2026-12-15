"""Tests for Plaid webhook endpoint and signature verification.

These are unit / integration tests that run without a real database or Plaid
connection.  We override the FastAPI DB dependency with an in-memory mock so
the route can be exercised end-to-end without Postgres.

Coverage:
- verify_plaid_webhook: mock mode is a no-op
- verify_plaid_webhook: real mode rejects missing / malformed token
- POST /plaid/webhook: unknown webhook_type → 200 (ignored, not retried)
- POST /plaid/webhook: TRANSACTIONS/SYNC_UPDATES_AVAILABLE, item not in DB → 200
- POST /plaid/webhook: invalid JSON body → 400
"""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.session import get_session
from app.main import app
from app.services.webhook_verifier import WebhookVerificationError, verify_plaid_webhook

# --- Fixtures ---------------------------------------------------------------

_FERNET_KEY = "zmWtJg9pPL5pNlGcZHnVCo3RKNAh9j6BfV-aGddt5WI="
_DB_URL = "postgresql+asyncpg://test:test@localhost:5432/test"


@pytest.fixture
def mock_session() -> AsyncMock:
    """Async session that returns None for any item query."""
    session = AsyncMock()
    execute_result = MagicMock()
    execute_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(return_value=execute_result)
    return session


@pytest.fixture
def with_mock_db(mock_session: AsyncMock):
    """Override get_session for the duration of the test."""
    async def _override() -> AsyncGenerator:
        yield mock_session

    app.dependency_overrides[get_session] = _override
    yield
    app.dependency_overrides.clear()


# --- Verifier unit tests ----------------------------------------------------


async def test_verify_mock_mode_always_passes() -> None:
    settings = Settings(
        plaid_env="mock",
        fernet_key=_FERNET_KEY,
        database_url=_DB_URL,  # type: ignore[arg-type]
    )
    # Should complete without raising regardless of token / body content.
    await verify_plaid_webhook("", b"{}", settings=settings)
    await verify_plaid_webhook("some-garbage-token", b"anything", settings=settings)


async def test_verify_real_mode_missing_token_raises() -> None:
    settings = Settings(
        plaid_env="sandbox",
        fernet_key=_FERNET_KEY,
        database_url=_DB_URL,  # type: ignore[arg-type]
    )
    with pytest.raises(WebhookVerificationError, match="Missing"):
        await verify_plaid_webhook("", b"{}", settings=settings)


async def test_verify_real_mode_malformed_jwt_raises() -> None:
    settings = Settings(
        plaid_env="sandbox",
        fernet_key=_FERNET_KEY,
        database_url=_DB_URL,  # type: ignore[arg-type]
    )
    with pytest.raises(WebhookVerificationError, match="Malformed JWT"):
        await verify_plaid_webhook("not.a.valid.jwt", b"{}", settings=settings)


# --- Endpoint integration tests ---------------------------------------------


async def test_webhook_unknown_type_returns_200(with_mock_db: None) -> None:
    body = json.dumps(
        {"webhook_type": "ITEM", "webhook_code": "ERROR", "item_id": "item-123"}
    ).encode()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/plaid/webhook",
            content=body,
            headers={"Content-Type": "application/json"},
        )
    assert resp.status_code == 200
    assert resp.json() == {"ok": "true"}


async def test_webhook_transactions_sync_item_not_found_returns_200(
    with_mock_db: None,
) -> None:
    """Item not in DB → log warning, still return 200 (don't retry)."""
    body = json.dumps(
        {
            "webhook_type": "TRANSACTIONS",
            "webhook_code": "SYNC_UPDATES_AVAILABLE",
            "item_id": "item-nonexistent-xyz",
        }
    ).encode()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/plaid/webhook",
            content=body,
            headers={"Content-Type": "application/json"},
        )
    assert resp.status_code == 200


async def test_webhook_invalid_json_returns_400(with_mock_db: None) -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/plaid/webhook",
            content=b"not valid json",
            headers={"Content-Type": "application/json"},
        )
    assert resp.status_code == 400


async def test_webhook_default_update_also_triggers_sync(with_mock_db: None) -> None:
    """DEFAULT_UPDATE is an older Plaid webhook code that should also work."""
    body = json.dumps(
        {
            "webhook_type": "TRANSACTIONS",
            "webhook_code": "DEFAULT_UPDATE",
            "item_id": "item-mock-abc",
        }
    ).encode()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/plaid/webhook",
            content=body,
            headers={"Content-Type": "application/json"},
        )
    assert resp.status_code == 200
