# Dev log — Phase 1c: Plaid webhooks

> Date: 2026-05-31
> Phase: 1c — Plaid webhook ingestion + signature verification
> Time spent: ~1 hour

## What I built

- `app/services/webhook_verifier.py` — Plaid webhook JWT verification
  - Decodes JWT header (unverified) to get `kid`
  - Fetches the matching ES256 public key from Plaid's `/webhook_verification_key/get`
  - Verifies JWT signature with PyJWT + `cryptography` (already in deps)
  - Checks `iat` freshness (5-minute replay window, Plaid's stated policy)
  - Verifies `request_body_sha256` matches SHA-256 of raw request bytes
  - In mock mode: no-op — any body passes, no Plaid API call needed
- `POST /plaid/webhook` endpoint
  - Reads raw bytes before Pydantic parses (required for body hash check)
  - Verifies signature, parses, dispatches
  - `TRANSACTIONS` + `{SYNC_UPDATES_AVAILABLE, DEFAULT_UPDATE, INITIAL_UPDATE}` → trigger `_webhook_sync_item`
  - All other types: log + 200 (Plaid retries on non-2xx, so always ack)
  - Item not found: log warning + 200 (soft fail, don't block other webhooks)
- 7 new tests (16 total, 16 passing)
  - Verifier unit tests: mock mode no-op, missing token, malformed JWT
  - Endpoint tests: unknown type, item not found, invalid JSON, DEFAULT_UPDATE code

## What broke / what I learned

1. **Raw body before Pydantic.** FastAPI parses the request body into a Pydantic model automatically, but webhook verification needs the *raw bytes* to compute the SHA-256 hash. Solution: accept `Request` directly as a parameter, call `await request.body()`, then manually `json.loads` the body. If you let Pydantic parse it, you get a dict — and re-serializing a dict doesn't guarantee the same bytes as the original (key ordering, whitespace).

2. **PyJWT + cryptography for ES256.** Plaid uses ECDSA P-256 (ES256), not HMAC. PyJWT supports this via the `cryptography` library. The `cryptography` package was already in deps (for Fernet), so we just needed `PyJWT`.

3. **Plaid JWTs have no `exp`.** PyJWT's `decode()` verifies `exp` by default — it raises if there's no expiration claim. Had to pass `options={"verify_exp": False}` to disable. Freshness is enforced manually via the `iat` check instead.

4. **Always return 200.** Plaid retries webhooks on non-2xx responses. Returning a 500 for a transient error (e.g., DB hiccup on a sync) would cause infinite retries. Pattern: verify → parse → dispatch (soft fail) → always 200. Only return 4xx for bad requests (malformed body, invalid signature).

## Decisions made

- **Sync codes handled: SYNC_UPDATES_AVAILABLE + DEFAULT_UPDATE + INITIAL_UPDATE.** Plaid is migrating from the older `DEFAULT_UPDATE` / `INITIAL_UPDATE` codes to `SYNC_UPDATES_AVAILABLE`. Handling all three costs nothing and ensures we work with both old and new webhook configurations.
- **No retry / DLQ for Phase 1c.** If a webhook-triggered sync fails (e.g., Plaid is down), we log the error and return 200. Plaid's retry behavior is on their side. Adding our own DLQ (e.g., a failed_syncs table) is backlog.
- **Soft fail on item-not-found.** A webhook for an unknown item_id (e.g., item was deleted) returns 200 + warning log. Hard-failing would cause Plaid to retry indefinitely.

## Stories I can tell in interviews

- **Webhook signature verification from scratch.** "Plaid sends a short-lived ES256 JWT in the header. We verify it by fetching the public key from Plaid's key endpoint, checking the signature, validating the issued-at timestamp, and comparing a SHA-256 hash of the raw request body. That last step is the key one — it proves the body wasn't tampered with in transit."
- **Raw body vs. parsed body.** "You can't verify a body hash after a framework has parsed the request — re-serializing a dict doesn't reproduce the original bytes. We accept FastAPI's `Request` object directly, read raw bytes, verify, then parse ourselves."
- **Idempotent webhook dispatch.** "The sync triggered by a webhook is the same idempotent sync as the manual endpoint. If Plaid fires the same webhook twice, we just call sync twice and get the same result — the unique constraint on plaid_transaction_id prevents duplicates either way."

## Smoke test results

```
POST /plaid/webhook {"webhook_type":"ITEM","webhook_code":"ERROR"}
→ 200 {"ok":"true"}  (unknown type, ignored)

POST /plaid/webhook {"webhook_type":"TRANSACTIONS","webhook_code":"SYNC_UPDATES_AVAILABLE","item_id":"item-does-not-exist"}
→ 200 {"ok":"true"}  (item not found, warning logged)

POST /plaid/webhook {"webhook_type":"TRANSACTIONS","webhook_code":"SYNC_UPDATES_AVAILABLE","item_id":"item-mock-abc"}
→ 200 {"ok":"true"}
   plaid.webhook.sync_complete  plaid_item_id=item-mock-abc  transactions_synced=0

POST /plaid/webhook (not valid json)
→ 400 {"detail":"Invalid JSON body"}
```

## Tomorrow / next session

- [ ] **Real Plaid credentials.** Get sandbox creds from dashboard.plaid.com, swap `PLAID_ENV=mock → sandbox`, test the actual webhook flow with ngrok (need a public URL for Plaid to POST to).
- [ ] **Retry / DLQ.** If a webhook-triggered sync fails, log to a `failed_syncs` table so it can be replayed. Prevents silent data gaps.
- [ ] **Phase 2: Next.js frontend.** Plaid Link UI, transaction list, auth.
- [ ] **DB-backed integration tests.** Phase 1 tests are all unit/mock. Add an integration test that exercises the full sync flow against a real test DB.

## Changes since Phase 1b

- `pyproject.toml`: added `pyjwt>=2.9.0`
- `app/services/webhook_verifier.py`: new — ES256 JWT verification
- `app/api/plaid.py`: added `POST /plaid/webhook`, `_webhook_sync_item` helper
- `tests/test_webhooks.py`: 7 new tests
- `tests/conftest.py`: added `PLAID_ENV=mock` default

## Test count

| Phase | Tests |
|-------|-------|
| 0     | 9     |
| 1c    | +7    |
| **Total** | **16** |
