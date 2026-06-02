"""Shared pytest configuration.

For Phase 0 we don't have many tests, but the patterns established here
matter: settings overrides via env vars, no real DB needed for unit tests.
"""

import os

# Set test-only env vars BEFORE any app imports.
# These are obviously fake values that exist only so settings can be
# constructed without a real .env file in CI / test environments.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
)
# A real, valid Fernet key (32 url-safe-base64-encoded bytes). Required because
# Fernet validates the key format. This particular key has no meaning.
os.environ.setdefault("FERNET_KEY", "zmWtJg9pPL5pNlGcZHnVCo3RKNAh9j6BfV-aGddt5WI=")
# Use the mock Plaid service in tests — no real credentials needed.
os.environ.setdefault("PLAID_ENV", "mock")
