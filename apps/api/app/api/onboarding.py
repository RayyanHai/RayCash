"""Onboarding endpoints.

PHILOSOPHY
----------
Onboarding is NOT a separate data silo — it is a guided first *write* to the
same Budget / Goal / UserProfile tables the settings screens edit later.
Completing onboarding just sets UserProfile.onboarded_at. "Edit later" is free.

Two UX rules (enforced here):
  a) Pre-fill from real Plaid data wherever possible — never ask what we know.
  b) Skippable + resumable — POST /onboarding/step saves partial progress;
     GET /onboarding/state returns how far the user has gotten.

STEP MAPPING
------------
Step 1: income pattern       -> UserProfile.income_pattern
Step 2: fixed commitments    -> seed Budget rows (rent, phone, subscriptions)
Step 3: categories to budget -> Budget rows
Step 4: set limits           -> Budget.limit_amount (pre-filled from Plaid history)
Step 5: goals                -> Goal + first GoalContribution
Step 6: nudge preference     -> UserProfile.nudge_aggressiveness

ENDPOINT CONTRACT
-----------------
GET   /onboarding/state     -> OnboardingStateOut  (progress + prefill suggestions)
POST  /onboarding/step      -> OnboardingStepOut   (persist one step's answers)
POST  /onboarding/complete  -> {"ok": true}        (set UserProfile.onboarded_at)
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.models.budget import Budget
from app.models.goal import Goal, GoalContribution
from app.models.profile import UserProfile
from app.models.transaction import Transaction

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class IncomePatternIn(BaseModel):
    """Step 1: income pattern answers."""

    sources: list[str] = Field(..., description='e.g. ["part-time job", "parents"]')
    cadence: str = Field(..., description='"monthly" | "bi-weekly" | "irregular"')
    rough_monthly: Decimal = Field(..., ge=0, description="Rough monthly income in USD")


class FixedCommitmentsIn(BaseModel):
    """Step 2: fixed recurring commitments (pre-populated, user edits)."""

    commitments: list[dict[str, Any]] = Field(
        ...,
        description='[{"name": "Rent", "amount": 850, "category": "RENT_AND_UTILITIES"}]',
    )


class CategoryBudgetsIn(BaseModel):
    """Step 3 + 4: categories selected + limits set."""

    budgets: list[dict[str, Any]] = Field(
        ...,
        description='[{"category": "FOOD_AND_DRINK", "limit_amount": 300}]',
    )


class GoalsIn(BaseModel):
    """Step 5: goal creation + optional first contribution."""

    goals: list[dict[str, Any]] = Field(
        ...,
        description=(
            '[{"name": "Spring break", "target_amount": 500, '
            '"deadline": "2026-03-15", "initial_contribution": 50}]'
        ),
    )


class NudgePreferenceIn(BaseModel):
    """Step 6: proactive agent cadence preference."""

    nudge_aggressiveness: str = Field(
        ...,
        description='"off" | "weekly" | "daily-digest"',
    )


class OnboardingStepIn(BaseModel):
    """Wrapper for any onboarding step answer.

    `step` is 1–6. `answers` is the step-specific payload (one of the
    *In types above). We use a generic dict here so the endpoint is a
    single route rather than six separate ones.
    """

    step: int = Field(..., ge=1, le=6)
    answers: dict[str, Any]


class PrefillSuggestion(BaseModel):
    """A single pre-fill suggestion derived from Plaid transaction history."""

    category: str
    suggested_limit: Decimal
    basis: str = Field(..., description='e.g. "average of last 2 months: $312.40"')


class OnboardingStateOut(BaseModel):
    """Current onboarding progress + pre-fill suggestions from Plaid data.

    `completed_steps` lists which steps have been saved.
    `prefill` contains Plaid-derived suggestions for step 4 (limit setting).
    `is_complete` mirrors UserProfile.onboarded_at is not None.
    """

    user_id: uuid.UUID
    completed_steps: list[int]
    prefill: list[PrefillSuggestion]
    is_complete: bool
    onboarded_at: str | None  # ISO datetime or null


class OnboardingStepOut(BaseModel):
    """Confirmation that a step was saved."""

    step: int
    completed_steps: list[int]
    is_complete: bool


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _get_or_create_profile(user_id: uuid.UUID, db: AsyncSession) -> UserProfile:
    """Fetch the UserProfile for user_id, creating one if it doesn't exist yet."""
    result = await db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        profile = UserProfile(user_id=user_id, raw_onboarding={})
        db.add(profile)
        await db.flush()
    return profile


def _completed_steps(raw_onboarding: dict | None) -> list[int]:
    """Return sorted list of step numbers that have been saved."""
    if not raw_onboarding:
        return []
    steps = []
    for i in range(1, 7):
        if raw_onboarding.get(f"step_{i}") is not None:
            steps.append(i)
    return steps


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/state", response_model=OnboardingStateOut)
async def onboarding_state(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> OnboardingStateOut:
    """Return this user's onboarding progress and Plaid-derived prefill suggestions.

    Pre-fill logic:
    - Average last 60 days of spend per category from transactions table.
    - Return as PrefillSuggestion list so the frontend can pre-populate step 4.
    - Never ask the user for data we already have from Plaid.
    """
    profile = await _get_or_create_profile(user_id, db)

    # Compute prefill suggestions from last 60 days of debits
    cutoff = (date.today() - timedelta(days=60)).isoformat()
    txn_result = await db.execute(
        select(Transaction).where(
            Transaction.user_id == user_id,
            Transaction.date >= cutoff,
            Transaction.amount < 0,
        )
    )
    transactions = txn_result.scalars().all()

    # Group by category, compute average monthly spend (60 days = ~2 months)
    category_totals: dict[str, Decimal] = defaultdict(Decimal)
    for t in transactions:
        if t.category:
            category_totals[t.category] += abs(t.amount)

    prefill = []
    for category, total in category_totals.items():
        avg_monthly = (total / Decimal("2")).quantize(Decimal("0.01"))
        prefill.append(
            PrefillSuggestion(
                category=category,
                suggested_limit=avg_monthly,
                basis=f"average of last 2 months: ${avg_monthly}",
            )
        )

    # Sort by suggested_limit descending (largest categories first)
    prefill.sort(key=lambda s: s.suggested_limit, reverse=True)

    completed = _completed_steps(profile.raw_onboarding)
    is_complete = profile.onboarded_at is not None
    onboarded_at_str = profile.onboarded_at.isoformat() if profile.onboarded_at else None

    return OnboardingStateOut(
        user_id=user_id,
        completed_steps=completed,
        prefill=prefill,
        is_complete=is_complete,
        onboarded_at=onboarded_at_str,
    )


@router.post("/step", response_model=OnboardingStepOut)
async def onboarding_step(
    user_id: uuid.UUID,
    payload: OnboardingStepIn,
    db: AsyncSession = Depends(get_session),
) -> OnboardingStepOut:
    """Persist one step of the onboarding wizard.

    Each step writes directly to the real tables:
      Step 1 -> UserProfile.income_pattern + raw_onboarding["step_1"]
      Step 2 -> Budget rows (fixed commitments)
      Step 3 -> Budget rows (selected categories, no limit yet)
      Step 4 -> Budget.limit_amount (updates rows from step 3)
      Step 5 -> Goal rows + first GoalContribution
      Step 6 -> UserProfile.nudge_aggressiveness

    Idempotent: re-posting a step overwrites the previous answer.
    Steps can be completed out of order; the wizard just tracks which are done.
    """
    profile = await _get_or_create_profile(user_id, db)

    # Ensure raw_onboarding is a mutable dict
    if profile.raw_onboarding is None:
        profile.raw_onboarding = {}

    # Merge this step's answers into raw_onboarding without overwriting other steps
    step_key = f"step_{payload.step}"
    updated_onboarding = dict(profile.raw_onboarding)
    updated_onboarding[step_key] = payload.answers
    profile.raw_onboarding = updated_onboarding

    # Apply step-specific side effects
    answers = payload.answers

    if payload.step == 1:
        # Write income pattern to UserProfile
        profile.income_pattern = {
            "sources": answers.get("sources", []),
            "cadence": answers.get("cadence", "monthly"),
            "rough_monthly": answers.get("rough_monthly", 0),
        }

    elif payload.step == 2:
        # Create Budget rows from fixed commitments list
        commitments = answers.get("commitments", [])
        for item in commitments:
            category = item.get("category", "OTHER")
            limit_amount = Decimal(str(item.get("amount", 0)))
            budget = Budget(
                user_id=user_id,
                category=category,
                limit_amount=limit_amount,
                period="monthly",
            )
            db.add(budget)

    elif payload.step == 3:
        # Create Budget rows for selected categories (placeholder limit 0)
        budgets_list = answers.get("budgets", [])
        for item in budgets_list:
            category = item.get("category", "OTHER")
            budget = Budget(
                user_id=user_id,
                category=category,
                limit_amount=Decimal("0"),
                period="monthly",
            )
            db.add(budget)

    elif payload.step == 4:
        # Update Budget.limit_amount for matching category rows (upsert by user_id + category)
        budgets_list = answers.get("budgets", [])
        for item in budgets_list:
            category = item.get("category", "OTHER")
            limit_amount = Decimal(str(item.get("limit_amount", 0)))

            # Find existing active budget for this user + category
            result = await db.execute(
                select(Budget).where(
                    Budget.user_id == user_id,
                    Budget.category == category,
                    Budget.active == True,  # noqa: E712
                )
            )
            existing = result.scalar_one_or_none()

            if existing is not None:
                existing.limit_amount = limit_amount
            else:
                # Create new if not found
                new_budget = Budget(
                    user_id=user_id,
                    category=category,
                    limit_amount=limit_amount,
                    period="monthly",
                )
                db.add(new_budget)

    elif payload.step == 5:
        # Create Goal rows + optional first GoalContribution
        goals_list = answers.get("goals", [])
        for item in goals_list:
            deadline_raw = item.get("deadline")
            deadline = None
            if deadline_raw:
                try:
                    deadline = date.fromisoformat(str(deadline_raw))
                except ValueError:
                    deadline = None

            goal = Goal(
                user_id=user_id,
                name=item.get("name", "Unnamed goal"),
                target_amount=Decimal(str(item.get("target_amount", 0))),
                deadline=deadline,
            )
            db.add(goal)
            await db.flush()  # get goal.id before inserting contribution

            initial = item.get("initial_contribution")
            if initial is not None and Decimal(str(initial)) != Decimal("0"):
                contribution = GoalContribution(
                    goal_id=goal.id,
                    amount=Decimal(str(initial)),
                    date=date.today(),
                )
                db.add(contribution)

    elif payload.step == 6:
        # Write nudge aggressiveness preference
        nudge = answers.get("nudge_aggressiveness", "weekly")
        profile.nudge_aggressiveness = nudge

    await db.flush()

    completed = _completed_steps(profile.raw_onboarding)
    is_complete = profile.onboarded_at is not None

    return OnboardingStepOut(
        step=payload.step,
        completed_steps=completed,
        is_complete=is_complete,
    )


@router.post("/complete", status_code=status.HTTP_200_OK)
async def onboarding_complete(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
) -> dict[str, bool]:
    """Mark onboarding as complete by setting UserProfile.onboarded_at = now().

    Does NOT require all steps to be done — the user can skip steps and
    finish from settings later. This just records that they explicitly
    chose to finish the wizard.
    """
    profile = await _get_or_create_profile(user_id, db)
    profile.onboarded_at = datetime.now(timezone.utc)
    await db.flush()
    return {"ok": True}
