# Backend

FastAPI + Postgres backend for raycash.

This README is for me, the developer. The user-facing project README lives at the repo root.

## Layout

```
apps/api/
├── alembic/             # database migrations
│   ├── env.py
│   ├── script.py.mako
│   └── versions/        # individual migration files
├── alembic.ini          # alembic config
├── app/
│   ├── api/             # FastAPI routers (empty in Phase 0)
│   ├── core/            # cross-cutting concerns: config, logging, encryption
│   ├── db/              # SQLAlchemy base, session, custom column types
│   ├── models/          # ORM models
│   ├── services/        # business logic (audit log helper, etc.)
│   └── main.py          # FastAPI app entrypoint
├── tests/
├── docker-compose.yml   # local Postgres
├── pyproject.toml       # dependencies + tool config
└── .env.example
```

## Quick start

See [SETUP.md](./SETUP.md) for the full walkthrough including Docker, uv, and Alembic.

The short version:

```bash
# 1. Start Postgres
docker compose up -d

# 2. Install deps
uv sync

# 3. Set up env
cp .env.example .env
# generate a Fernet key:
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# paste it into .env as FERNET_KEY

# 4. Run migrations
uv run alembic upgrade head

# 5. Run the app
uv run uvicorn app.main:app --reload

# 6. Verify
curl http://localhost:8000/health
curl http://localhost:8000/health/db
```

## Running tests

```bash
uv run pytest
```

The encryption tests are the headline tests — they prove the security layer works.

## Common commands

```bash
# Format + lint
uv run ruff check --fix .
uv run ruff format .

# Generate a new migration after changing a model
uv run alembic revision --autogenerate -m "add transactions table"

# Apply migrations
uv run alembic upgrade head

# Roll back one migration
uv run alembic downgrade -1

# Show current migration
uv run alembic current
```

## What's in Phase 0

- Project structure + tooling (uv, ruff, pre-commit)
- Type-safe settings via pydantic-settings
- Postgres via Docker Compose
- Async SQLAlchemy 2.0 with session management
- Alembic migrations
- Field-level encryption (Fernet) with key rotation
- Custom `EncryptedString` SQLAlchemy column type
- Structured logging (structlog) with sensitive-field redaction
- Audit log model + service
- Health endpoints (`/health`, `/health/db`)
- Encryption + logging tests
- Pre-commit hooks (ruff, detect-secrets)

## What's NOT in Phase 0

- Plaid integration (Phase 1)
- Frontend (Phase 2)
- The AI agent (Phase 3)
- Forecasts, alerts (Phase 4)
- Deployment + CI
