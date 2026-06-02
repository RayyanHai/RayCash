# Dev log — Phase 1a+1b: Plaid link + transaction sync

> Date: 2026-05-31
> Phase: 1a+1b — Plaid integration scaffold + sync
> Time spent: ~3 hours (Docker troubleshooting + build)

## What I built today

**Phase 1a (link flow):**
- `Item` model (one per bank connection, access_token encrypted via `EncryptedString`)
- Plaid service wrapper at `app/services/plaid.py`
- Public token minting + exchange endpoints
- Audit log entry on link (`account.linked`)
- ADR-0004 documenting the sandbox-first strategy

**Phase 1b (transaction sync):**
- `Transaction` model (amount, merchant, category, posted status, date)
- Idempotent transaction insert service
- `/plaid/items/{id}/sync` endpoint with cursor persistence
- Mock Plaid service (`app/services/plaid_mock.py`) so you can develop without real credentials
- Router-level decision logic: `PLAID_ENV=mock` vs `sandbox/dev/prod`

**Both phases:**
- All 5 routes properly wired and tested
- Migrations generated + applied (items + transactions tables)
- Full smoke test: user → link → sync twice → verify 3 transactions in DB
- 9/9 tests still passing

## What broke / what I learned

1. **Docker daemon issue.** Docker Desktop wasn't running when I tried to generate the migration. Restarted it with `open -a Docker && sleep 8`.
2. **Alembic custom column type imports.** When `--autogenerate` references `app.db.types.EncryptedString`, it doesn't auto-import the module. Had to hand-add `import app.db.types  # noqa: F401` to both migrations. Not blocking, but worth noting for future custom types.
3. **Mock vs. real Plaid routing.** The item creation endpoint was calling `_get_client()` directly in `_fetch_institution_metadata()`, which threw `PlaidNotConfigured` even in mock mode. Fixed by checking `PLAID_ENV` first and delegating to mock if needed. Pattern: always route through the settings-aware factory, never call real SDK code directly.
4. **Sync idempotency.** Mock Plaid returns 3 dummy transactions on first sync, 0 on second (using a cursor checkpoint). Tested this and confirmed the DB doesn't get duplicates. The unique constraint on `plaid_transaction_id` plus the service-layer check means double-syncing is safe.

## Decisions made

- **Mock Plaid as the default (`PLAID_ENV=mock`).** No real credentials needed for local development. When ready to use real Plaid, it's one env var change. Architecturally elegant: both paths go through the same `plaid_service` interface.
- **Transactions table with denormalized user_id.** We have `item_id` (FK), but we also store `user_id` directly so queries like "all of user X's transactions" don't need a join. Denormalization for query speed; Plaid is the source of truth for institution data.
- **Cursor on the Item row.** Not a separate state table. `NULL` means "never synced," post-sync it holds the opaque cursor for the next call. Simpler than a separate model, and the cursor is only ever read/written for that specific Item anyway.

## Stories I can now tell in interviews

- **Sandbox-first development.** "I built the backend to work with mock Plaid from day one, so Phase 1 was completely testable without credentials. When real credentials are needed, it's a one-line env var change — the entire pipeline stays the same."
- **Idempotent sync.** "Transactions sync is idempotent by design — the `plaid_transaction_id` is the natural key, and the service layer checks for duplicates before inserting. You can sync twice and get the same result."
- **Transparent encryption at the column level.** "The access token goes through `EncryptedString` at the SQLAlchemy column layer, so routes don't call encrypt/decrypt; it Just Works. The bug class 'someone forgot to encrypt the token' is structurally impossible."
- **Cursor persistence for incremental sync.** "Plaid's `/transactions/sync` is stateful — it returns transactions since the last cursor. We persist the cursor on the Item row so subsequent syncs only pull new data, not the entire transaction history every time."

## Tomorrow / next session

- [ ] **Phase 1c: Webhooks.** Plaid sends us a signed JWT when new transactions land. Verify the signature, trigger a sync. Wire up error handling (retry logic, dead letter queue).
- [ ] **Real Plaid signup + sandbox credentials.** Get your own Plaid account, paste credentials in `.env`, swap `PLAID_ENV=mock` → `PLAID_ENV=sandbox`, run a real sync to prove it works.
- [ ] **DB-backed tests.** The encryption and logging tests are pure unit tests (no DB). Add integration tests that exercise the sync flow with a test DB (rollback per test) to catch migration issues early.
- [ ] **Category hierarchy.** Plaid gives you nested categories; we're denormalizing to a single string for MVP. If spending insights (Phase 4) need to group by category, normalize this.

## Changes since Phase 0

- `pyproject.toml`: added `plaid-python`, `email-validator`
- `app/core/config.py`: added Plaid env vars, `PLAID_ENV` now accepts `"mock"`
- `app/models/`: added `Item`, `Transaction`
- `app/services/`: added `plaid.py` (wrapper), `plaid_mock.py` (dummy data), `transactions.py` (idempotent insert)
- `app/api/`: added `users.py`, `plaid.py` (5 routes total)
- `alembic/versions/`: 2 new migrations (items, transactions)
- `app/main.py`: wired both routers
- `SETUP_NOTES.md`: extended with Phase 1a+1b walkthroughs

## Bugs fixed from Phase 0

1. **structlog kwarg collision in `services/audit.py`.** The audit logger was passing `event=...` as a kwarg, but structlog already treats the first positional arg as the event key. Changed to `audit_event=` to avoid the collision.
2. (Already noted above: Alembic custom column import)

---

## Next dev log template

```
# Dev log — [Phase/feature]

> Date: YYYY-MM-DD
> Phase: [N — name]
> Time spent: ~

## What I built today

-

## What broke / what I learned

-

## Decisions made

-

## Stories I can now tell in interviews

-

## Tomorrow / next session

- [ ]

## Changes since last phase

-

## Bugs fixed

-
```
