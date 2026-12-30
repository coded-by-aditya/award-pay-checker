"""Load award rates from versioned JSON files.

A file holds only what the award's own clauses say: base rates, penalty
percentages and limits, each with its clause and page. checker.py does the
calculating. Nothing falls back to a default: a missing or malformed file means
the app refuses to check pay.
"""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from itertools import pairwise
from pathlib import Path
from urllib.parse import urlsplit

DAY_TYPES = ("weekday", "saturday", "sunday")
OFFICIAL_DOMAINS = ("fairwork.gov.au", "fwc.gov.au")
SOURCE_FIELDS = ("title", "url", "consolidated_to", "retrieved", "sha256")


class RatesError(ValueError):
    """The rates file is missing something or is not trustworthy."""


@dataclass(frozen=True)
class Rule:
    """One number from the award, and where to find it."""

    value: Decimal
    text: str
    clause: str
    page: int

    def __str__(self) -> str:
        return f"{self.text} (clause {self.clause}, p. {self.page})"


@dataclass(frozen=True)
class BaseRate:
    name: str
    weekly: Decimal  # what a full-time employee is owed
    hourly: Decimal  # the base for everyone else, and for every penalty
    clause: str
    page: int


@dataclass(frozen=True)
class RateTable:
    award_code: str
    award_name: str
    fictional: bool
    effective_from: date
    recheck_from: date  # refuse pay weeks from this date: a newer table is due
    source: dict
    base_rates: dict  # classification key -> BaseRate
    penalties: dict  # day type -> Rule, as a % of the minimum hourly rate
    casual_loading: Rule  # % of the minimum hourly rate
    adult_from_age: Rule
    weekly_hours: Rule
    minimum_hours_casual: Rule
    minimum_hours_sunday: Rule

    def covers(self, day: date) -> bool:
        return self.effective_from <= day < self.recheck_from


def _reject_float(text):
    raise RatesError(f"{text} is a bare JSON decimal. Quote it so it stays exact.")


def _number(value, where: str) -> Decimal:
    if not isinstance(value, str):
        raise RatesError(f"{where} must be a quoted string")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise RatesError(f"{where} is not a number: {value!r}") from None
    if not number.is_finite() or number <= 0:
        raise RatesError(f"{where} must be more than zero")
    return number


def _cited(entry: dict, where: str) -> dict:
    """Every number must say which clause and page it came from."""
    clause, page = entry["clause"], entry["page"]
    if not isinstance(clause, str) or not clause.strip():
        raise RatesError(f"{where} has no clause")
    if type(page) is not int or page < 1:
        raise RatesError(f"{where} has no page number")
    return {"clause": clause, "page": page}


def _rule(entry: dict, where: str) -> Rule:
    return Rule(_number(entry["value"], where), entry["text"], **_cited(entry, where))


def _is_official(url: str) -> bool:
    parts = urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and any(
        host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS
    )


def _build(raw: dict) -> RateTable:
    source = {k: raw["source"][k] for k in SOURCE_FIELDS}
    fictional = raw["fictional"]
    if not isinstance(fictional, bool):
        raise RatesError("fictional must be true or false")
    if not fictional and not _is_official(source["url"]):
        raise RatesError(f"source is not an official Fair Work address: {source['url']}")

    base_rates = {}
    for key, entry in raw["base_rates"].items():
        if entry["effective_from"] != raw["effective_from"]:
            raise RatesError(f"{key} has a different effective date from the table")
        base_rates[key] = BaseRate(
            name=entry["name"],
            weekly=_number(entry["weekly"], f"{key}.weekly"),
            hourly=_number(entry["hourly"], f"{key}.hourly"),
            **_cited(entry, key),
        )
    if not base_rates:
        raise RatesError("no base rates")

    single = ("casual_loading", "adult_from_age", "weekly_hours")
    minimums = ("minimum_hours_casual", "minimum_hours_sunday")
    table = RateTable(
        award_code=raw["award_code"],
        award_name=raw["award_name"],
        fictional=fictional,
        effective_from=date.fromisoformat(raw["effective_from"]),
        recheck_from=date.fromisoformat(raw["recheck_from"]),
        source=source,
        base_rates=base_rates,
        penalties={day: _rule(raw["penalties"][day], f"penalties.{day}") for day in DAY_TYPES},
        **{name: _rule(raw[name], name) for name in (*single, *minimums)},
    )
    if table.recheck_from <= table.effective_from:
        raise RatesError("recheck_from must be after effective_from")
    return table


def parse(text: str) -> RateTable:
    try:
        return _build(json.loads(text, parse_float=_reject_float))
    except KeyError as e:
        raise RatesError(f"missing field {e}") from None
    except json.JSONDecodeError as e:
        raise RatesError(f"not valid JSON: {e}") from None


def load_all(folder: Path) -> list[RateTable]:
    """Every table in the folder. One bad file fails the lot, on purpose."""
    tables = []
    for path in sorted(folder.glob("*.json")):
        try:
            tables.append(parse(path.read_text(encoding="utf-8")))
        except RatesError as e:
            raise RatesError(f"{path.name}: {e}") from None
    tables.sort(key=lambda t: t.effective_from)
    for older, newer in pairwise(tables):
        if newer.effective_from < older.recheck_from:
            raise RatesError(f"two rate tables both cover {newer.effective_from}")
    return tables
