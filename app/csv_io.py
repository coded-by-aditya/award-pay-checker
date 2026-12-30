"""CSV in and out. All input here is untrusted."""

import csv
import io
import re
from datetime import date
from decimal import Decimal

from app.checker import PayLine, Result
from app.rates import DAY_TYPES

MAX_BYTES = 1_000_000
MAX_ROWS = 5_000
COLUMNS = [
    *("employee_id", "name", "classification", "employment_type", "age", "week_start"),
    *(f"{d}_hours" for d in DAY_TYPES),
    *(f"{d}_paid" for d in DAY_TYPES),
]
REPORT_COLUMNS = [
    *("employee_id", "name", "week_start", "status", "day_type"),
    *("working", "minimum_pay", "paid", "shortfall", "rule_or_reason"),
]
# Plain digits only: this shuts out NaN, Infinity, 1e999 and negatives
_NUMBER = re.compile(r"[0-9]{1,7}(\.[0-9]{1,4})?", re.ASCII)


class CsvError(ValueError):
    """The whole file is unusable."""


def _number(text: str, column: str) -> Decimal:
    if not _NUMBER.fullmatch(text):
        raise ValueError(f"{column} must be a plain number such as 38 or 1024.50, got {text!r}")
    return Decimal(text)


def _parse_row(row: dict) -> PayLine:
    if None in row or None in row.values():
        raise ValueError("Wrong number of columns")
    text = {k: v.strip() for k, v in row.items()}
    if not text["employee_id"]:
        raise ValueError("employee_id is blank")
    if not re.fullmatch(r"[0-9]{1,3}", text["age"], re.ASCII):
        raise ValueError(f"age must be a whole number, got {text['age']!r}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text["week_start"], re.ASCII):
        raise ValueError(f"week_start must look like 2026-07-06, got {text['week_start']!r}")
    return PayLine(
        employee_id=text["employee_id"],
        name=text["name"],
        classification=text["classification"],
        employment_type=text["employment_type"],
        age=int(text["age"]),
        week_start=date.fromisoformat(text["week_start"]),
        hours={d: _number(text[f"{d}_hours"], f"{d}_hours") for d in DAY_TYPES},
        paid={d: _number(text[f"{d}_paid"], f"{d}_paid") for d in DAY_TYPES},
    )


def read_pay_run(data: bytes) -> list[PayLine | Result]:
    """One item per row: a PayLine, or a not_checked Result if the row is bad."""
    if len(data) > MAX_BYTES:
        raise CsvError(f"File is over {MAX_BYTES // 1000} KB")
    try:
        text = data.decode("utf-8-sig")  # Excel adds a byte-order mark
    except UnicodeDecodeError:
        raise CsvError("File is not UTF-8 text. Save it as CSV UTF-8.") from None

    items, seen = [], set()
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        header = [h.strip() for h in reader.fieldnames or []]
        if missing := [c for c in COLUMNS if c not in header]:
            raise CsvError(f"Missing columns: {', '.join(missing)}")
        if len(set(header)) != len(header):
            raise CsvError("A column appears twice")
        reader.fieldnames = header
        for row in reader:
            if len(items) >= MAX_ROWS:
                raise CsvError(f"More than {MAX_ROWS} rows")
            try:
                line = _parse_row(row)
                key = (line.employee_id, line.week_start)
                if key in seen:
                    raise ValueError("Same employee and week appears twice")
                seen.add(key)
                items.append(line)
            except ValueError as e:
                items.append(
                    Result(
                        employee_id=row["employee_id"] or "",
                        name=row["name"] or "",
                        week_start=row["week_start"] or "",
                        status="not_checked",
                        reason=f"Line {reader.line_num}: {e}",
                    )
                )
    except csv.Error as e:
        raise CsvError(f"Not a readable CSV: {e}") from None
    if not items:
        raise CsvError("The file has no rows")
    return items


def _safe(text: str) -> str:
    """Stop a spreadsheet from running a cell as a formula."""
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def write_report(results: list[Result], notes: list[str]) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    for note in notes:
        writer.writerow([_safe(note)])
    writer.writerow(REPORT_COLUMNS)
    for r in results:
        who = [_safe(r.employee_id), _safe(r.name), _safe(r.week_start), r.status]
        for f in r.findings:
            money = [f.working, f.minimum_pay, f.paid, f.shortfall]
            writer.writerow([*who, f.day_type, *money, _safe(f.rule)])
        if not r.findings:
            writer.writerow([*who, "", "", "", "", "", _safe(r.reason)])
    return out.getvalue()
