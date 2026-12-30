"""The real Clerks Award, checked against the award's own summary of hourly rates.

The app only knows the base rates (clause 16.1) and percentages (clauses 11.1
and 24). Schedule B lists the finished rates. The app must calculate the same
answers. Schedule B lives in the tests only: it must never feed the app.

Source: https://www.fwc.gov.au/documents/modern_awards/pdf/ma000002.pdf
"""

import csv
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from app.checker import PayLine, check_line, hourly_rate, to_cents
from app.rates import DAY_TYPES, load_all
from tests.conftest import FIXTURES

TABLES = load_all(Path(__file__).parent.parent / "app/rates")
AWARD = next(t for t in TABLES if t.effective_from == date(2026, 7, 1))
with (FIXTURES / "ma000002_schedule_b.csv").open(newline="") as f:
    SCHEDULE_B = list(csv.DictReader(f))


@pytest.mark.parametrize(
    "row",
    SCHEDULE_B,
    ids=lambda r: f"{r['clause']}-p{r['page']}-{r['classification']}-{r['day']}",
)
def test_calculated_rate_matches_schedule_b(row):
    casual = row["casual"] == "yes"
    assert hourly_rate(AWARD, row["classification"], casual, row["day"]) == D(row["rate"])


def test_schedule_b_covers_every_rate_the_app_can_calculate():
    covered = {(r["classification"], r["casual"], r["day"]) for r in SCHEDULE_B}
    possible = {(c, k, d) for c in AWARD.base_rates for k in ("yes", "no") for d in DAY_TYPES}
    assert covered == possible
    assert len(SCHEDULE_B) == len(possible) == 60


@pytest.mark.parametrize("level", AWARD.base_rates)
def test_full_timer_paid_the_weekly_rate_is_never_flagged(level):
    """38 x the hourly rate is up to 16 cents more than the weekly rate."""
    zero = {d: D(0) for d in DAY_TYPES}
    paid = {**zero, "weekday": AWARD.base_rates[level].weekly}
    hours = {**zero, "weekday": D(38)}
    line = PayLine("F1", "Fake", level, "full_time", 21, date(2026, 7, 6), hours, paid)
    assert check_line(line, TABLES).status == "ok"


@pytest.mark.parametrize("level", AWARD.base_rates)
def test_weekly_and_hourly_rates_agree(level):
    """Catches a typo in either column: a 38th of the week is the hourly rate."""
    base = AWARD.base_rates[level]
    assert to_cents(base.weekly / 38) == base.hourly


def test_limits_match_the_award():
    limits = {
        "adult_from_age": ("21", "16.1", 21),
        "weekly_hours": ("38", "13.2(a)", 16),
        "minimum_hours_casual": ("3", "11.4", 15),
        "minimum_hours_sunday": ("4", "24.3(c)", 38),
    }
    for name, (value, clause, page) in limits.items():
        rule = getattr(AWARD, name)
        assert (rule.value, rule.clause, rule.page) == (D(value), clause, page), name
