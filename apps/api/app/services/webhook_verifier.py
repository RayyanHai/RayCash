"""Plaid webhook signature verification.

Plaid signs every outbound webhook with a short-lived JWT placed in the
`Plaid-Verification` request header.  The JWT is signed with an ES256
(ECDSA P-256) key whose public half can be fetched from Plaid's
/webhook_verification_key/get endpoint using our client credentials.

Verification protocol (per Plaid docs):
1. Decode the JWT header (unverified) to obtain the key ID (`kid`).
2. Fetch the corresponding EC public key from Plaid.
3. Verify the JWT signature using that key.
4. Check `iat` (issued-at) is within MAX_TOKEN_AGE_SECONDS — guards replay.
5. SHA-256 the raw request body; compare to `request_body_sha256` in claims.

In mock mode (PLAID_ENV=mock) all verification is skipped — any body passes.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from typing import TYPE_CHECKING, Any

import jwt

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.services.plaid import PlaidNotConfigured, _get_client, _use_mock

if TYPE_CHECKING:
    pass

log = get_logger(__name__)

MAX_TOKEN_AGE_SECONDS = 300  # 5-minute replay window (Plaid's stated policy)


class WebhookVerificationError(ValueError):
    """Raised when a Plaid webhook JWT fails any verification step."""


async def verify_plaid_webhook(
    verification_token: str,
    raw_body: bytes,
    settings: Settings | None = None,
) -> None:
    """Verify a Plaid webhook.  Raises WebhookVerificationError if invalid.

    Callers should map WebhookVerificationError → HTTP 400.
    """
    settings = settings or get_settings()
    if _use_mock(settings):
        return

    if not verification_token:
        raise WebhookVerificationError("Missing Plaid-Verification header")

    # Decode header without verifying to extract kid.
    try:
        header = jwt.get_unverified_header(verification_token)
    except jwt.DecodeError as exc:
        raise WebhookVerificationError(f"Malformed JWT header: {exc}") from exc

    kid = header.get("kid")
    if not kid:
        raise WebhookVerificationError("JWT header missing 'kid'")

    public_key = await _fetch_plaid_key(kid, settings)

    try:
        claims: dict[str, Any] = jwt.decode(
            verification_token,
            public_key,
            algorithms=["ES256"],
            options={
                "verify_exp": False,   # Plaid JWTs have no `exp`
                "verify_nbf": False,
                "require": ["iat", "request_body_sha256"],
            },
        )
    except jwt.InvalidTokenError as exc:
        raise WebhookVerificationError(f"JWT verification failed: {exc}") from exc

    age = abs(time.time() - claims["iat"])
    if age > MAX_TOKEN_AGE_SECONDS:
        raise WebhookVerificationError(
            f"Webhook JWT is stale ({age:.0f}s > {MAX_TOKEN_AGE_SECONDS}s)"
        )

    body_hash = hashlib.sha256(raw_body).hexdigest()
    if claims["request_body_sha256"] != body_hash:
        raise WebhookVerificationError("Request body SHA-256 does not match JWT claim")

    log.info("plaid.webhook.verified", kid=kid)


async def _fetch_plaid_key(kid: str, settings: Settings) -> Any:
    """Return a PyJWT-compatible EC public key for the given kid."""
    try:
        client = _get_client(settings)
    except PlaidNotConfigured as exc:
        raise WebhookVerificationError(
            "Cannot verify webhook: Plaid credentials not configured."
        ) from exc

    def _call() -> Any:
        from plaid.model.webhook_verification_key_get_request import (  # noqa: PLC0415
            WebhookVerificationKeyGetRequest,
        )
        return client.webhook_verification_key_get(
            WebhookVerificationKeyGetRequest(key_id=kid)
        )

    try:
        response = await asyncio.to_thread(_call)
    except Exception as exc:  # noqa: BLE001
        raise WebhookVerificationError(
            f"Failed to fetch Plaid verification key: {exc}"
        ) from exc

    jwk = response["key"]
    jwk_dict = {
        "kty": getattr(jwk, "kty", None),
        "crv": getattr(jwk, "crv", None),
        "x": getattr(jwk, "x", None),
        "y": getattr(jwk, "y", None),
    }

    try:
        from jwt.algorithms import ECAlgorithm  # noqa: PLC0415
        return ECAlgorithm.from_jwk(jwk_dict)
    except Exception as exc:  # noqa: BLE001
        raise WebhookVerificationError(f"Failed to load EC key from JWK: {exc}") from exc
