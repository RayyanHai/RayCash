"""Plaid client wrapper.

This module is the *only* place that knows how to talk to Plaid. Routes
call into here; this module returns plain dicts / dataclasses so the
route layer doesn't have to know about Plaid SDK types.

When PLAID_ENV=mock, we use plaid_mock.py instead (same interface, dummy
data). This lets us build end-to-end without real credentials.

Design notes:
- The official `plaid-python` SDK is sync. Our app is async (FastAPI +
  async SQLAlchemy). We bridge by wrapping every Plaid call in
  `asyncio.to_thread(...)`. This keeps the event loop unblocked while
  the SDK does blocking I/O on a worker thread. The wrapping happens at
  this boundary so callers don't have to think about it.
- The Plaid client is built lazily and cached. We don't construct it at
  import time because settings might not be ready then (and we don't
  want an import-time crash if Plaid creds aren't configured for code
  paths that don't need them).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from plaid.api import plaid_api
from plaid.configuration import Configuration
from plaid.api_client import ApiClient
from plaid.model.country_code import CountryCode
from plaid.model.institutions_get_by_id_request import InstitutionsGetByIdRequest
from plaid.model.item_public_token_exchange_request import (
    ItemPublicTokenExchangeRequest,
)
from plaid.model.products import Products
from plaid.model.sandbox_public_token_create_request import (
    SandboxPublicTokenCreateRequest,
)

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


def _use_mock(settings: Settings | None = None) -> bool:
    """Check whether to use the mock Plaid service."""
    settings = settings or get_settings()
    return settings.plaid_env == "mock"


# Plaid environment hosts. The SDK's Configuration accepts a host URL string.
_HOSTS = {
    "sandbox": "https://sandbox.plaid.com",
    "development": "https://development.plaid.com",
    "production": "https://production.plaid.com",
}


class PlaidNotConfigured(RuntimeError):
    """Raised when a Plaid call is attempted without credentials set."""


@lru_cache
def _build_client(client_id: str, secret: str, env: str) -> plaid_api.PlaidApi:
    """Construct a Plaid API client. Cached because the underlying HTTP
    connection pool is worth reusing across calls."""
    configuration = Configuration(
        host=_HOSTS[env],
        api_key={"clientId": client_id, "secret": secret},
    )
    return plaid_api.PlaidApi(ApiClient(configuration))


def _get_client(settings: Settings | None = None) -> plaid_api.PlaidApi:
    settings = settings or get_settings()
    secret = settings.plaid_secret.get_secret_value()
    if not settings.plaid_client_id or not secret:
        raise PlaidNotConfigured(
            "PLAID_CLIENT_ID and PLAID_SECRET must be set in .env to call Plaid."
        )
    return _build_client(settings.plaid_client_id, secret, settings.plaid_env)


# --- Public, async-friendly API ---------------------------------------------


@dataclass(frozen=True)
class TokenExchangeResult:
    """Result of exchanging a public_token for an access_token."""

    access_token: str
    plaid_item_id: str


@dataclass(frozen=True)
class InstitutionInfo:
    """Identifying metadata about an institution. Both fields can be None
    if Plaid doesn't return them (sandbox edge cases)."""

    institution_id: str | None
    institution_name: str | None


async def create_link_token(user_id: str) -> str:
    """Create a Plaid Link token for the given user.

    The link_token is a short-lived (30-minute) token that initializes the
    Plaid Link widget in the browser. It encodes the products and settings
    the user will see during the link flow.

    If PLAID_ENV=mock, delegates to the mock service.
    """
    if _use_mock():
        from app.services import plaid_mock
        return await plaid_mock.create_link_token(user_id)

    client = _get_client()

    def _call() -> Any:
        from plaid.model.link_token_create_request import LinkTokenCreateRequest  # noqa: PLC0415
        from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser  # noqa: PLC0415

        request = LinkTokenCreateRequest(
            products=[Products("transactions")],
            client_name="raycash",
            country_codes=[CountryCode("US")],
            language="en",
            user=LinkTokenCreateRequestUser(client_user_id=user_id),
        )
        return client.link_token_create(request)

    log.info("plaid.link_token.create", user_id=user_id)
    response = await asyncio.to_thread(_call)
    return response["link_token"]


async def create_sandbox_public_token(
    institution_id: str = "ins_109508",
    products: list[str] | None = None,
) -> str:
    """Mint a sandbox public_token directly, without a UI flow.

    Sandbox-only. In development or production environments, the public
    token is minted via Plaid Link in a browser (Phase 2). We use this
    backend-only endpoint to exercise the link flow end-to-end before the
    frontend exists.

    `ins_109508` is "First Platypus Bank" — the default sandbox bank that
    supports all products. `products` defaults to ["transactions"] which
    matches our least-privilege scope.

    If PLAID_ENV=mock, delegates to the mock service.
    """
    settings = get_settings()
    if _use_mock(settings):
        from app.services import plaid_mock
        return await plaid_mock.create_sandbox_public_token(institution_id, products)

    if settings.plaid_env != "sandbox":
        raise RuntimeError(
            "create_sandbox_public_token is sandbox-only; "
            f"PLAID_ENV is currently {settings.plaid_env!r}."
        )

    client = _get_client(settings)
    product_list = [Products(p) for p in (products or ["transactions"])]

    def _call() -> Any:
        request = SandboxPublicTokenCreateRequest(
            institution_id=institution_id,
            initial_products=product_list,
        )
        return client.sandbox_public_token_create(request)

    log.info("plaid.sandbox_public_token.create", institution_id=institution_id)
    response = await asyncio.to_thread(_call)
    return response["public_token"]


async def exchange_public_token(public_token: str) -> TokenExchangeResult:
    """Exchange a short-lived public_token for a long-lived access_token.

    NOTE: never log `public_token` or `access_token`. The structlog
    redactor will catch field names matching either, but the discipline
    is "don't log them in the first place."

    If PLAID_ENV=mock, delegates to the mock service.
    """
    if _use_mock():
        from app.services import plaid_mock
        return await plaid_mock.exchange_public_token(public_token)

    client = _get_client()

    def _call() -> Any:
        request = ItemPublicTokenExchangeRequest(public_token=public_token)
        return client.item_public_token_exchange(request)

    log.info("plaid.public_token.exchange")
    response = await asyncio.to_thread(_call)
    return TokenExchangeResult(
        access_token=response["access_token"],
        plaid_item_id=response["item_id"],
    )


async def get_institution_info(institution_id: str) -> InstitutionInfo:
    """Look up institution metadata by id.

    Used to denormalize institution_name onto our `Item` row at link time
    so we don't need a separate institutions table.

    If PLAID_ENV=mock, delegates to the mock service.
    """
    if _use_mock():
        from app.services import plaid_mock
        return await plaid_mock.get_institution_info(institution_id)

    client = _get_client()

    def _call() -> Any:
        request = InstitutionsGetByIdRequest(
            institution_id=institution_id,
            country_codes=[CountryCode("US")],
        )
        return client.institutions_get_by_id(request)

    response = await asyncio.to_thread(_call)
    institution = response.get("institution", {})
    return InstitutionInfo(
        institution_id=institution.get("institution_id"),
        institution_name=institution.get("name"),
    )


async def sync_transactions(
    access_token: str,
    cursor: str | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Fetch transactions from Plaid via /transactions/sync.

    Returns (transactions, new_cursor). Each transaction is a dict with:
    - transaction_id: Plaid's stable ID
    - merchant_name: the merchant
    - amount: transaction amount (negative for debits)
    - category: category string
    - date: YYYY-MM-DD
    - posted: bool (whether transaction is finalized)

    The cursor is opaque — just persist it and pass it back on the next
    call to avoid re-fetching the same transactions.

    If PLAID_ENV=mock, delegates to the mock service.
    """
    if _use_mock():
        from app.services import plaid_mock
        txns, new_cursor = await plaid_mock.sync_transactions(access_token, cursor)
        return (
            [
                {
                    "transaction_id": t.transaction_id,
                    "merchant_name": t.merchant_name,
                    "amount": t.amount,
                    "category": t.category[0] if t.category else "Uncategorized",
                    "date": t.date,
                    "posted": t.posted,
                }
                for t in txns
            ],
            new_cursor,
        )

    client = _get_client()

    def _call() -> Any:
        from plaid.model.transactions_sync_request import TransactionsSyncRequest

        request = TransactionsSyncRequest(access_token=access_token, cursor=cursor)
        return client.transactions_sync(request)

    log.info("plaid.transactions.sync", has_cursor=cursor is not None)
    response = await asyncio.to_thread(_call)

    transactions = []
    for txn in response.get("added", []):
        transactions.append(
            {
                "transaction_id": txn.get("transaction_id"),
                "merchant_name": txn.get("merchant_name") or txn.get("name", "Unknown"),
                "amount": txn.get("amount"),
                "category": txn.get("personal_finance_category", {}).get("primary", "Uncategorized"),
                "date": txn.get("date"),
                "posted": not txn.get("pending", False),
            }
        )

    return transactions, response.get("next_cursor", "")
