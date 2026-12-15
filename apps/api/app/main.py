"""FastAPI application entrypoint.

Phase 0 deliberately has almost no business logic — just enough to:
- Prove the app starts.
- Prove the DB connection works (/health/db).
- Prove logging is configured.

Run locally:
    uv run uvicorn app.main:app --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import agent as agent_router
from app.api import budgets as budgets_router
from app.api import goals as goals_router
from app.api import internal as internal_router
from app.api import onboarding as onboarding_router
from app.api import plaid as plaid_router
from app.api import reports as reports_router
from app.api import transactions as transactions_router
from app.api import users as users_router
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import engine

settings = get_settings()
configure_logging(
    level=settings.log_level,
    json_format=settings.app_env != "local",
)
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Run startup + shutdown logic.

    Right now we just log lifecycle events. As the app grows, this is
    where you'd warm caches, verify external service connectivity, etc.
    """
    log.info("app.startup", env=settings.app_env)
    yield
    log.info("app.shutdown")
    await engine.dispose()


app = FastAPI(
    title="raycash API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(users_router.router)
app.include_router(plaid_router.router)
app.include_router(transactions_router.router)
app.include_router(agent_router.router)
# Phase 0 Contract — stubs wired, implementations land in Tracks A/B/E
app.include_router(budgets_router.router)
app.include_router(goals_router.router)
app.include_router(reports_router.router)
app.include_router(onboarding_router.router)
app.include_router(internal_router.router)  # Phase 5 — nudge agent endpoints


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness check — does NOT touch the database.

    Used by deployment platforms (Railway, etc.) to decide whether the
    process is alive. Keep this fast and dependency-free.
    """
    return {"status": "ok"}


@app.get("/health/db")
async def health_db() -> dict[str, str]:
    """Readiness check — actually queries the database.

    Use this to verify the DB connection is working end-to-end. Don't
    point a deployment health check at this; a transient DB blip would
    cycle your pods.
    """
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "ok", "db": "reachable"}
