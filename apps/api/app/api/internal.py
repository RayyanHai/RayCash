"""Internal endpoints — consumed by the weekly nudge agent, not the frontend.

These routes are NOT authenticated via user sessions (the nudge agent runs
server-side). In production, protect them with a shared secret header or
network-level access control (e.g. only callable from the same VNet as the
Azure Function).

ENDPOINTS
---------
GET  /internal/nudge-eligible-users
    Returns users whose Profile.nudge_aggressiveness != "off", with their
    email address. Called by the nudge agent to build its work list.

POST /internal/nudge-log
    Persists one NudgeLog row. Called by the nudge agent after each send.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.nudge_log import NudgeLog
from app.models.profile import UserProfile
from app.models.user import User

router = APIRouter(prefix="/internal", tags=["internal"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class EligibleUser(BaseModel):
    user_id: uuid.UUID
    email: str
    nudge_aggressiveness: str


class NudgeLogCreate(BaseModel):
    user_id: uuid.UUID
    period: str                      # YYYY-MM
    numbers_snapshot: dict[str, Any]
    narrative: str
    risk_flags: list[str]
    email_sent_to: str | None = None


class NudgeLogOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    period: str
    generated_at: datetime
    email_sent_to: str | None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/nudge-eligible-users", response_model=list[EligibleUser])
async def nudge_eligible_users(
    db: AsyncSession = Depends(get_session),
) -> list[EligibleUser]:
    """Return all users with an active nudge preference.

    Joins User → UserProfile and filters out nudge_aggressiveness == "off"
    or profiles that don't exist yet (treated as "off").
    """
    result = await db.execute(
        select(User, UserProfile)
        .join(UserProfile, UserProfile.user_id == User.id, isouter=True)
        .where(
            # Include users with a profile set to weekly/daily-digest.
            # Exclude: no profile (NULL join), or explicitly "off".
            UserProfile.nudge_aggressiveness.in_(["weekly", "daily-digest"])
        )
    )
    rows = result.all()
    return [
        EligibleUser(
            user_id=user.id,
            email=user.email,
            nudge_aggressiveness=profile.nudge_aggressiveness,
        )
        for user, profile in rows
    ]


@router.post("/nudge-log", response_model=NudgeLogOut, status_code=201)
async def create_nudge_log(
    payload: NudgeLogCreate,
    db: AsyncSession = Depends(get_session),
) -> NudgeLogOut:
    """Persist one nudge run for offline evals.

    Called by the nudge agent after each successful (or attempted) send.
    Append-only — no update or delete endpoint exists.
    """
    log_row = NudgeLog(
        user_id=payload.user_id,
        period=payload.period,
        numbers_snapshot=payload.numbers_snapshot,
        narrative=payload.narrative,
        risk_flags=payload.risk_flags,
        email_sent_to=payload.email_sent_to,
    )
    db.add(log_row)
    await db.flush()

    return NudgeLogOut(
        id=log_row.id,
        user_id=log_row.user_id,
        period=log_row.period,
        generated_at=log_row.generated_at,
        email_sent_to=log_row.email_sent_to,
    )
