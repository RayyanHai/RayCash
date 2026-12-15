"""Unit tests for finance_engine.py — synchronous, no DB/network required."""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services.finance_engine import (
    BudgetStatus,
    GoalStatus,
    MonthlyReport,
    RecurringCandidate,
    build_monthly_report,
    compute_budget_status,
    compute_goal_status,
    detect_recurring,
)


# ---------------------------------------------------------------------------
# Helpers / Factories
# ---------------------------------------------------------------------------

def make_budget(
    category: str = "FOOD_AND_DRINK",
    limit_amount: Decimal = Decimal("500.00"),
    period: str = "monthly",
    budget_id=None,
):
    return SimpleNamespace(
        id=budget_id or uuid4(),
        category=category,
        limit_amount=limit_amount,
        period=period,
    )


def make_txn(
    category: str | None = "FOOD_AND_DRINK",
    amount: Decimal = Decimal("-50.00"),
    date_str: str = "2026-06-10",
    merchant_name: str | None = None,
):
    return SimpleNamespace(
        category=category,
        amount=amount,
        date=date_str,
        merchant_name=merchant_name,
    )


def make_goal(
    name: str = "Emergency Fund",
    target_amount: Decimal = Decimal("1000.00"),
    deadline: date | None = None,
    status: str = "active",
    goal_id=None,
):
    return SimpleNamespace(
        id=goal_id or uuid4(),
        name=name,
        target_amount=target_amount,
        deadline=deadline,
        status=status,
    )


def make_contribution(amount: Decimal, contribution_date: date):
    return SimpleNamespace(amount=amount, date=contribution_date)


# ---------------------------------------------------------------------------
# compute_budget_status
# ---------------------------------------------------------------------------

class TestComputeBudgetStatus:

    def test_basic_under(self):
        budget = make_budget(limit_amount=Decimal("500.00"))
        today = date(2026, 6, 15)
        txns = [
            make_txn(amount=Decimal("-50.00"), date_str="2026-06-05"),
            make_txn(amount=Decimal("-30.00"), date_str="2026-06-10"),
        ]
        result = compute_budget_status(budget, txns, today)

        assert isinstance(result, BudgetStatus)
        assert result.spent == Decimal("80.00")
        assert result.remaining == Decimal("420.00")
        assert result.limit == Decimal("500.00")
        assert result.category == "FOOD_AND_DRINK"
        assert result.status == "under"

    def test_status_warning(self):
        """Projected spend should be 80–100% of limit => warning."""
        budget = make_budget(limit_amount=Decimal("300.00"))
        today = date(2026, 6, 10)
        # 10 days elapsed (June 1–10); 30 days in June
        # Want projected = spent/10 * 30 to be between 240 and 300
        # spent ~= 85 => projected ~= 255 (85% of 300) => warning
        txns = [make_txn(amount=Decimal("-85.00"), date_str="2026-06-05")]
        result = compute_budget_status(budget, txns, today)
        assert result.status == "warning"

    def test_status_over(self):
        """Projected spend exceeds limit => over."""
        budget = make_budget(limit_amount=Decimal("100.00"))
        today = date(2026, 6, 10)
        # 10 days elapsed; spent=50 => projected = 50/10*30 = 150 > 100 => over
        txns = [make_txn(amount=Decimal("-50.00"), date_str="2026-06-05")]
        result = compute_budget_status(budget, txns, today)
        assert result.status == "over"

    def test_empty_transactions(self):
        budget = make_budget()
        today = date(2026, 6, 15)
        result = compute_budget_status(budget, [], today)

        assert result.spent == Decimal("0")
        assert result.remaining == result.limit
        assert result.pct_used == Decimal("0.00")
        assert result.status == "under"

    def test_zero_limit_edge_case(self):
        budget = make_budget(limit_amount=Decimal("0"))
        today = date(2026, 6, 15)
        txns = [make_txn(amount=Decimal("-20.00"), date_str="2026-06-05")]
        # pct_used should be 0 (not division by zero)
        result = compute_budget_status(budget, txns, today)
        assert result.pct_used == Decimal("0")

    def test_ignores_wrong_category(self):
        budget = make_budget(category="FOOD_AND_DRINK")
        today = date(2026, 6, 15)
        txns = [
            make_txn(category="TRAVEL", amount=Decimal("-200.00"), date_str="2026-06-05"),
            make_txn(category="FOOD_AND_DRINK", amount=Decimal("-50.00"), date_str="2026-06-05"),
        ]
        result = compute_budget_status(budget, txns, today)
        assert result.spent == Decimal("50.00")

    def test_ignores_credits(self):
        """Credits (positive amounts) should not count toward spent."""
        budget = make_budget()
        today = date(2026, 6, 15)
        txns = [
            make_txn(amount=Decimal("-100.00"), date_str="2026-06-05"),
            make_txn(amount=Decimal("50.00"), date_str="2026-06-05"),   # credit/refund
        ]
        result = compute_budget_status(budget, txns, today)
        assert result.spent == Decimal("100.00")

    def test_period_boundary_excludes_prior_month(self):
        """Transactions from prior month must not be counted."""
        budget = make_budget()
        today = date(2026, 6, 15)
        txns = [
            make_txn(amount=Decimal("-100.00"), date_str="2026-05-31"),  # prior month
            make_txn(amount=Decimal("-50.00"), date_str="2026-06-01"),   # first day of period
        ]
        result = compute_budget_status(budget, txns, today)
        assert result.spent == Decimal("50.00")

    def test_period_boundary_includes_today(self):
        budget = make_budget()
        today = date(2026, 6, 15)
        txns = [make_txn(amount=Decimal("-75.00"), date_str="2026-06-15")]
        result = compute_budget_status(budget, txns, today)
        assert result.spent == Decimal("75.00")

    def test_pct_used_calculation(self):
        budget = make_budget(limit_amount=Decimal("200.00"))
        today = date(2026, 6, 30)
        txns = [make_txn(amount=Decimal("-50.00"), date_str="2026-06-10")]
        result = compute_budget_status(budget, txns, today)
        assert result.pct_used == Decimal("25.00")

    def test_budget_id_preserved(self):
        bid = uuid4()
        budget = make_budget(budget_id=bid)
        today = date(2026, 6, 15)
        result = compute_budget_status(budget, [], today)
        assert result.budget_id == bid

    def test_days_elapsed_minimum_one_on_first_day(self):
        """On the first of the month, days_elapsed == 1."""
        budget = make_budget(limit_amount=Decimal("300.00"))
        today = date(2026, 6, 1)
        txns = [make_txn(amount=Decimal("-10.00"), date_str="2026-06-01")]
        result = compute_budget_status(budget, txns, today)
        # projected = 10/1 * 30 = 300 — exactly at limit => "over" (300 > 300 is False)
        # 300 >= 0.8*300=240 => warning ... actually 300 == limit so not strictly over
        # status should be "warning" since 300 >= 240 but not > 300
        assert result.projected_end_of_period == Decimal("300.00")
        # 300 is NOT > 300, and 300 >= 240 => "warning"
        assert result.status == "warning"


# ---------------------------------------------------------------------------
# compute_goal_status
# ---------------------------------------------------------------------------

class TestComputeGoalStatus:

    def test_no_deadline_no_contributions(self):
        goal = make_goal(target_amount=Decimal("1000.00"))
        result = compute_goal_status(goal, [], date(2026, 6, 1))

        assert result.saved == Decimal("0")
        assert result.remaining == Decimal("1000.00")
        assert result.pct == Decimal("0.00")
        assert result.weeks_left is None
        assert result.required_weekly is None
        assert result.on_track is True

    def test_no_deadline_with_contributions(self):
        goal = make_goal(target_amount=Decimal("500.00"))
        contribs = [
            make_contribution(Decimal("100.00"), date(2026, 5, 1)),
            make_contribution(Decimal("150.00"), date(2026, 5, 15)),
        ]
        result = compute_goal_status(goal, contribs, date(2026, 6, 1))

        assert result.saved == Decimal("250.00")
        assert result.pct == Decimal("50.00")
        assert result.on_track is True

    def test_with_deadline_on_track(self):
        today = date(2026, 6, 1)
        deadline = today + timedelta(weeks=10)  # 70 days away
        goal = make_goal(target_amount=Decimal("700.00"), deadline=deadline)

        # Need 700/10 = 70/week. Contribute 300 in last 28 days => pace = 75/week => on track
        contribs = [
            make_contribution(Decimal("100.00"), today - timedelta(days=7)),
            make_contribution(Decimal("100.00"), today - timedelta(days=14)),
            make_contribution(Decimal("100.00"), today - timedelta(days=21)),
        ]
        result = compute_goal_status(goal, contribs, today)

        assert result.weeks_left == 10
        assert result.on_track is True

    def test_with_deadline_not_on_track(self):
        today = date(2026, 6, 1)
        deadline = today + timedelta(weeks=4)
        goal = make_goal(target_amount=Decimal("1000.00"), deadline=deadline)

        # Need 1000/4 = 250/week. Contribute only 20/week => not on track
        contribs = [
            make_contribution(Decimal("20.00"), today - timedelta(days=7)),
            make_contribution(Decimal("20.00"), today - timedelta(days=14)),
        ]
        result = compute_goal_status(goal, contribs, today)

        assert result.on_track is False

    def test_deadline_in_past_weeks_left_zero(self):
        today = date(2026, 6, 1)
        deadline = today - timedelta(days=7)  # already past
        goal = make_goal(target_amount=Decimal("500.00"), deadline=deadline)

        result = compute_goal_status(goal, [], today)

        assert result.weeks_left == 0
        assert result.required_weekly == Decimal("0")

    def test_zero_target_amount(self):
        goal = make_goal(target_amount=Decimal("0"))
        result = compute_goal_status(goal, [], date(2026, 6, 1))

        assert result.pct == Decimal("0")

    def test_goal_fields_preserved(self):
        gid = uuid4()
        goal = make_goal(name="Vacation", target_amount=Decimal("2000.00"), goal_id=gid)
        result = compute_goal_status(goal, [], date(2026, 6, 1))

        assert result.goal_id == gid
        assert result.name == "Vacation"
        assert result.target == Decimal("2000.00")

    def test_no_recent_contributions_not_on_track(self):
        """Pace = 0 when no contributions in last 28 days but deadline is near."""
        today = date(2026, 6, 1)
        deadline = today + timedelta(weeks=2)
        goal = make_goal(target_amount=Decimal("200.00"), deadline=deadline)

        # Contribution is older than 28 days
        contribs = [
            make_contribution(Decimal("50.00"), today - timedelta(days=60)),
        ]
        result = compute_goal_status(goal, contribs, today)

        # required_weekly = (200 - 50) / 2 = 75; pace = 0 => not on track
        assert result.on_track is False

    def test_pct_capped_correctly(self):
        """Already saved more than target — pct > 100."""
        goal = make_goal(target_amount=Decimal("100.00"))
        contribs = [make_contribution(Decimal("150.00"), date(2026, 6, 1))]
        result = compute_goal_status(goal, contribs, date(2026, 6, 1))

        assert result.saved == Decimal("150.00")
        assert result.pct == Decimal("150.00")
        assert result.remaining == Decimal("-50.00")


# ---------------------------------------------------------------------------
# detect_recurring
# ---------------------------------------------------------------------------

class TestDetectRecurring:

    def _recurring_txns(self, merchant: str, base_date: date, count: int = 4, interval_days: int = 30, amount: Decimal = Decimal("-12.99")):
        txns = []
        for i in range(count):
            d = base_date + timedelta(days=i * interval_days)
            txns.append(SimpleNamespace(
                merchant_name=merchant,
                amount=amount,
                date=d.strftime("%Y-%m-%d"),
            ))
        return txns

    def test_detects_monthly_recurring(self):
        base = date(2026, 1, 1)
        txns = self._recurring_txns("Netflix", base, count=4, interval_days=30)
        result = detect_recurring(txns)

        assert len(result) == 1
        assert result[0].merchant == "netflix"
        assert result[0].cadence_days == 30
        assert result[0].sample_count == 4
        assert result[0].confidence > 0.9  # highly regular

    def test_detects_weekly_recurring(self):
        base = date(2026, 1, 1)
        txns = self._recurring_txns("Gym Club", base, count=5, interval_days=7)
        result = detect_recurring(txns)

        assert len(result) == 1
        assert result[0].cadence_days == 7

    def test_insufficient_samples_excluded(self):
        """Only 2 transactions — should not be a candidate."""
        base = date(2026, 1, 1)
        txns = self._recurring_txns("Spotify", base, count=2)
        result = detect_recurring(txns)
        assert result == []

    def test_irregular_not_detected(self):
        """Widely varying gaps (std_dev >> median_gap) should still be candidates
        only if median gap is in range, but confidence should be low."""
        txns = [
            SimpleNamespace(merchant_name="Random Store", amount=Decimal("-50.00"), date="2026-01-01"),
            SimpleNamespace(merchant_name="Random Store", amount=Decimal("-50.00"), date="2026-01-08"),   # 7 days
            SimpleNamespace(merchant_name="Random Store", amount=Decimal("-50.00"), date="2026-01-30"),   # 22 days
            SimpleNamespace(merchant_name="Random Store", amount=Decimal("-50.00"), date="2026-03-15"),   # 44 days
        ]
        result = detect_recurring(txns)
        if result:
            # If detected, confidence should be low
            assert result[0].confidence < 0.5

    def test_skips_none_merchant(self):
        txns = [
            SimpleNamespace(merchant_name=None, amount=Decimal("-10.00"), date="2026-01-01"),
            SimpleNamespace(merchant_name=None, amount=Decimal("-10.00"), date="2026-02-01"),
            SimpleNamespace(merchant_name=None, amount=Decimal("-10.00"), date="2026-03-01"),
        ]
        result = detect_recurring(txns)
        assert result == []

    def test_merchant_normalization(self):
        """Mixed case and punctuation should normalize to same key."""
        base = date(2026, 1, 1)
        txns = [
            SimpleNamespace(merchant_name="Netflix!", amount=Decimal("-15.99"), date="2026-01-01"),
            SimpleNamespace(merchant_name="NETFLIX", amount=Decimal("-15.99"), date="2026-02-01"),
            SimpleNamespace(merchant_name=" netflix ", amount=Decimal("-15.99"), date="2026-03-01"),
            SimpleNamespace(merchant_name="Netflix", amount=Decimal("-15.99"), date="2026-04-01"),
        ]
        result = detect_recurring(txns)
        assert len(result) == 1
        assert result[0].merchant == "netflix"
        assert result[0].sample_count == 4

    def test_gap_outside_range_excluded(self):
        """Cadence < 7 days (too frequent) should be excluded."""
        base = date(2026, 1, 1)
        txns = self._recurring_txns("Daily Coffee", base, count=5, interval_days=1)
        result = detect_recurring(txns)
        assert result == []

    def test_gap_over_93_days_excluded(self):
        """Cadence > 93 days (too infrequent) should be excluded."""
        base = date(2026, 1, 1)
        txns = self._recurring_txns("Annual Fee", base, count=4, interval_days=100)
        result = detect_recurring(txns)
        assert result == []

    def test_sorted_by_confidence_descending(self):
        """Multiple merchants — most regular should come first."""
        base = date(2026, 1, 1)
        # Very regular
        netflix = self._recurring_txns("Netflix", base, count=4, interval_days=30)
        # Less regular
        irregular = [
            SimpleNamespace(merchant_name="Store X", amount=Decimal("-20.00"), date="2026-01-01"),
            SimpleNamespace(merchant_name="Store X", amount=Decimal("-20.00"), date="2026-01-22"),  # 21 days
            SimpleNamespace(merchant_name="Store X", amount=Decimal("-20.00"), date="2026-03-01"),  # 38 days
            SimpleNamespace(merchant_name="Store X", amount=Decimal("-20.00"), date="2026-04-15"),  # 45 days
        ]
        result = detect_recurring(netflix + irregular)
        assert len(result) == 2
        assert result[0].confidence >= result[1].confidence

    def test_typical_amount_is_decimal(self):
        base = date(2026, 1, 1)
        txns = self._recurring_txns("Hulu", base, count=4, amount=Decimal("-7.99"))
        result = detect_recurring(txns)
        assert len(result) == 1
        assert isinstance(result[0].typical_amount, Decimal)
        assert result[0].typical_amount == Decimal("7.99")

    def test_multiple_merchants_all_detected(self):
        base = date(2026, 1, 1)
        spotify = self._recurring_txns("Spotify", base, count=3, interval_days=30)
        hulu = self._recurring_txns("Hulu", base, count=3, interval_days=30)
        result = detect_recurring(spotify + hulu)
        merchants = {r.merchant for r in result}
        assert "spotify" in merchants
        assert "hulu" in merchants


# ---------------------------------------------------------------------------
# build_monthly_report
# ---------------------------------------------------------------------------

class TestBuildMonthlyReport:

    def _make_txns(self, specs: list[tuple]):
        """specs = [(category, amount_str, date_str), ...]"""
        return [
            SimpleNamespace(
                category=cat,
                amount=Decimal(amt),
                date=d,
                merchant_name=None,
            )
            for cat, amt, d in specs
        ]

    def test_basic_totals(self):
        today = date(2026, 6, 15)
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-100.00", "2026-06-05"),
            ("FOOD_AND_DRINK", "-50.00", "2026-06-10"),
            ("TRAVEL", "-200.00", "2026-06-08"),
        ])
        report = build_monthly_report(txns, [], today)

        assert report.period == "2026-06"
        assert report.totals_by_category["FOOD_AND_DRINK"] == Decimal("150.00")
        assert report.totals_by_category["TRAVEL"] == Decimal("200.00")
        assert report.total_spent == Decimal("350.00")

    def test_credits_not_counted(self):
        today = date(2026, 6, 15)
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-100.00", "2026-06-05"),
            ("FOOD_AND_DRINK", "30.00", "2026-06-06"),   # refund
        ])
        report = build_monthly_report(txns, [], today)
        assert report.totals_by_category.get("FOOD_AND_DRINK") == Decimal("100.00")

    def test_explicit_period_override(self):
        today = date(2026, 6, 15)
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-80.00", "2026-05-10"),  # May
        ])
        report = build_monthly_report(txns, [], today, period="2026-05")
        assert report.period == "2026-05"
        assert report.total_spent == Decimal("80.00")

    def test_vs_prior_month_delta(self):
        today = date(2026, 6, 15)
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-300.00", "2026-06-10"),  # current
            ("FOOD_AND_DRINK", "-200.00", "2026-05-10"),  # prior
        ])
        report = build_monthly_report(txns, [], today)
        assert report.vs_prior_month["delta"] == Decimal("100.00")
        assert report.vs_prior_month["pct"] == Decimal("50.00")

    def test_vs_prior_month_no_prior_data(self):
        today = date(2026, 6, 15)
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-300.00", "2026-06-10"),
        ])
        report = build_monthly_report(txns, [], today)
        # No prior data => pct = 0
        assert report.vs_prior_month["pct"] == Decimal("0")

    def test_budgets_included(self):
        today = date(2026, 6, 15)
        budget = make_budget(limit_amount=Decimal("500.00"))
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-100.00", "2026-06-05"),
        ])
        report = build_monthly_report(txns, [budget], today)
        assert len(report.budgets) == 1
        assert isinstance(report.budgets[0], BudgetStatus)
        assert report.budgets[0].spent == Decimal("100.00")

    def test_top_movers_limited_to_5(self):
        today = date(2026, 6, 15)
        specs = []
        for i in range(7):
            cat = f"CATEGORY_{i}"
            specs.append((cat, f"-{(i + 1) * 50}.00", "2026-06-05"))
            specs.append((cat, f"-{i * 30}.00", "2026-05-05"))
        txns = self._make_txns(specs)
        report = build_monthly_report(txns, [], today)
        assert len(report.top_movers) <= 5

    def test_top_movers_fields(self):
        today = date(2026, 6, 15)
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-200.00", "2026-06-05"),
            ("FOOD_AND_DRINK", "-100.00", "2026-05-05"),
            ("TRAVEL", "-500.00", "2026-06-10"),
            ("TRAVEL", "-100.00", "2026-05-10"),
        ])
        report = build_monthly_report(txns, [], today)
        for mover in report.top_movers:
            assert "category" in mover
            assert "delta" in mover
            assert "pct" in mover
            assert "current" in mover
            assert "prior" in mover

    def test_top_movers_sorted_by_abs_delta(self):
        today = date(2026, 6, 15)
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-300.00", "2026-06-05"),
            ("FOOD_AND_DRINK", "-100.00", "2026-05-05"),  # delta 200
            ("TRAVEL", "-600.00", "2026-06-10"),
            ("TRAVEL", "-100.00", "2026-05-10"),          # delta 500
        ])
        report = build_monthly_report(txns, [], today)
        assert report.top_movers[0]["category"] == "TRAVEL"

    def test_empty_transactions(self):
        today = date(2026, 6, 15)
        report = build_monthly_report([], [], today)
        assert report.total_spent == Decimal("0")
        assert report.totals_by_category == {}
        assert report.budgets == []
        assert report.top_movers == []

    def test_period_derived_from_today(self):
        today = date(2026, 8, 20)
        report = build_monthly_report([], [], today)
        assert report.period == "2026-08"

    def test_january_prior_period_is_december(self):
        """Period boundary: prior of 2026-01 should be 2025-12."""
        today = date(2026, 1, 15)
        txns = self._make_txns([
            ("FOOD_AND_DRINK", "-100.00", "2026-01-10"),  # current
            ("FOOD_AND_DRINK", "-80.00", "2025-12-10"),   # prior Dec
        ])
        report = build_monthly_report(txns, [], today)
        assert report.vs_prior_month["delta"] == Decimal("20.00")
