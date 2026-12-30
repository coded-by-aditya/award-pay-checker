"""Lambda entry point. Serves the page and the API. Stores and logs no pay data."""

import base64
import binascii
import json
import os
from decimal import Decimal
from pathlib import Path

from app.checker import PayLine, Result, check_line
from app.csv_io import COLUMNS, CsvError, read_pay_run, write_report
from app.rates import load_all

HERE = Path(__file__).parent
DISCLAIMER = "Demo only. Not legal or payroll advice. Use fake data."
PAGE = (HERE / "index.html").read_text(encoding="utf-8")
# Loaded once at start-up, so a broken rates file fails the deploy, not a user
TABLES = load_all(Path(os.environ.get("RATES_DIR", HERE / "rates")))

HEADERS = {
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "content-security-policy": (
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
}


def _reply(status: int, body: str, content_type: str, **extra) -> dict:
    headers = {**HEADERS, "content-type": f"{content_type}; charset=utf-8", **extra}
    return {"statusCode": status, "headers": headers, "body": body}


def _json(status: int, data: dict) -> dict:
    return _reply(status, json.dumps(data), "application/json")


def _about() -> dict:
    return {
        "disclaimer": DISCLAIMER,
        "columns": COLUMNS,
        "rates": [
            {
                "award": f"{t.award_name} ({t.award_code})",
                "fictional": t.fictional,
                "effective_from": t.effective_from.isoformat(),
                "source": t.source,
                "classifications": {k: b.name for k, b in t.base_rates.items()},
            }
            for t in TABLES
        ],
    }


def _body(event: dict) -> bytes:
    body = event.get("body") or ""
    if not event.get("isBase64Encoded"):
        return body.encode("utf-8")
    try:
        return base64.b64decode(body, validate=True)
    except binascii.Error:
        raise CsvError("Unreadable upload") from None


def _check(event: dict) -> list[Result]:
    items = read_pay_run(_body(event))
    return [check_line(i, TABLES) if isinstance(i, PayLine) else i for i in items]


def _as_json(results: list[Result]) -> dict:
    rows = [
        {
            "employee_id": r.employee_id,
            "name": r.name,
            "week_start": r.week_start,
            "status": r.status,
            "reason": r.reason,
            "shortfall": str(r.shortfall),
            "findings": [{k: str(v) for k, v in vars(f).items()} for f in r.findings],
        }
        for r in results
    ]
    counts = {s: sum(r.status == s for r in results) for s in ("ok", "underpaid", "not_checked")}
    total = sum((r.shortfall for r in results), Decimal("0.00"))
    return {"disclaimer": DISCLAIMER, "counts": counts, "total_shortfall": str(total), "rows": rows}


def _report(results: list[Result]) -> dict:
    notes = [DISCLAIMER]
    for t in TABLES:
        label = "FICTIONAL TEST RATES" if t.fictional else t.source["url"]
        notes.append(f"{t.award_name} ({t.award_code}) from {t.effective_from}: {label}")
    extra = {"content-disposition": 'attachment; filename="pay-check-report.csv"'}
    return _reply(200, write_report(results, notes), "text/csv", **extra)


def handler(event, context=None):
    route = (event["requestContext"]["http"]["method"], event.get("rawPath", "/"))

    if route == ("GET", "/"):
        return _reply(200, PAGE, "text/html")
    if route == ("GET", "/api/about"):
        return _json(200, _about())
    if route == ("GET", "/health"):
        return _json(200 if TABLES else 503, {"ok": bool(TABLES), "rate_tables": len(TABLES)})
    if route not in (("POST", "/api/check"), ("POST", "/api/report")):
        return _json(404, {"error": "Not found"})
    if not TABLES:
        return _json(503, {"error": "No award rates are loaded, so nothing can be checked."})
    try:
        results = _check(event)
    except CsvError as e:
        return _json(400, {"error": str(e)})
    return _report(results) if route[1] == "/api/report" else _json(200, _as_json(results))
