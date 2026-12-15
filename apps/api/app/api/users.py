"""User endpoints.

Minimal user management for single-user MVP. No auth yet — anyone who can
reach the API can create or list users. That's intentional for Phase 1
(personal tool, single deployment target). Auth lands when the frontend
does in Phase 2.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.user import User
from app.services.audit import record_audit_event

router = APIRouter(prefix="/users", tags=["users"])


class UserCreate(BaseModel):
    email: EmailStr
    display_name: str | None = Field(default=None, max_length=100)


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    display_name: str | None


@router.post("", response_model=UserOut, status_code=status.HTTP_200_OK)
async def create_or_get_user(
    payload: UserCreate,
    db: AsyncSession = Depends(get_session),
) -> UserOut:
    """Upsert: return existing user if email matches, create if new.

    Idempotent so the login page can call this repeatedly without 409s.
    Status is always 200 — callers don't need to distinguish create vs. fetch.
    """
    existing = await db.execute(select(User).where(User.email == payload.email))
    user = existing.scalar_one_or_none()
    if user is not None:
        return UserOut(id=user.id, email=user.email, display_name=user.display_name)

    user = User(email=payload.email, display_name=payload.display_name)
    db.add(user)
    await db.flush()
    await record_audit_event(db, event="user.created", user_id=user.id)
    return UserOut(id=user.id, email=user.email, display_name=user.display_name)


@router.get("", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_session)) -> list[UserOut]:
    result = await db.execute(select(User).order_by(User.created_at))
    users = result.scalars().all()
    return [
        UserOut(id=u.id, email=u.email, display_name=u.display_name) for u in users
    ]
