"""User model.

For now there's exactly one user (me), but the model exists so:
- Foreign keys to user_id can be added to every other table from day one,
  avoiding a painful "now make it multi-user" migration later.
- Alembic has a real model to generate an initial migration for, which
  proves the migration tooling works.
"""

import uuid

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(100))

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email}>"
