"""Mock Plaid service for testing/development without real credentials.

Returns deterministic dummy data. Use when PLAID_ENV=mock in settings.
The mock implements the same interface as the real plaid.py service so
the app doesn't know the difference.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.services.plaid import InstitutionInfo, TokenExchangeResult


@dataclass(frozen=True)
class MockTransaction:
    """A mock transaction. Matches Plaid's response structure."""

    transaction_id: str
    merchant_name: str
    amount: float
    category: list[str]
    date: str
    posted: bool


async def create_link_token(user_id: str) -> str:
    """Mock link token. Always returns the same sentinel value."""
    return f"link-token-mock-{user_id}"


async def create_sandbox_public_token(
    institution_id: str = "ins_109508",
    products: list[str] | None = None,
) -> str:
    """Mock public_token. Always returns the same token."""
    return "public-sandbox-mock-abc123def456"


async def exchange_public_token(public_token: str) -> TokenExchangeResult:
    """Mock token exchange. Deterministic based on input."""
    if not public_token.startswith("public-sandbox-mock-"):
        raise ValueError("Mock only accepts public-sandbox-mock-* tokens")
    return TokenExchangeResult(
        access_token="access-sandbox-mock-xyz789",
        plaid_item_id="item-mock-abc",
    )


async def get_institution_info(institution_id: str) -> InstitutionInfo:
    """Mock institution lookup."""
    institutions = {
        "ins_109508": InstitutionInfo(
            institution_id="ins_109508",
            institution_name="First Platypus Bank (Mock)",
        ),
    }
    return institutions.get(
        institution_id,
        InstitutionInfo(institution_id=institution_id, institution_name="Unknown (Mock)"),
    )


async def sync_transactions(
    access_token: str,
    cursor: str | None = None,
) -> tuple[list[MockTransaction], str]:
    """Mock transactions sync.

    Returns a fixed set of transactions + a new cursor. On first call
    (cursor=None), returns all transactions. On subsequent calls,
    returns an empty list (no new transactions since last sync).
    """
    if cursor is not None:
        # Already synced; no new transactions
        return [], cursor

    # First sync: return some dummy transactions
    now = datetime.now()
    transactions = [
        MockTransaction(
            transaction_id="txn-mock-001",
            merchant_name="Whole Foods",
            amount=-47.32,
            category=["Food and Drink", "Groceries"],
            date=(now - timedelta(days=5)).date().isoformat(),
            posted=True,
        ),
        MockTransaction(
            transaction_id="txn-mock-002",
            merchant_name="GitHub",
            amount=-10.00,
            category=["Software"],
            date=(now - timedelta(days=3)).date().isoformat(),
            posted=True,
        ),
        MockTransaction(
            transaction_id="txn-mock-003",
            merchant_name="McDonald's",
            amount=-12.45,
            category=["Food and Drink", "Restaurants"],
            date=(now - timedelta(days=1)).date().isoformat(),
            posted=False,
        ),
    ]
    # Mock cursor: just increment a counter
    new_cursor = "mock-cursor-v1"
    return transactions, new_cursor
