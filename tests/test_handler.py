import base64
import json

import pytest

from app import handler as h
from app.rates import load_all
from tests.conftest import FIXTURES

ROOT = FIXTURES.parent.parent
PAY_RUN = (FIXTURES / "pay_run.csv").read_bytes()


def call(method, path, body=b"", b64=True):
    text = base64.b64encode(body).decode() if b64 else body.decode()
    event = {"rawPath": path, "requestContext": {"http": {"method": method}}}
    return h.handler({**event, "body": text, "isBase64Encoded": b64})


@pytest.mark.parametrize("b64", [True, False])
def test_check_the_sample_pay_run(b64):
    data = json.loads(call("POST", "/api/check", PAY_RUN, b64)["body"])
    assert data["counts"] == {"ok": 1, "underpaid": 2, "not_checked": 3}
    assert data["total_shortfall"] == "10.01"  # F002 $10.00 + F003 $0.01


def test_report_download():
    reply = call("POST", "/api/report", PAY_RUN)
    assert "attachment" in reply["headers"]["content-disposition"]
    for text in ("Not legal or payroll advice", "FICTIONAL", "clause T8, p. 2"):
        assert text in reply["body"]


def test_page_carries_the_disclaimer_and_a_csp():
    reply = call("GET", "/")
    assert "Not legal or payroll advice" in reply["body"]
    assert "default-src 'none'" in reply["headers"]["content-security-policy"]


def test_bad_uploads_get_a_400():
    assert call("POST", "/api/check", b"junk")["statusCode"] == 400


@pytest.mark.parametrize("route", [("GET", "/nope"), ("GET", "/api/check"), ("DELETE", "/")])
def test_unknown_routes_get_a_404(route):
    assert call(*route)["statusCode"] == 404


def test_without_rates_the_app_refuses_to_check(monkeypatch):
    assert call("GET", "/health")["statusCode"] == 200
    monkeypatch.setattr(h, "TABLES", [])
    assert call("GET", "/health")["statusCode"] == 503
    assert call("POST", "/api/check", PAY_RUN)["statusCode"] == 503


def test_the_demo_pay_run_against_the_real_award(monkeypatch):
    monkeypatch.setattr(h, "TABLES", load_all(ROOT / "app/rates"))
    reply = call("POST", "/api/check", (ROOT / "sample_pay_run.csv").read_bytes())
    rows = json.loads(reply["body"])["rows"]
    assert {r["employee_id"]: (r["status"], r["shortfall"]) for r in rows} == {
        "D001": ("ok", "0.00"),  # the weekly rate, not 38 x hourly
        "D002": ("underpaid", "134.80"),  # 20 x 33.71 = 674.20, paid 539.40
        "D003": ("underpaid", "163.34"),  # Sat 194.45 - 155.55, Sun 248.88 - 124.44
        "D004": ("ok", "0.00"),  # 6 x 66.26 = 397.56
        "D005": ("not_checked", "0.00"),
        "D006": ("not_checked", "0.00"),
    }
