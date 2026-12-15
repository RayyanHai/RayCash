"""Database engine and session management.

Async SQLAlchemy 2.0 pattern:

  engine — connection pool to Postgres, created once at app startup
  AsyncSessionLocal — factory that produces sessions
  get_session — FastAPI dependency that yields a session per request

Usage in a route:

    from fastapi import Depends
    from sqlalchemy.ext.asyncio import AsyncSession
    from app.db.session import get_session

    @router.get("/items")
    async def list_items(db: AsyncSession = Depends(get_session)):
        result = await db.execute(select(Item))
        return result.scalars().all()
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

# Engine: one per app. The pool defaults are fine for local dev.
# `echo=True` would log every SQL statement — useful for learning, noisy for normal use.
engine = create_async_engine(
    str(settings.database_url),
    echo=False,  # flip to True if you want to see SQL while learning
    pool_pre_ping=True,  # check connections are alive before using them
)

# Session factory.
# expire_on_commit=False is the standard async pattern — without it, accessing
# any attribute on an ORM object after commit triggers a refresh, which is
# illegal in async code.
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields a database session.

    The session is committed if the handler succeeds, rolled back if it
    raises, and closed either way. This is the standard pattern.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
