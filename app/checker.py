"""Compare what someone was paid with the award minimum. Decimal only, no I/O.

Three rules shape this file:
1. Each day type is checked separately. Generous weekday pay must not hide an
   underpaid Sunday.
2. Casual loading and weekend penalties are both percentages of the minimum
   hourly rate, so they add. They do not multiply.
3. Anything we can't check is reported as "not_checked" with a reason. It is
   never silently passed.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.rates import DAY_TYPES, RateTable

CENT = Decimal("0.01")
EMPLOYMENT_TYPES = ("full_time", "part_time", "casual")


@dataclass(frozen=True)
class PayLine:
    employee_id: str
    name: str
    classification: str
    employment_type: str
    age: int
    week_start: date
    hours: dict  # day type -> Decimal
    paid: dict  # day type -> Decimal


@dataclass(frozen=True)
class Finding:
    day_type: str
    working: str  # how the minimum was reached, for a person to check
    minimum_pay: Decimal
    paid: Decimal
    shortfall: Decimal
    rule: str


@dataclass(frozen=True)
class Result:
    employee_id: str
    name: str
    week_start: str
    status: str  # "ok" | "underpaid" | "not_checked"
    reason: str = ""
    findings: list[Finding] = field(default_factory=list)

    @property
    def shortfall(self) -> Decimal:
        return sum((f.shortfall for f in self.findings), Decimal("0.00"))


def to_cents(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def hourly_rate(table: RateTable, classification: str, casual: bool, day: str) -> Decimal:
    """Minimum rate for one ordinary hour, rounded to the cent as Schedule B does."""
    percent = table.penalties[day].value
    if casual:
        percent += table.casual_loading.value
    return to_cents(table.base_rates[classification].hourly * percent / 100)


def _why_not_checkable(line: PayLine, table: RateTable | None) -> str:
    if table is None:
        return f"No award rates loaded for the week starting {line.week_start}"
    if line.age < table.adult_from_age.value:
        return f"Junior rates (under {table.adult_from_age.value}) are not supported yet"
    if line.classification not in table.base_rates:
        return f"Unknown classification: {line.classification}"
    if line.employment_type not in EMPLOYMENT_TYPES:
        return f"Unknown employment type: {line.employment_type}"

    total, full_week = sum(line.hours.values()), table.weekly_hours.value
    if total == 0:
        return "No hours recorded"
    if total > full_week:
        return (
            f"{total} hours is over {full_week} a week, so some may be overtime, "
            "which is not supported yet"
        )
    if line.employment_type == "full_time" and total < full_week:
        return (
            f"Full-time minimum is a weekly rate, and {total} hours is under {full_week}. "
            "Leave and shorter full-time weeks are not supported yet"
        )
    if 0 < line.hours["sunday"] < table.minimum_hours_sunday.value:
        return f"Short Sunday: {table.minimum_hours_sunday}"
    if line.employment_type == "casual":
        for day in DAY_TYPES:
            if 0 < line.hours[day] < table.minimum_hours_casual.value:
                return f"Short {day}: {table.minimum_hours_casual}"
    return ""


def _minimum(line: PayLine, table: RateTable, day: str) -> tuple[Decimal, str, str]:
    """The minimum pay for one day type, its working, and the rule behind it."""
    base, hours = table.base_rates[line.classification], line.hours[day]
    if line.employment_type == "full_time" and day == "weekday":
        # 38 x the hourly rate can differ from the weekly rate by a few cents,
        # and clause 16.1(a) says the weekly rate is what a full-timer is owed.
        full_week = table.weekly_hours.value
        pay = to_cents(base.weekly * hours / full_week)
        working = f"{hours} of {full_week} h x ${base.weekly} a week"
        return pay, working, f"Minimum weekly rate (clause {base.clause}, p. {base.page})"

    casual = line.employment_type == "casual"
    rate = hourly_rate(table, line.classification, casual, day)
    rule = str(table.penalties[day])
    if casual:
        rule += f" plus {table.casual_loading}"
    rule += f". Base ${base.hourly} an hour (clause {base.clause}, p. {base.page})"
    return to_cents(hours * rate), f"{hours} h x ${rate}", rule


def check_line(line: PayLine, tables: list[RateTable]) -> Result:
    table = next((t for t in tables if t.covers(line.week_start)), None)
    who = (line.employee_id, line.name, line.week_start.isoformat())
    if reason := _why_not_checkable(line, table):
        return Result(*who, status="not_checked", reason=reason)

    findings = []
    for day in DAY_TYPES:
        minimum, working, rule = _minimum(line, table, day)
        paid = line.paid[day]
        if paid < minimum:
            findings.append(Finding(day, working, minimum, paid, minimum - paid, rule))
    return Result(*who, status="underpaid" if findings else "ok", findings=findings)
