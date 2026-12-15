"""Plaid endpoints.

Phase 1a: link flow only.
  POST /plaid/sandbox/public-token  → mint a sandbox public_token (sandbox env only)
  POST /plaid/items                 → exchange public_token, store encrypted Item

Phase 1b adds /plaid/items/{id}/sync. Phase 1c adds /plaid/webhook.

The exchange endpoint does three things in one transaction:
1. Calls Plaid to exchange the public_token for an access_token + item_id.
2. Calls Plaid again to fetch institution metadata (denormalized onto the row).
3. Inserts the Item row (with access_token going through EncryptedString) AND
   writes an audit log entry. Both succeed or both fail.
"""

from __future__ import annotations

import json as _json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import get_session
from app.models.item import Item
from app.models.user import User
from app.services import plaid as plaid_service
from app.services import transactions as transactions_service
from app.services.audit import record_audit_event

log = get_logger(__name__)

router = APIRouter(prefix="/plaid", tags=["plaid"])


# --- Schemas ----------------------------------------------------------------


class SandboxPublicTokenRequest(BaseModel):
    institution_id: str = Field(
        default="ins_109508",
        description="Plaid institution id. Default = 'First Platypus Bank' (sandbox).",
    )
    products: list[str] = Field(default_factory=lambda: ["transactions"])


class SandboxPublicTokenResponse(BaseModel):
    public_token: str


class LinkTokenRequest(BaseModel):
    user_id: uuid.UUID


class LinkTokenResponse(BaseModel):
    link_token: str


class ItemCreateRequest(BaseModel):
    public_token: str
    user_id: uuid.UUID


class ItemOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    plaid_item_id: str
    institution_id: str | None
    institution_name: str | None


# --- Endpoints --------------------------------------------------------------


@router.post(
    "/link-token",
    response_model=LinkTokenResponse,
    summary="Create a Plaid Link token to initialize the Link UI",
)
async def create_link_token(payload: LinkTokenRequest) -> LinkTokenResponse:
    try:
        token = await plaid_service.create_link_token(str(payload.user_id))
    except plaid_service.PlaidNotConfigured as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)
        ) from e
    return LinkTokenResponse(link_token=token)


@router.post(
    "/sandbox/public-token",
    response_model=SandboxPublicTokenResponse,
    summary="Mint a sandbox public_token (sandbox env only)",
)
async def sandbox_public_token(
    payload: SandboxPublicTokenRequest,
) -> SandboxPublicTokenResponse:
    try:
        token = await plaid_service.create_sandbox_public_token(
            institution_id=payload.institution_id,
            products=payload.products,
        )
    except plaid_service.PlaidNotConfigured as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)
        ) from e
    except RuntimeError as e:
        # e.g. trying to call this in a non-sandbox env
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        ) from e
    return SandboxPublicTokenResponse(public_token=token)


@router.post(
    "/items",
    response_model=ItemOut,
    status_code=status.HTTP_201_CREATED,
    summary="Exchange a public_token and persist the linked Item",
)
async def create_item(
    payload: ItemCreateRequest,
    db: AsyncSession = Depends(get_session),
) -> ItemOut:
    user = await _get_user_or_404(db, payload.user_id)

    # 1. Exchange the short-lived public_token for a long-lived access_token.
    try:
        exchange = await plaid_service.exchange_public_token(payload.public_token)
    except plaid_service.PlaidNotConfigured as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)
        ) from e

    # 2. Best-effort institution lookup. If it fails, we still link the Item;
    #    the columns are nullable and we'd rather have a working link than
    #    block on metadata fetch.
    institution_id, institution_name = await _fetch_institution_metadata(
        exchange.access_token
    )

    # 3. Insert + audit in one transaction.
    item = Item(
        user_id=user.id,
        plaid_item_id=exchange.plaid_item_id,
        institution_id=institution_id,
        institution_name=institution_name,
        access_token=exchange.access_token,
    )
    db.add(item)
    try:
        await db.flush()
    except IntegrityError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This Plaid item is already linked.",
        ) from e

    await record_audit_event(
        db,
        event="account.linked",
        user_id=user.id,
        metadata={
            "plaid_item_id": exchange.plaid_item_id,
            "institution_id": institution_id,
            "institution_name": institution_name,
        },
    )

    return ItemOut(
        id=item.id,
        user_id=item.user_id,
        plaid_item_id=item.plaid_item_id,
        institution_id=item.institution_id,
        institution_name=item.institution_name,
    )


@router.get("/items", response_model=list[ItemOut])
async def list_items(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> list[ItemOut]:
    query = select(Item).where(Item.user_id == user_id).order_by(Item.created_at)
    result = await db.execute(query)
    items = result.scalars().all()
    return [
        ItemOut(
            id=i.id,
            user_id=i.user_id,
            plaid_item_id=i.plaid_item_id,
            institution_id=i.institution_id,
            institution_name=i.institution_name,
        )
        for i in items
    ]


class SyncResponse(BaseModel):
    transactions_synced: int
    new_cursor: str


@router.post("/items/{item_id}/sync", response_model=SyncResponse)
async def sync_item(
    item_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> SyncResponse:
    """Sync transactions for an Item via Plaid.

    Fetches new transactions since the last sync (using the stored cursor),
    inserts them idempotently (by plaid_transaction_id), and updates the
    cursor for the next call.
    """
    result = await db.execute(
        select(Item).where(Item.id == item_id, Item.user_id == user_id)
    )
    item = result.scalar_one_or_none()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found."
        )

    # Call Plaid (or mock) to fetch transactions.
    try:
        txn_data, new_cursor = await plaid_service.sync_transactions(
            item.access_token, item.transactions_cursor
        )
    except plaid_service.PlaidNotConfigured as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)
        ) from e

    # Insert transactions.
    count = await transactions_service.sync_item_transactions(db, str(item.id), txn_data)

    # Log the sync (before updating cursor, so we log the OLD cursor state).
    log.info(
        "plaid.transactions.synced",
        item_id=str(item.id),
        transactions_count=count,
        had_cursor=item.transactions_cursor is not None,
    )

    # Update the item's cursor for next time.
    item.transactions_cursor = new_cursor
    db.add(item)

    return SyncResponse(transactions_synced=count, new_cursor=new_cursor)


_TRANSACTION_SYNC_CODES = frozenset(
    {"SYNC_UPDATES_AVAILABLE", "DEFAULT_UPDATE", "INITIAL_UPDATE"}
)


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def plaid_webhook(
    request: Request,
    db: AsyncSession = Depends(get_session),
) -> dict[str, str]:
    """Receive a Plaid webhook and dispatch to the appropriate handler.

    Plaid sends webhooks when new transactions are available, accounts
    change state, etc. We verify the JWT signature, parse the body, and
    trigger a sync for TRANSACTIONS events.

    Always returns 200 — Plaid retries on non-2xx, so returning errors
    for unhandled codes would cause unnecessary noise.
    """
    from app.services.webhook_verifier import (  # noqa: PLC0415
        WebhookVerificationError,
        verify_plaid_webhook,
    )

    raw_body = await request.body()
    verification_token = request.headers.get("Plaid-Verification", "")

    try:
        await verify_plaid_webhook(verification_token, raw_body)
    except WebhookVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    try:
        payload = _json.loads(raw_body)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON body"
        ) from exc

    webhook_type: str = payload.get("webhook_type", "")
    webhook_code: str = payload.get("webhook_code", "")
    plaid_item_id: str | None = payload.get("item_id")

    log.info(
        "plaid.webhook.received",
        webhook_type=webhook_type,
        webhook_code=webhook_code,
        plaid_item_id=plaid_item_id,
    )

    if webhook_type == "TRANSACTIONS" and webhook_code in _TRANSACTION_SYNC_CODES:
        if plaid_item_id:
            await _webhook_sync_item(db, plaid_item_id)

    return {"ok": "true"}


async def _webhook_sync_item(db: AsyncSession, plaid_item_id: str) -> None:
    """Find the item by Plaid item ID and trigger an incremental sync."""
    result = await db.execute(select(Item).where(Item.plaid_item_id == plaid_item_id))
    item = result.scalar_one_or_none()
    if item is None:
        log.warning("plaid.webhook.item_not_found", plaid_item_id=plaid_item_id)
        return

    try:
        txn_data, new_cursor = await plaid_service.sync_transactions(
            item.access_token, item.transactions_cursor
        )
    except plaid_service.PlaidNotConfigured as exc:
        log.error("plaid.webhook.sync_failed", plaid_item_id=plaid_item_id, error=str(exc))
        return

    count = await transactions_service.sync_item_transactions(db, str(item.id), txn_data)
    item.transactions_cursor = new_cursor
    db.add(item)

    log.info(
        "plaid.webhook.sync_complete",
        plaid_item_id=plaid_item_id,
        transactions_synced=count,
    )


# --- Internals --------------------------------------------------------------


async def _get_user_or_404(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )
    return user


async def _fetch_institution_metadata(access_token: str) -> tuple[str | None, str | None]:
    """Pull institution_id from the Item, then institution_name from the
    institution. Returns (None, None) if either lookup fails — we don't
    want metadata failures to block the link itself."""
    from app.core.config import get_settings
    from app.services import plaid_mock  # noqa: PLC0415

    try:
        settings = get_settings()
        if settings.plaid_env == "mock":
            # Mock doesn't fetch institution details; return generic ones.
            info = await plaid_mock.get_institution_info("ins_109508")
            return info.institution_id, info.institution_name

        # Real Plaid: fetch institution_id from item, then look it up.
        import asyncio

        from plaid.model.item_get_request import ItemGetRequest
        from app.services.plaid import _get_client  # noqa: PLC0415

        client = _get_client()

        def _item_get() -> Any:
            return client.item_get(ItemGetRequest(access_token=access_token))

        item_resp = await asyncio.to_thread(_item_get)
        institution_id = item_resp["item"].get("institution_id")
        if not institution_id:
            return None, None

        info = await plaid_service.get_institution_info(institution_id)
        return info.institution_id, info.institution_name
    except Exception as e:  # noqa: BLE001
        log.warning("plaid.institution_metadata.failed", error=str(e))
        return None, None
