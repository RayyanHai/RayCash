# Setup notes — what I actually learned

`SETUP.md` tells you what to type. This doc tells you *why each thing
exists* and *what went sideways the first time*. Written as I walked
through verification, so it's grounded in real friction, not speculation.

Read this once after you've gotten Phase 0 running. The point is to
build a defensible mental model — the kind that survives a "but why?"
follow-up in an interview.

---

## Docker on macOS — what you're actually running

Docker on macOS is **not running Linux natively**. macOS can't run
Linux containers directly, so Docker Desktop spins up a tiny Linux VM
in the background (Apple Virtualization Framework on M-series Macs)
and the daemon runs inside *that* VM. The `docker` CLI on your Mac
talks over a unix socket to the daemon in the VM.

Consequences:

- File mounts cross a VM boundary → small perf hit, occasional
  permission weirdness.
- Networking has an extra hop, which is why port mapping
  (`5432:5432`) exists: it tells Docker Desktop to forward
  `localhost:5432` on your Mac to port 5432 inside the container.
- `docker ps` failing usually means "the daemon isn't running yet"
  (Docker Desktop not launched, whale icon animating, or VM still
  booting). The CLI being silent is misleading — there's nothing
  wrong with the CLI, the daemon just isn't there to answer.

### The broken-symlink class of bug we hit

When Docker Desktop is installed via DMG, it sometimes creates
symlinks in `/usr/local/bin/` while the DMG is still mounted at
`/Volumes/Docker/`. After you eject the DMG, those symlinks dangle —
they point at a path that doesn't exist. The shell finds the symlink
and follows it into nothing, so you get `command not found` even
though Docker Desktop is fully installed.

What we hit (and may hit again):

- `/usr/local/bin/docker` → broken
- `/usr/local/bin/docker-credential-desktop` → broken
- `/usr/local/bin/docker-credential-osxkeychain` → broken

The credential helpers are needed even for **public image pulls**
because Docker's CLI invokes a credential helper to look up cached
auth before pulling. If `~/.docker/config.json` has
`"credsStore": "desktop"` and the helper isn't on PATH, the pull
fails at credential lookup, *not* at the network.

Fix once and for all:

```bash
sudo ln -sf /Applications/Docker.app/Contents/Resources/bin/* /usr/local/bin/
```

That replaces every broken symlink in one shot. We tried the
"targeted, surgical" approach first; it didn't fully work and we
fell back to the bulk fix. Lesson: when one symlink from a directory
is broken, every symlink from that directory is suspect.

---

## What `docker-compose.yml` actually does

Our compose file declares one service (`db`). When you run
`docker compose up -d`, this happens, in order:

1. Reads `docker-compose.yml` in the current directory.
2. Pulls `postgres:16-alpine` from Docker Hub if not cached
   (`alpine` = minimal Linux base; the image is ~80MB).
3. Creates a Docker **network** (`backend_default`) so containers
   on it can find each other by hostname.
4. Creates a named **volume** (`backend_pgdata`) where Postgres
   stores its data files. The volume lives outside the container,
   so `docker compose down` leaves your data intact.
   `docker compose down -v` deletes the volume — destructive.
5. Starts the container `raycash_db`, mapping host port 5432 →
   container port 5432.
6. On first boot, the Postgres image reads `POSTGRES_USER`,
   `POSTGRES_PASSWORD`, `POSTGRES_DB` env vars and creates the
   user + database.
7. Every 5s, runs the healthcheck (`pg_isready`) inside the
   container. That's why `docker compose ps` can show
   `(healthy)` once Postgres is accepting connections.

Worth knowing: the `-d` (detached) flag is what frees your terminal.
Without it, `docker compose up` attaches to logs and hangs your
prompt. Tail logs explicitly with `docker compose logs -f db`.

---

## `uv` and the Python version dance

We're on macOS with system Python 3.14.2, but `uv sync` quietly
installed everything against **Python 3.13.5**. Why?

`uv` looks at the dependency graph and figures out which Python
versions every package has wheels for. `cryptography 48.0.0`,
`asyncpg 0.31.0`, and `psycopg 3.3.4` are all C-extension packages
that ship precompiled binaries (wheels) per Python version. If a
wheel doesn't exist for 3.14 yet (likely, since 3.14 is brand-new),
`uv` falls back to the newest Python it has wheels for — 3.13 — and
either uses one already on your system or downloads a managed
toolchain.

This is `uv` being smarter than `pip`. `pip` doesn't manage Python
itself — it just resolves packages against whatever Python you've
already activated. If that Python doesn't have wheels for your deps,
`pip` tries to build them from source (which often fails noisily on
C extensions). `uv` instead picks a Python that *does* have wheels.

Files involved:
- `pyproject.toml` — declares deps + `requires-python`.
- `uv.lock` — pins every transitive dep to exact versions. Commit this.
- `.venv/` — the actual installed environment. Don't commit this.

Run anything in the venv with `uv run <cmd>`. That's equivalent to
`source .venv/bin/activate && <cmd>` but doesn't pollute your shell.

---

## `DATABASE_URL` — sync vs async drivers, and why it matters

Our URL:
```
postgresql+asyncpg://app:localdev_password_change_me@localhost:5432/raycash
```

The `+asyncpg` is the part most people gloss over. SQLAlchemy 2.0
supports both sync and async modes, and the driver suffix tells it
which underlying library to use:

| URL prefix | Driver | Mode |
|---|---|---|
| `postgresql://` or `postgresql+psycopg://` | psycopg (sync) | Sync |
| `postgresql+asyncpg://` | asyncpg | Async |

Our app runs async (FastAPI is async-native, all our queries use
`AsyncSession`). But **Alembic is sync** — migrations need to be
transactional and deterministic, and Alembic's stable APIs are sync.

So we have two drivers installed (`asyncpg` *and* `psycopg[binary]`)
and `app/core/config.py` exposes both `database_url` (async) and
`sync_database_url` (sync). `alembic/env.py` calls
`get_settings().sync_database_url` so it uses psycopg, not asyncpg.

Mental model: **one connection string, two consumers.** App = async.
Migrations = sync. They both talk to the same Postgres.

---

## The Fernet key — what it is, what it's not

We generate a 32-byte random key, base64-url-encoded into a 44-char
string. Fernet wraps:

- AES-128 in CBC mode for confidentiality
- HMAC-SHA256 for authentication (so tampering is detected)
- A version byte + IV + timestamp so the format is self-describing

This matters because it's the package most likely to be used
correctly. Direct AES-GCM gives you more flexibility but is famously
easy to misuse (IV reuse is catastrophic). Fernet trades flexibility
for safety — exactly the right call for "encrypt these tokens at
rest" (ADR-0002).

What the key is for: encrypting Plaid access tokens and other
sensitive fields **at rest** in Postgres, transparently via the
`EncryptedString` SQLAlchemy column type.

What it is **not** for: transport security (TLS handles that),
password hashing (use Argon2 / bcrypt — Fernet is reversible by
design, password hashing must not be), or signing JWTs (use
asymmetric crypto for tokens with multiple verifiers).

Three properties that follow from this:

1. **Lose the key, lose the data.** There's no recovery mechanism.
   For local dev: `.env` (gitignored). For prod: secret manager.
2. **Hold the key, decrypt everything.** Treat it like a password —
   never log it, never commit it, never paste it in Slack.
3. **Encrypted columns can't be queried by value.** You can't say
   `WHERE access_token = ?` because the ciphertext differs every
   time (Fernet includes a random IV). For tokens this is fine
   because you fetch them by `item_id`, not by the token itself.

`FERNET_OLD_KEYS` (comma-separated) exists for key rotation: new
encryptions use the primary key, but old ciphertexts can still be
decrypted as long as the old key is in the list. Rotate by adding
the new key as primary, leaving the old one in the rotation list,
re-encrypting all data, then dropping the old key.

---

## Bug we found in the scaffold

`alembic.ini` was missing `prepend_sys_path = .`. Without that,
Alembic loads `env.py` from inside the `alembic/` directory and
doesn't add the project root to `sys.path`. The first import in
`env.py` — `from app.core.config import get_settings` — explodes
with `ModuleNotFoundError: No module named 'app'`.

The fix is one line in the `[alembic]` section:

```ini
prepend_sys_path = .
```

That's the Alembic-idiomatic way to handle it (preferable to
hacking `sys.path.insert(0, ...)` into `env.py` itself, which
hides the dependency from the config file).

This was a real scaffolding bug — the project would have failed
on the first migration generation. Caught it, fixed it, moved on.

---

## What `alembic revision --autogenerate` actually does

1. Loads `env.py`, which imports our settings and `target_metadata`
   (the union of every model registered with `Base.metadata` —
   that's why `app/models/__init__.py` explicitly imports every
   model: so they all register).
2. Connects to the live database using the sync URL.
3. Reflects the current DB schema by querying `pg_catalog`.
4. Diffs the model definitions against the reflected schema.
5. Writes a new file in `alembic/versions/` with `upgrade()` and
   `downgrade()` functions that bridge the diff.

What it's good at: detecting added/dropped tables, columns,
indexes, foreign keys.

What it's bad at:
- **Column renames** — sees them as drop + add, which loses data.
  Fix by editing the generated migration to use `op.alter_column`.
- **Type changes that aren't trivially castable** — emits the
  change but doesn't write the data conversion.
- **Reordering or restructuring** — can't infer intent, just sees
  the diff.

Practical rule: **always read the generated migration before
running it.** Treat autogenerate as a smart first draft, not a
final answer. The line in `SETUP.md` ("Always review autogenerated
migrations") isn't ceremony.

---

## What `alembic upgrade head` does

1. Connects to the DB.
2. Looks for the `alembic_version` table. If it doesn't exist,
   creates it.
3. Reads the current revision from `alembic_version`. (First time:
   none.)
4. Walks the revision graph from current → head, running each
   pending migration's `upgrade()` function inside a transaction.
5. After each one, updates `alembic_version` to that revision's ID.

`head` means "the latest." You can also target a specific revision
(`alembic upgrade 430434fcee53`) or move incrementally
(`alembic upgrade +1`). Roll back the most recent migration with
`alembic downgrade -1`.

After our first run, `\dt` shows three tables: `users`,
`audit_log`, and `alembic_version`. That last one is Alembic's
own bookkeeping; never touch it manually.

---

## Interview-ready talking points (Phase 0)

These are short answers grounded in the code you actually wrote.

- **"Why Fernet over pgcrypto?"** Application-layer encryption keeps
  the key outside the DB trust boundary; pgcrypto requires the key
  to pass through the database (in queries, prepared-statement
  caches, sometimes logs). If the DB is compromised — or just
  backed up — pgcrypto-encrypted data is decryptable with what
  the attacker now has. Fernet keys live in the env / secret
  manager, never near the DB.

- **"Why a custom column type for encryption instead of
  `encrypt()` / `decrypt()` calls?"** Because eventually someone
  forgets, and the bug is silent (plaintext lands in Postgres).
  A `TypeDecorator` makes encryption the default and decryption
  automatic at the ORM boundary — there's no path that touches
  the column without going through the codec.

- **"Why two Postgres drivers in `pyproject.toml`?"** App is async
  (asyncpg), Alembic is sync (psycopg). Same Postgres, two
  consumers. The URL switches via `app/core/config.py`.

- **"Why import all models in `app/models/__init__.py`?"** Alembic's
  autogenerate compares `Base.metadata` to the live DB. Only models
  that have been imported are registered with `Base.metadata`.
  Explicit imports in `__init__.py` make sure autogenerate sees
  every model, not just the ones that happened to be imported by
  the running code.

- **"Why structlog over the standard library?"** Event-name-first
  idiom (`log.info("user.created", user_id=...)`) makes logs
  queryable in aggregation tools. `f"Created user {user_id}"` looks
  fine in dev but becomes unparseable in a log aggregator. Plus
  structlog supports a custom processor for sensitive-field
  redaction (ADR-0003).

- **"What's the threat model for losing the Fernet key?"** Total
  loss of encrypted data. There is no recovery. Mitigation: key
  is in env / secret manager, never in source control or logs;
  `FERNET_OLD_KEYS` supports rotation without re-encrypting
  everything at once.

- **"How does the audit log avoid logging the secret?"** Convention
  in `app/services/audit.py` — the helper signature takes
  structured metadata, not free-form payloads; documented policy
  in `app/models/audit.py` not to put secrets in the `metadata`
  JSON field. Belt-and-suspenders: structlog redaction processor
  catches accidental leaks into application logs (separate
  from the audit log).

---

## Quick reference — what each command did and produced

| Step | Command | Side effect |
|---|---|---|
| 1 | `docker compose up -d` | Postgres 16 container running, port 5432 mapped, `pgdata` volume created |
| 2 | `uv sync` | `.venv/` with Python 3.13.5 + all deps, `uv.lock` written |
| 3 | `cp .env.example .env` + key gen | `.env` with a real Fernet key |
| 4 | `alembic revision --autogenerate` | First migration file in `alembic/versions/` |
| 4 | `alembic upgrade head` | `users`, `audit_log`, `alembic_version` tables in Postgres |
| 5 | `uvicorn app.main:app` | FastAPI app listening on 8000, `/health` and `/health/db` returning 200 |
| 7 | `pytest` | 9/9 tests passing in 0.11s |

---

---

# Phase 1a — Plaid link + encrypted token storage

What's here:

- New table: `items` (one row per linked bank connection).
- New service module: `app/services/plaid.py` (wraps the Plaid SDK).
- New routes: `/users`, `/plaid/sandbox/public-token`, `/plaid/items`.
- ADR-0004 in `docs/decisions/` documenting the integration strategy.

What you need to actually run the link flow end-to-end:

- A Plaid developer account at https://dashboard.plaid.com (free).
- `PLAID_CLIENT_ID` and `PLAID_SECRET` (Sandbox secret) pasted into `.env`.

Until those are set, the link endpoints return 503 with a clear
"PLAID_CLIENT_ID and PLAID_SECRET must be set" message. Everything
else (user creation, listing, the encryption layer, the migration)
works without them.

---

## Why two endpoints for "link"?

In production, Plaid Link runs in the browser and returns a
short-lived `public_token` to the frontend, which then hits *your*
backend to exchange it for an `access_token`. There is no Phase 2
frontend yet, so we use Plaid's sandbox-only endpoint
`/sandbox/public_token/create` to mint a `public_token` directly
from the backend. That's the first endpoint.

The second endpoint is the production-shaped one: take a
`public_token`, exchange it via `/item/public_token/exchange`, fetch
institution metadata, store the encrypted `access_token`, and write
an audit entry — all in one transaction.

When Phase 2 lands, the *only* thing that changes is step one. The
frontend mints the `public_token` via Plaid Link instead of the
sandbox endpoint. Everything downstream is identical.

This is why ADR-0004 exists. It documents why we chose
backend-first over frontend-first, and why we use the official
Plaid SDK (sync, wrapped in `asyncio.to_thread`) instead of raw
`httpx` calls.

---

## The sync-SDK-in-async-app dance

The official `plaid-python` SDK is synchronous — it uses blocking
HTTP calls under the hood. Our app is async (FastAPI + async
SQLAlchemy). If we called the SDK directly from an async route,
the blocking call would freeze the event loop and every other
in-flight request would stall behind it.

The fix is `asyncio.to_thread(...)`. It runs the blocking function
on a worker thread (Python's default thread pool executor) and
gives back an awaitable. The event loop stays unblocked; the
blocking call still blocks, but on a thread that nobody else
cares about.

You'll see this pattern in `app/services/plaid.py`:

```python
def _call() -> Any:
    return client.sandbox_public_token_create(request)

response = await asyncio.to_thread(_call)
```

`_call` is a sync closure over the SDK call. `asyncio.to_thread`
schedules it on the executor and yields control back to the loop
until it returns.

**Why wrap at the service boundary instead of in routes?** So
route code stays clean and so the pattern is enforced in one
place. If Plaid ever ships a real async client, we swap the
service implementation and nothing in `app/api/` changes.

---

## What goes through `EncryptedString`, and the proof

Look at `app/models/item.py`:

```python
access_token: Mapped[str] = mapped_column(EncryptedString(500), nullable=False)
```

That single column declaration is the entire encryption story
for Plaid tokens. The route code does:

```python
item = Item(..., access_token=exchange.access_token)
db.add(item)
```

No `encrypt(...)` call anywhere. The `TypeDecorator` from
`app/db/types.py` runs on the way into the DB (`process_bind_param`
encrypts) and on the way out (`process_result_value` decrypts).

**How to prove it's actually working:** after running the
end-to-end link flow with real Plaid creds, connect to Postgres
and look at the raw column value:

```bash
docker exec raycash_db psql -U app -d raycash \
  -c "SELECT plaid_item_id, length(access_token), substring(access_token, 1, 30) AS prefix FROM items;"
```

You'll see ciphertext (Fernet tokens start with `gAAAAA...`),
not the Plaid `access-sandbox-...` you expect. That's the point.
The application sees plaintext, the database sees ciphertext.

---

## Bugs we found and fixed in this session

Two real Phase 0 issues only surfaced when we exercised the audit
+ migration code paths in Phase 1a. Both fixed:

1. **`app/services/audit.py` — structlog kwarg collision.** The
   audit logger was passing `event=...` as a kwarg, but structlog
   already treats the first positional argument as the `event`
   key in the log dict. Result: `TypeError: meth() got multiple
   values for argument 'event'` every time you tried to write an
   audit entry. Fixed by renaming the kwarg to `audit_event=`.
   This is the kind of bug a unit test could have caught if Phase
   0 tested the audit code path (Phase 0 only tested the redaction
   processor, not the audit service). Worth adding when we set up
   DB-backed tests.

2. **Alembic autogenerate doesn't auto-import custom column
   types.** When the generated migration referenced
   `app.db.types.EncryptedString(...)`, it didn't add an
   `import app.db.types` at the top of the migration. The
   migration crashed at runtime with `NameError`. Fix is a
   one-line `import app.db.types  # noqa: F401` in the
   migration file — already added to the
   `20260525_..._add_plaid_items_table.py` migration.

   **Going forward:** every time `--autogenerate` produces a
   migration that touches an encrypted column, you have to
   manually add this import. There's a way to fix this once and
   for all via `render_item` in `alembic/env.py`, but that's
   YAGNI until we have a few more custom column types.

---

## Walking the link flow end-to-end (once Plaid creds are set)

Assumes the app is running (`uv run uvicorn app.main:app --reload`).

```bash
# 1. Create a user.
curl -s -X POST http://127.0.0.1:8000/users \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","display_name":"You"}'
# → returns {"id":"<uuid>", "email":..., "display_name":...}
USER_ID=<paste the uuid>

# 2. Mint a sandbox public_token (sandbox env only).
curl -s -X POST http://127.0.0.1:8000/plaid/sandbox/public-token \
  -H "Content-Type: application/json" \
  -d '{}'
# → returns {"public_token":"public-sandbox-..."}
PUBLIC_TOKEN=<paste it>

# 3. Exchange + persist.
curl -s -X POST http://127.0.0.1:8000/plaid/items \
  -H "Content-Type: application/json" \
  -d "{\"public_token\":\"$PUBLIC_TOKEN\",\"user_id\":\"$USER_ID\"}"
# → returns {"id":..., "user_id":..., "plaid_item_id":"...", "institution_id":"ins_109508", "institution_name":"First Platypus Bank"}

# 4. Prove the token is encrypted in Postgres.
docker exec raycash_db psql -U app -d raycash \
  -c "SELECT plaid_item_id, substring(access_token, 1, 20) AS ciphertext_prefix FROM items;"
# → ciphertext_prefix starts with gAAAAA..., NOT access-sandbox-...

# 5. Prove the audit log captured the link.
docker exec raycash_db psql -U app -d raycash \
  -c "SELECT event, metadata FROM audit_log WHERE event = 'account.linked';"
# → one row, event = account.linked, metadata = {"institution_name":..., ...}
```

If step 2 fails with 503 ("PLAID_CLIENT_ID and PLAID_SECRET
must be set"), your `.env` is missing credentials — go to
https://dashboard.plaid.com → Team Settings → Keys.

If step 3 fails with 503 from inside the exchange call, the
credentials are wrong (most likely using the Development or
Production secret instead of Sandbox).

---

## Interview-ready talking points (Phase 1a)

- **"How does an `access_token` end up encrypted in the DB?"** —
  Custom `EncryptedString` SQLAlchemy `TypeDecorator`. Encryption
  happens at the column boundary; routes don't call `encrypt()`.
  The bug class "someone forgot to encrypt this" is structurally
  impossible because there's no other code path to the column.

- **"Why one Item table instead of separate Item + Institution
  tables?"** — Premature normalization. Institutions are
  read-mostly metadata from Plaid; we denormalize
  `institution_name` onto the Item row. Cost is small, benefit
  is significant — institution lookups are zero-join. Plaid is
  the source of truth either way, so a separate cache buys us
  nothing right now. (See ADR-0004.)

- **"Why the official Plaid SDK if it's sync and your app is
  async?"** — Cost of `asyncio.to_thread` wrapping is one
  closure per call site, all confined to `app/services/plaid.py`.
  Cost of rolling our own httpx-based client: re-implementing
  endpoint routing, request validation, retries, env URL
  switching. The trade favors the SDK; the async-ness gets
  recovered with one stdlib primitive.

- **"What happens to the audit log if the Plaid token exchange
  fails mid-flight?"** — Nothing is persisted. The Item insert
  and the audit write share a single AsyncSession that's
  committed on success and rolled back on any exception (see
  `get_session()` in `app/db/session.py`). Either both land or
  neither does.

- **"What's the link flow's failure mode if the institution
  metadata fetch fails?"** — We swallow it. `_fetch_institution_metadata`
  in `app/api/plaid.py` returns `(None, None)` and logs a
  warning. Rationale: we'd rather link an Item with NULL
  institution name than block the link on a metadata call that's
  not load-bearing. The columns are nullable for exactly this
  reason. Documented in ADR-0004.

---

---

# Phase 1b — Transaction sync with cursor persistence

What's here:

- New table: `transactions` (line items from linked bank accounts).
- New service module: `app/services/transactions.py` (idempotent insert).
- New service: `sync_transactions()` in plaid.py (delegates to real or mock Plaid).
- New endpoint: `POST /plaid/items/{item_id}/sync`.
- Mock Plaid service: `app/services/plaid_mock.py` (returns dummy transactions).
- Updated `PLAID_ENV`: now accepts `"mock"` as the default for local dev.

The architecture routes ALL Plaid calls through a factory so the app is
environment-agnostic: set `PLAID_ENV=mock` for dummy data (local dev, no
creds needed), or `PLAID_ENV=sandbox` (real Plaid account required).

## Sync flow

1. Call `POST /plaid/items/{item_id}/sync` (no body).
2. Route looks up the Item, gets `access_token` (transparently decrypted)
   and `transactions_cursor`.
3. Calls `plaid_service.sync_transactions(access_token, cursor)`.
4. Service checks the environment and routes:
   - `PLAID_ENV=mock` → `plaid_mock.sync_transactions()` → dummy data
   - `PLAID_ENV=sandbox/development/production` → real Plaid API call
5. Response has `added` (new transactions), `modified` (updates to pending),
   `removed` (deleted transactions). We only process `added` for Phase 1b.
6. Each transaction in the response gets inserted via the idempotent service
   (`services/transactions.py`), which checks by `plaid_transaction_id` to
   avoid duplicates.
7. Item row's `transactions_cursor` gets updated to the new cursor from Plaid.
8. Returns `{"transactions_synced": N, "new_cursor": "..."}`.

Idempotency is built in: you can call sync twice with the same cursor and get
no new transactions the second time. This is how Plaid's sync works — the
cursor is an opaque checkpoint. Every call advances it if there are new txns.

## Walking it end-to-end (with mock Plaid)

Assumes `PLAID_ENV=mock` in `.env` and the app is running.

```bash
# 1. Create user.
curl -X POST http://127.0.0.1:8000/users \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","display_name":"User"}'
# → {"id":"<uuid>", ...}
USER_ID=<uuid>

# 2. Mint public token (mock sandbox endpoint).
curl -X POST http://127.0.0.1:8000/plaid/sandbox/public-token \
  -H "Content-Type: application/json" -d '{}'
# → {"public_token":"public-sandbox-mock-abc123def456"}
PUBLIC_TOKEN=public-sandbox-mock-abc123def456

# 3. Exchange + persist item (with encrypted token + audit entry).
curl -X POST http://127.0.0.1:8000/plaid/items \
  -H "Content-Type: application/json" \
  -d "{\"public_token\":\"$PUBLIC_TOKEN\",\"user_id\":\"$USER_ID\"}"
# → {"id":"<item_uuid>", "plaid_item_id":"item-mock-abc", ...}
ITEM_ID=<item_uuid>

# 4. Sync transactions.
curl -X POST http://127.0.0.1:8000/plaid/items/$ITEM_ID/sync
# → {"transactions_synced":3, "new_cursor":"mock-cursor-v1"}

# 5. Sync again (no new transactions).
curl -X POST http://127.0.0.1:8000/plaid/items/$ITEM_ID/sync
# → {"transactions_synced":0, "new_cursor":"mock-cursor-v1"}

# 6. Verify transactions in DB.
docker exec raycash_db psql -U app -d raycash \
  -c "SELECT merchant_name, amount, posted, date FROM transactions ORDER BY date DESC;"
# → 3 rows: Whole Foods, GitHub, McDonald's
```

## Mock Plaid service

`app/services/plaid_mock.py` implements the same async interface as the real
Plaid service. When `PLAID_ENV=mock`:

- `create_sandbox_public_token()` → always returns `public-sandbox-mock-abc123def456`
- `exchange_public_token()` → always returns `access-sandbox-mock-xyz789` + `item-mock-abc`
- `get_institution_info()` → returns "First Platypus Bank (Mock)"
- `sync_transactions()` → returns 3 dummy transactions on first call, 0 on subsequent calls (using a mock cursor to track state)

This lets you exercise the entire pipeline without real Plaid credentials. The
mock transactions include a pending one (McDonald's, `posted=false`) to test
both states.

## Switching to real Plaid

When you have sandbox credentials from https://dashboard.plaid.com:

1. Set `PLAID_ENV=sandbox` (not `mock`).
2. Fill in `PLAID_CLIENT_ID` and `PLAID_SECRET` from Team Settings → Keys.
3. Restart the app.
4. Mint a public token via the Plaid Link frontend (Phase 2 will handle this).
   For now, use the `/sandbox/public-token` endpoint with `PLAID_ENV=sandbox`,
   which works against real Plaid's sandbox environment.

Everything else is identical — the sync flow, the encryption, the audit log.

## Known behaviors

- Transactions sync only processes `added`. Plaid also returns `modified`
  (updates to pending transactions) and `removed` (deleted transactions). These
  will land in Phase 1c alongside webhook support.
- The mock service's cursor is just a string (`mock-cursor-v1`). Real Plaid's
  cursor is opaque and much longer — we don't interpret it, just pass it back.
- If sync fails (Plaid API error), the exception bubbles up as HTTP 503 (or
  whatever `plaid_service.sync_transactions()` raises). The transaction
  insert is rolled back because it's all in one AsyncSession transaction.

---

## Things to add in later phases

When Phase 1c (webhooks) lands, this doc should grow sections on:

- How `/transactions/sync` cursors work and why we persist the
  cursor on the Item row.
- The `added` / `modified` / `removed` arrays and how each maps
  to ORM operations.
- Idempotency at the transaction layer (Plaid's `transaction_id`
  is the natural key).
- Setting up a DB-backed test fixture (rolling back per test).

When Phase 1c (webhook) lands:

- Plaid's JWT signing on webhook payloads and how the signature
  verification works.
- Why the webhook just triggers a sync rather than mutating data
  directly.

When Phase 3 (agent) lands:

- How tool-use loops work in the Anthropic SDK.
- Why each tool is a SQL query, not a fuzzy summarization.
- How tool call logs get audited.
