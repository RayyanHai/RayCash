# ADR-0004: Plaid integration strategy

**Status:** Accepted
**Date:** 2026-05-25

## Context

Phase 1 connects raycash to real bank accounts via Plaid. Three sub-questions
have to be answered before any code goes in:

1. **Where does the Plaid Link flow live** — frontend (Plaid Link JS SDK in a
   browser) or backend (Plaid sandbox-only endpoints that mint a public_token
   without a UI)?
2. **What's the data shape** — what tables and what gets encrypted?
3. **What's the ingestion mechanism** — `/transactions/sync` with a cursor,
   webhooks, or both?

The constraint shaping these answers is that there's no frontend yet (Phase 2),
and I want Phase 1 to be exerciseable end-to-end via `curl` against the
backend so we can prove the security and data layer work *before* the UI
matters.

## Decision

1. **Backend-first integration via Plaid Sandbox.** Use Plaid's
   `/sandbox/public_token/create` endpoint to mint sandbox public_tokens
   directly from the backend, then exchange them for access_tokens via
   `/item/public_token/exchange`. This means Phase 1 needs no frontend.
   When Phase 2 lands, the real Plaid Link flow replaces only the
   public_token minting step; everything downstream is unchanged.
2. **One `Item` table** (Plaid's term for a single bank connection). Holds:
   `plaid_item_id` (string, unique), `access_token` (encrypted via
   `EncryptedString`), `institution_id`, `institution_name`,
   `transactions_cursor` (nullable string, populated by sync), `user_id`
   (FK to `users`). `Account` and `Transaction` tables are deferred to
   Phase 1b.
3. **Use the official `plaid-python` SDK** (sync), wrapped in
   `asyncio.to_thread()` calls at our service-layer boundary. The SDK is
   sync because Plaid hasn't shipped a stable async client; wrapping in a
   thread executor is the standard pattern and the Plaid call volume is
   too low for it to bottleneck.
4. **`/transactions/sync` with persisted cursor is the primary ingestion
   path.** Webhooks (Phase 1c) are the *trigger* — they cause us to call
   sync — not a parallel data path. This keeps a single code path
   responsible for turning Plaid responses into rows.

## Alternatives considered

- **Frontend-first integration (Plaid Link JS in a Next.js app).** This is
  the production path and the one we'll move to in Phase 2. Doing it now
  would mean building the frontend before the backend's data and security
  layers are exercised — work in the wrong order. Plaid Sandbox supports
  backend-only token creation specifically so dev work isn't blocked on UI.
- **Direct HTTP calls to Plaid via `httpx`.** Less dependency surface and
  natively async, but I'd be re-implementing what the SDK already does:
  endpoint routing, request/response model validation, retry semantics,
  environment URL switching. The cost of using the SDK (a sync→async
  bridge) is smaller than the cost of hand-rolling that machinery, and
  the SDK's typed models surface API changes at update time rather than
  at runtime.
- **Two tables: `Item` for the connection + `Institution` as a separate
  reference table.** Cleaner relationally, but premature — institutions
  are read-mostly metadata that Plaid is the source of truth for, and
  there's no near-term feature that benefits from a separate table.
  Denormalizing into `Item.institution_id` and `Item.institution_name`
  is the right call until the data model needs more.
- **Storing Plaid responses verbatim as JSON (`item_data JSONB`) instead
  of mapping to columns.** Flexible, but loses the type safety and
  encryption-at-the-column-level that's the whole story of this project.
  Specific fields (`access_token` in particular) need typed columns so
  the `EncryptedString` decorator applies; the rest are typed for the
  same reason every other table is.
- **Pulling via `/transactions/get` (cursor-less) on a schedule.** Plaid
  has explicitly deprecated this for `/transactions/sync` because it
  doesn't handle pending → posted transitions cleanly. `/transactions/sync`
  gives you `added`, `modified`, `removed` arrays per call so the local
  copy stays consistent. Cursor lives on the `Item` row.

## Consequences

- **Sync SDK in an async app** means every Plaid call must be wrapped in
  `asyncio.to_thread(...)`. Documented at the service boundary so callers
  don't have to think about it. If Plaid ships a stable async client
  later, swapping is a localized change.
- **Sandbox-only endpoints** (`/sandbox/public_token/create`) won't work
  in `development` or `production` Plaid environments. The link flow
  must therefore be controlled by `settings.plaid_env` — sandbox-only
  endpoints raise if called in any other env. Production-replacement
  for that step is Plaid Link in the frontend (Phase 2).
- **Cursor on the `Item` row** means the sync state is part of the
  primary record. `NULL` cursor = never synced. After the first call,
  cursor holds the opaque string Plaid returns. Don't try to interpret
  it — it's an implementation detail of Plaid's pagination.
- **`access_token` goes through `EncryptedString(500)`.** Fernet
  ciphertext for a typical Plaid `access-sandbox-...` value is ~150
  characters; 500 is generous headroom. Audit log entry `account.linked`
  is written in the same transaction as the Item insert (atomicity:
  either both land or neither does).
- **`/transactions/sync` is unimplemented in Phase 1a.** Phase 1a stops
  at "the access_token is encrypted in Postgres and the audit log
  recorded the link." Phase 1b builds out the sync. This means
  `transactions_cursor` is always NULL after Phase 1a — that's expected.

## Notes

- Plaid Sandbox credentials get created at https://dashboard.plaid.com
  (free tier). The credentials needed in `.env`:
  - `PLAID_CLIENT_ID`
  - `PLAID_SECRET` (the Sandbox secret, not Development or Production)
  - `PLAID_ENV=sandbox`
- The Sandbox `institution_id` to use for testing is `ins_109508`
  ("First Platypus Bank"). Sandbox usernames: `user_good` / `pass_good`
  reproduce the standard happy path. Other usernames simulate specific
  error conditions — useful for testing error handling later.
- The audit event `account.linked` is already in `KNOWN_EVENTS`
  (services/audit.py); no allowlist change needed.
