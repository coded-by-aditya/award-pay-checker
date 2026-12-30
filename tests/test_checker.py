"""The maths, using invented round rates so each expected value is checkable by eye.

Test award: $10.00 an hour, $399.00 a week, 40 hour week, Saturday 110%,
Sunday 120%, casual loading 33.3%. test_award.py covers the real rates.
"""

from datetime import date
from decimal import Decimal as D

import pytest

from app.checker import PayLine, check_line

DAYS = ("weekday", "saturday", "sunday")


def by_day(values):
    return {day: D(v) for day, v in zip(DAYS, values, strict=True)}


def line(hours=("20", "0", "0"), paid=("200", "0", "0"), **changes):
    values = {
        "employee_id": "F1",
        "name": "Fake",
        "classification": "test_level_1",
        "employment_type": "part_time",
        "age": 40,
        "week_start": date(2026, 7, 6),
        "hours": by_day(hours),
        "paid": by_day(paid),
    }
    return PayLine(**{**values, **changes})


def test_paid_exactly_the_minimum_is_ok(tables):
    assert check_line(line(), tables).status == "ok"


def test_one_cent_short_is_underpaid(tables):
    result = check_line(line(paid=("199.99", "0", "0")), tables)
    assert (result.status, result.shortfall) == ("underpaid", D("0.01"))


def test_generous_weekday_does_not_hide_an_underpaid_sunday(tables):
    result = check_line(line(("20", "0", "5"), ("9999", "0", "50")), tables)
    assert [(f.day_type, f.shortfall) for f in result.findings] == [("sunday", D("10.00"))]
    assert "clause T8, p. 2" in result.findings[0].rule


def test_shortfalls_add_up_across_days(tables):
    result = check_line(line(("10", "10", "10"), ("99", "109", "119")), tables)
    assert result.shortfall == D("3.00")


@pytest.mark.parametrize(
    ("day", "minimum"), [("weekday", "133.30"), ("saturday", "143.30"), ("sunday", "153.30")]
)
def test_casual_loading_adds_to_the_penalty(tables, day, minimum):
    hours = ["10" if d == day else "0" for d in DAYS]
    result = check_line(line(hours, ("0", "0", "0"), employment_type="casual"), tables)
    assert result.shortfall == D(minimum)
    assert "clause T5, p. 2" in result.findings[0].rule


def test_half_a_cent_rounds_up(tables):
    # 7.5 x 13.33 = 99.975, and 2.5 x 13.33 = 33.325 (which half-even would round down)
    for hours, minimum in (("7.5", "99.98"), ("2.5", "33.33")):
        short = line((hours, "0", "0"), ("1", "0", "0"), employment_type="casual")
        assert check_line(short, tables).findings[0].minimum_pay == D(minimum)


def test_full_timers_are_owed_the_weekly_rate_not_hours_times_hourly(tables):
    full_week = {"hours": ("40", "0", "0"), "employment_type": "full_time"}
    assert check_line(line(paid=("399.00", "0", "0"), **full_week), tables).status == "ok"
    short = check_line(line(paid=("398.99", "0", "0"), **full_week), tables)
    assert short.shortfall == D("0.01")


def test_full_timer_with_weekend_hours_gets_a_share_of_the_week_plus_penalties(tables):
    # 30 of 40 hours x 399.00 = 299.25, then 10 h x 11.00 = 110.00
    hours, paid = ("30", "10", "0"), ("299.24", "109.99", "0")
    result = check_line(line(hours, paid, employment_type="full_time"), tables)
    assert [f.shortfall for f in result.findings] == [D("0.01"), D("0.01")]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"age": 29}, "Junior"),
        ({"classification": "nope"}, "Unknown classification"),
        ({"employment_type": "contractor"}, "Unknown employment type"),
        ({"hours": ("40", "0.1", "0")}, "overtime"),
        ({"hours": ("0", "0", "0")}, "No hours"),
        ({"hours": ("39.9", "0", "0"), "employment_type": "full_time"}, "weekly rate"),
        ({"hours": ("20", "0", "4.9")}, "Short Sunday"),
        ({"hours": ("20", "1.9", "0"), "employment_type": "casual"}, "Short saturday"),
        ({"week_start": date(2026, 6, 30)}, "No award rates"),
        ({"week_start": date(2027, 7, 1)}, "No award rates"),
    ],
)
def test_what_we_cannot_check_is_never_passed(tables, changes, reason):
    generous = ("9999", "9999", "9999")
    result = check_line(line(**{"paid": generous, **changes}), tables)
    assert result.status == "not_checked"
    assert reason in result.reason


def test_limits_are_inclusive(tables):
    first_day = line(age=30, week_start=date(2026, 7, 1))
    last_day = line(week_start=date(2027, 6, 30))
    full_week = line(("40", "0", "0"), ("400", "0", "0"))
    for item in (first_day, last_day, full_week):
        assert check_line(item, tables).status == "ok"
