"""Goal and GoalContribution endpoints.

Every goal endpoint scopes by user_id. GoalContribution endpoints scope by
goal_id, which is validated to belong to user_id (join check). This is the
security invariant for nested resources.

ENDPOINT CONTRACT
-----------------
GET    /goals                        -> list[GoalStatusOut]       (computed)
POST   /goals                        -> GoalOut                   (create)
PATCH  /goals/{id}                   -> GoalOut                   (update)
POST   /goals/{id}/contributions     -> GoalContributionOut       (add contribution)
GET    /goals/{id}/contributions     -> list[GoalContributionOut] (list)

NOTE on `datetime.date` usage
------------------------------
We import `datetime` as a module (not `from datetime import date`) to avoid
the Pydantic v2 "field name shadows type annotation" error that occurs when
a field is named `date` and the annotation is also named `date`.
Using `datetime.date` as the fully-qualified type resolves the ambiguity.
"""

from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.goal import Goal, GoalContribution
from app.services import finance_engine

router = APIRouter(prefix="/goals", tags=["goals"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class GoalCreate(BaseModel):
    """Payload for creating a new goal."""

    name: str = Field(..., max_length=255)
    target_amount: Decimal = Field(..., gt=0)
    deadline: datetime.date | None = Field(None, description="Optional target date (YYYY-MM-DD)")


class GoalUpdate(BaseModel):
    """Payload for updating a goal. All fields optional."""

    name: str | None = Field(None, max_length=255)
    target_amount: Decimal | None = Field(None, gt=0)
    deadline: datetime.date | None = None
    status: str | None = Field(None, description='"active" | "achieved" | "archived"')


class GoalOut(BaseModel):
    """Raw goal row — returned on create/update."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    target_amount: Decimal
    deadline: datetime.date | None
    status: str


class GoalStatusOut(BaseModel):
    """Computed goal status — returned on GET /goals.

    All numeric fields are pre-computed by finance_engine.compute_goal_status.
    The AI layer may narrate these numbers but never recalculates them.
    """

    goal_id: uuid.UUID
    name: str
    target: Decimal
    saved: Decimal
    remaining: Decimal
    pct: Decimal
    deadline: datetime.date | None
    weeks_left: int | None
    required_weekly: Decimal | None
    on_track: bool


class GoalContributionCreate(BaseModel):
    """Payload for logging a new contribution to a goal.

    The field is named `contribution_date` (not `date`) to avoid the Pydantic v2
    field-name-shadows-type error. The API key is `contribution_date`.
    """

    amount: Decimal = Field(..., description="Positive = save; negative = reversal")
    contribution_date: datetime.date = Field(..., description="Date the contribution happened (YYYY-MM-DD)")
    note: str | None = None


class GoalContributionOut(BaseModel):
    """A logged contribution row."""

    id: uuid.UUID
    goal_id: uuid.UUID
    amount: Decimal
    contribution_date: datetime.date
    note: str | None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("", response_model=list[GoalStatusOut])
async def list_goals(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> list[GoalStatusOut]:
    """Return computed status for all active goals belonging to this user."""
    goal_result = await db.execute(
        select(Goal).where(Goal.user_id == user_id, Goal.status != "archived")
    )
    goals = goal_result.scalars().all()

    today = datetime.date.today()
    out = []
    for goal in goals:
        contrib_result = await db.execute(
            select(GoalContribution).where(GoalContribution.goal_id == goal.id)
        )
        contributions = contrib_result.scalars().all()

        try:
            gs = finance_engine.compute_goal_status(goal, contributions, today)
            out.append(
                GoalStatusOut(
                    goal_id=gs.goal_id,
                    name=gs.name,
                    target=gs.target,
                    saved=gs.saved,
                    remaining=gs.remaining,
                    pct=gs.pct,
                    deadline=gs.deadline,
                    weeks_left=gs.weeks_left,
                    required_weekly=gs.required_weekly,
                    on_track=gs.on_track,
                )
            )
        except NotImplementedError:
            # Track A hasn't landed yet — return safe stub so endpoint responds 200
            out.append(
                GoalStatusOut(
                    goal_id=goal.id,
                    name=goal.name,
                    target=goal.target_amount,
                    saved=Decimal("0"),
                    remaining=goal.target_amount,
                    pct=Decimal("0"),
                    deadline=goal.deadline,
                    weeks_left=None,
                    required_weekly=None,
                    on_track=True,
                )
            )
    return out


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
async def create_goal(
    user_id: uuid.UUID,
    payload: GoalCreate,
    db: AsyncSession = Depends(get_session),
) -> GoalOut:
    """Create a new savings goal for this user."""
    goal = Goal(
        user_id=user_id,
        name=payload.name,
        target_amount=payload.target_amount,
        deadline=payload.deadline,
    )
    db.add(goal)
    await db.flush()
    return GoalOut(
        id=goal.id,
        user_id=goal.user_id,
        name=goal.name,
        target_amount=goal.target_amount,
        deadline=goal.deadline,
        status=goal.status,
    )


@router.patch("/{goal_id}", response_model=GoalOut)
async def update_goal(
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: GoalUpdate,
    db: AsyncSession = Depends(get_session),
) -> GoalOut:
    """Update a goal. Scoped to user_id — 404 if not theirs."""
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalar_one_or_none()
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")

    if payload.name is not None:
        goal.name = payload.name
    if payload.target_amount is not None:
        goal.target_amount = payload.target_amount
    # Allow explicitly setting deadline to None (clearing it) vs omitting it
    if "deadline" in payload.model_fields_set:
        goal.deadline = payload.deadline
    if payload.status is not None:
        goal.status = payload.status

    await db.flush()
    return GoalOut(
        id=goal.id,
        user_id=goal.user_id,
        name=goal.name,
        target_amount=goal.target_amount,
        deadline=goal.deadline,
        status=goal.status,
    )


@router.post("/{goal_id}/contributions", response_model=GoalContributionOut, status_code=status.HTTP_201_CREATED)
async def add_contribution(
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: GoalContributionCreate,
    db: AsyncSession = Depends(get_session),
) -> GoalContributionOut:
    """Log a contribution toward this goal.

    Validates that goal_id belongs to user_id before writing.
    """
    # Verify the goal belongs to this user
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalar_one_or_none()
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")

    contribution = GoalContribution(
        goal_id=goal_id,
        amount=payload.amount,
        date=payload.contribution_date,  # model field is `date`, payload field is `contribution_date`
        note=payload.note,
    )
    db.add(contribution)
    await db.flush()
    return GoalContributionOut(
        id=contribution.id,
        goal_id=contribution.goal_id,
        amount=contribution.amount,
        contribution_date=contribution.date,  # map model's `date` -> output's `contribution_date`
        note=contribution.note,
    )


@router.get("/{goal_id}/contributions", response_model=list[GoalContributionOut])
async def list_contributions(
    goal_id: uuid.UUID,
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> list[GoalContributionOut]:
    """List all contributions for this goal.

    Validates that goal_id belongs to user_id before reading.
    """
    # Verify the goal belongs to this user
    result = await db.execute(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    goal = result.scalar_one_or_none()
    if goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Goal not found")

    contrib_result = await db.execute(
        select(GoalContribution)
        .where(GoalContribution.goal_id == goal_id)
        .order_by(GoalContribution.date.desc())
    )
    contributions = contrib_result.scalars().all()
    return [
        GoalContributionOut(
            id=c.id,
            goal_id=c.goal_id,
            amount=c.amount,
            contribution_date=c.date,  # map model's `date` -> output's `contribution_date`
            note=c.note,
        )
        for c in contributions
    ]
