"""SQLAlchemy declarative base + a mixin for common columns.

Every model in the app inherits from `Base`. The `TimestampMixin` adds
`created_at` and `updated_at` so we don't repeat them on every model.
"""

from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for all models."""


class TimestampMixin:
    """Adds created_at and updated_at columns.

    Postgres handles both via server-side defaults / triggers so we don't
    have to remember to set them in application code.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
