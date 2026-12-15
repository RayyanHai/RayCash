"""Deterministic finance engine — the source of truth for every number.

PHILOSOPHY
----------
All AI features receive *computed* numbers from here. The LLM interprets,
explains, and prioritizes; it never calculates. This module is:
- Pure functions: no DB access, no network, no LLM calls.
- Fully unit-testable: pass in fixtures, get back deterministic results.
- The single source of truth: dashboard, agent tools, and proactive nudges
  all call these functions so they can never disagree.

PHASE 0 STATE
-------------
This file contains *stubs* — the correct signatures, docstrings, dataclass
shapes, and `raise NotImplementedError` bodies. Track A will fill in the
real implementations. The stubs exist now so all other tracks (B, C, D, E)
can import the types and build against a frozen contract.

DO NOT add I/O, DB queries, or LLM calls to this file.
"""

from __future__ import annotations

import calendar
import math
import re
import statistics
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID


# ---------------------------------------------------------------------------
# Return-type dataclasses (the Contract types every track codes against)
# ---------------------------------------------------------------------------

@dataclass
class BudgetStatus:
    """Computed status for one Budget row in a given period.

    Fields
    ------
    category            Plaid personal_finance_category.primary string.
    limit               The budget ceiling (Budget.limit_amount).
    spent               Sum of matching transactions in the current period.
    remaining           limit - spent (can be negative when over budget).
    pct_used            spent / limit * 100, rounded to 2 dp.
    projected_end_of_period
                        Extrapolated spend at period end using daily run-rate:
                        (spent / days_elapsed) * days_in_period.
    status              "under"   — projected < 80% of limit
                        "warning" — projected 80–100% of limit
                        "over"    — projected > limit (or already over)
    budget_id           FK to the source Budget row.
    """

    category: str
    limit: Decimal
    spent: Decimal
    remaining: Decimal
    pct_used: Decimal
    projected_end_of_period: Decimal
    status: str  # "under" | "warning" | "over"
    budget_id: UUID


@dataclass
class GoalStatus:
    """Computed status for one Goal row.

    Fields
    ------
    goal_id             FK to the source Goal row.
    name                Goal.name.
    target              Goal.target_amount.
    saved               Sum of GoalContribution.amount rows for this goal.
    remaining           target - saved.
    pct                 saved / target * 100, rounded to 2 dp.
    deadline            Goal.deadline (may be None).
    weeks_left          Calendar weeks from today to deadline. None if no deadline.
    required_weekly     (target - saved) / weeks_left. None if no deadline.
    on_track            True if current weekly contribution pace >= required_weekly,
                        or True when there is no deadline (not regressing).
    """

    goal_id: UUID
    name: str
    target: Decimal
    saved: Decimal
    remaining: Decimal
    pct: Decimal
    deadline: date | None
    weeks_left: int | None
    required_weekly: Decimal | None
    on_track: bool


@dataclass
class RecurringCandidate:
    """A merchant the algorithm believes charges on a regular cadence.

    The user must confirm/label/categorize; the algorithm only proposes.

    Fields
    ------
    merchant            Normalized merchant name.
    typical_amount      Median charge amount (always positive).
    cadence_days        Estimated days between charges (e.g. 30 for monthly).
    confidence          0.0–1.0 score based on regularity of gap + amount.
    sample_count        Number of matching transactions used in the estimate.
    """

    merchant: str
    typical_amount: Decimal
    cadence_days: int
    confidence: float
    sample_count: int


@dataclass
class MonthlyReport:
    """Full monthly summary — powers the monthly report view with no LLM.

    Fields
    ------
    period              "YYYY-MM" string.
    totals_by_category  {category: total_spent} for the period (debits only).
    total_spent         Sum of all debits in the period.
    vs_prior_month      {"delta": Decimal, "pct": Decimal}
                        Positive delta = spent more than prior month.
    budgets             BudgetStatus for each active budget in this period.
    top_movers          Up to 5 categories with the largest absolute delta
                        vs. prior month. Each entry:
                        {"category": str, "delta": Decimal, "pct": Decimal}
    """

    period: str
    totals_by_category: dict[str, Decimal]
    total_spent: Decimal
    vs_prior_month: dict[str, Any]  # {"delta": Decimal, "pct": Decimal}
    budgets: list[BudgetStatus]
    top_movers: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# Compute functions
# ---------------------------------------------------------------------------

def compute_budget_status(
    budget: Any,
    transactions: list[Any],
    today: date,
) -> BudgetStatus:
    """Compute the live status for a single Budget.

    Parameters
    ----------
    budget          A Budget ORM instance (or any duck-typed object with
                    .id, .category, .limit_amount, .period).
    transactions    All transactions for the user in the current period,
                    pre-filtered by the caller. The function filters further
                    by category internally.
    today           The reference date for period boundary calculations.

    Returns
    -------
    BudgetStatus with all fields populated. No DB access inside here.
    """
    # Determine period boundaries — only "monthly" is supported for now
    period_start = today.replace(day=1)
    days_in_period = calendar.monthrange(today.year, today.month)[1]
    days_elapsed = max(1, (today - period_start).days + 1)

    limit_amount = budget.limit_amount

    # Filter: matching category, within [period_start, today], debit only
    spent = Decimal("0")
    for t in transactions:
        if t.category != budget.category:
            continue
        try:
            t_date = datetime.strptime(t.date, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            continue
        if not (period_start <= t_date <= today):
            continue
        if t.amount < Decimal("0"):
            spent += abs(t.amount)

    remaining = limit_amount - spent

    # pct_used — guard zero limit
    if limit_amount == Decimal("0"):
        pct_used = Decimal("0")
    else:
        pct_used = (spent / limit_amount * Decimal("100")).quantize(Decimal("0.01"))

    # Projected end-of-period spend via daily run-rate
    projected_end_of_period = (
        spent / Decimal(days_elapsed) * Decimal(days_in_period)
    ).quantize(Decimal("0.01"))

    # Status thresholds
    if projected_end_of_period > limit_amount:
        status = "over"
    elif projected_end_of_period >= limit_amount * Decimal("0.8"):
        status = "warning"
    else:
        status = "under"

    return BudgetStatus(
        category=budget.category,
        limit=limit_amount,
        spent=spent,
        remaining=remaining,
        pct_used=pct_used,
        projected_end_of_period=projected_end_of_period,
        status=status,
        budget_id=budget.id,
    )


def compute_goal_status(
    goal: Any,
    contributions: list[Any],
    today: date,
) -> GoalStatus:
    """Compute the live status for a single Goal.

    Parameters
    ----------
    goal            A Goal ORM instance (or duck-typed: .id, .name,
                    .target_amount, .deadline, .status).
    contributions   All GoalContribution rows for this goal. The caller
                    fetches them; this function only sums.
    today           Reference date for weeks_left / required_weekly calc.

    Returns
    -------
    GoalStatus with all fields populated. No DB access inside here.
    """
    target_amount = goal.target_amount

    saved = sum(
        (c.amount for c in contributions),
        Decimal("0"),
    )
    remaining = target_amount - saved

    # pct — guard zero target
    if target_amount == Decimal("0"):
        pct = Decimal("0")
    else:
        pct = (saved / target_amount * Decimal("100")).quantize(Decimal("0.01"))

    if goal.deadline is not None:
        days_to_deadline = (goal.deadline - today).days
        weeks_left = max(0, math.ceil(days_to_deadline / 7))

        if weeks_left > 0:
            required_weekly = (
                (target_amount - saved) / Decimal(weeks_left)
            ).quantize(Decimal("0.01"))
        else:
            required_weekly = Decimal("0")

        # Pace = sum of contributions in the last 28 days / 4
        cutoff = today - __import__("datetime").timedelta(days=28)
        recent_sum = Decimal("0")
        for c in contributions:
            c_date = c.date if isinstance(c.date, date) else datetime.strptime(c.date, "%Y-%m-%d").date()
            if c_date >= cutoff:
                recent_sum += c.amount
        pace = recent_sum / Decimal("4")

        on_track = pace >= required_weekly
    else:
        weeks_left = None
        required_weekly = None
        on_track = True

    return GoalStatus(
        goal_id=goal.id,
        name=goal.name,
        target=target_amount,
        saved=saved,
        remaining=remaining,
        pct=pct,
        deadline=goal.deadline,
        weeks_left=weeks_left,
        required_weekly=required_weekly,
        on_track=on_track,
    )


def _normalize_merchant(name: str) -> str:
    """Lowercase, strip whitespace, remove non-alphanumeric-space chars."""
    name = name.lower().strip()
    name = re.sub(r"[^a-z0-9 ]", "", name)
    # Collapse multiple spaces
    name = re.sub(r" +", " ", name).strip()
    return name


def detect_recurring(transactions: list[Any]) -> list[RecurringCandidate]:
    """Propose merchants that charge on a regular cadence.

    Algorithm sketch (Track A implements):
    1. Normalize merchant names (lowercase, strip punctuation).
    2. Group transactions by normalized merchant.
    3. A candidate must have >= 3 charges.
    4. Compute the median gap between consecutive charges.
    5. A cadence is "near-constant" if the std-dev of gaps is < 25% of the median.
    6. Confidence = 1 - (std_dev / median_gap), clamped to [0, 1].

    Parameters
    ----------
    transactions    A list of transaction objects. Each must expose:
                    .merchant_name (str | None), .amount (Decimal), .date (str YYYY-MM-DD).
                    Callers pass all user transactions; filtering is internal.

    Returns
    -------
    List of RecurringCandidate, sorted by confidence descending.
    The user confirms/labels/categorizes — this function only proposes.
    """
    # Group by normalized merchant, skipping None/empty names
    groups: dict[str, list[Any]] = {}
    for t in transactions:
        if not t.merchant_name:
            continue
        key = _normalize_merchant(t.merchant_name)
        if not key:
            continue
        groups.setdefault(key, []).append(t)

    candidates: list[RecurringCandidate] = []

    for merchant, group in groups.items():
        if len(group) < 3:
            continue

        # Sort by date ascending
        sorted_group = sorted(group, key=lambda t: t.date)

        # Compute consecutive date gaps
        dates = [datetime.strptime(t.date, "%Y-%m-%d").date() for t in sorted_group]
        gaps = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]

        if not gaps:
            continue

        median_gap = statistics.median(gaps)

        # Only keep weekly-to-quarterly cadences
        if not (7 <= median_gap <= 93):
            continue

        # std dev (need at least 2 gaps for stdev; with exactly 2 gaps stdev is defined)
        if len(gaps) >= 2:
            std_dev = statistics.stdev(gaps)
        else:
            std_dev = 0.0

        confidence = max(0.0, min(1.0, 1.0 - (std_dev / median_gap) if median_gap > 0 else 0.0))

        typical_amount_float = statistics.median([abs(float(t.amount)) for t in sorted_group])
        typical_amount = Decimal(str(typical_amount_float)).quantize(Decimal("0.01"))

        candidates.append(
            RecurringCandidate(
                merchant=merchant,
                typical_amount=typical_amount,
                cadence_days=round(median_gap),
                confidence=confidence,
                sample_count=len(group),
            )
        )

    # Sort by confidence descending
    candidates.sort(key=lambda c: c.confidence, reverse=True)
    return candidates


def build_monthly_report(
    transactions: list[Any],
    budgets: list[Any],
    today: date,
    period: str | None = None,
) -> MonthlyReport:
    """Build the full monthly report for a given period.

    Parameters
    ----------
    transactions    All user transactions. Callers may pass a superset
                    covering two months (current + prior) so the function
                    can compute vs_prior_month deltas.
    budgets         Active Budget ORM rows for this user. Used to compute
                    per-budget BudgetStatus entries.
    today           Reference date. If `period` is None, the period is
                    derived from today's year-month.
    period          Optional explicit "YYYY-MM" string to override today.

    Returns
    -------
    MonthlyReport — completely deterministic, no LLM involved. The AI
    narration layer may *wrap* this output, but all numbers come from here.
    """
    if period is None:
        period = today.strftime("%Y-%m")

    # Derive prior period
    year, month = int(period[:4]), int(period[5:7])
    if month == 1:
        prior_year, prior_month = year - 1, 12
    else:
        prior_year, prior_month = year, month - 1
    prior_period = f"{prior_year:04d}-{prior_month:02d}"

    def _category(t: Any) -> str:
        return t.category or "UNCATEGORIZED"

    def _period_totals(txns: list[Any], pfx: str) -> dict[str, Decimal]:
        totals: dict[str, Decimal] = {}
        for t in txns:
            if not t.date.startswith(pfx):
                continue
            if t.amount < Decimal("0"):
                cat = _category(t)
                totals[cat] = totals.get(cat, Decimal("0")) + abs(t.amount)
        return totals

    current_totals = _period_totals(transactions, period)
    prior_totals = _period_totals(transactions, prior_period)

    total_spent = sum(current_totals.values(), Decimal("0"))
    total_spent_prior = sum(prior_totals.values(), Decimal("0"))

    delta = total_spent - total_spent_prior
    if total_spent_prior != Decimal("0"):
        pct_change = (delta / total_spent_prior * Decimal("100")).quantize(Decimal("0.01"))
    else:
        pct_change = Decimal("0")

    vs_prior_month = {"delta": delta, "pct": pct_change}

    # Budget statuses — use full transaction list (compute_budget_status filters by period internally)
    budgets_status = [compute_budget_status(b, transactions, today) for b in budgets]

    # Top movers: categories with largest abs(delta) vs prior month
    all_categories = set(current_totals.keys()) | set(prior_totals.keys())
    movers = []
    for cat in all_categories:
        current = current_totals.get(cat, Decimal("0"))
        prior = prior_totals.get(cat, Decimal("0"))
        cat_delta = current - prior
        if prior != Decimal("0"):
            cat_pct = (cat_delta / prior * Decimal("100")).quantize(Decimal("0.01"))
        else:
            cat_pct = Decimal("0")
        movers.append({
            "category": cat,
            "delta": cat_delta,
            "pct": cat_pct,
            "current": current,
            "prior": prior,
        })

    movers.sort(key=lambda m: abs(m["delta"]), reverse=True)
    top_movers = movers[:5]

    return MonthlyReport(
        period=period,
        totals_by_category=current_totals,
        total_spent=total_spent,
        vs_prior_month=vs_prior_month,
        budgets=budgets_status,
        top_movers=top_movers,
    )
