import json
from pathlib import Path

import pytest

from app.rates import RatesError, load_all, parse

ROOT = Path(__file__).parent.parent
FICTIONAL = (ROOT / "tests/fixtures/rates/fictional.json").read_text()


def test_unquoted_decimals_are_rejected():
    with pytest.raises(RatesError, match="Quote it"):
        parse(FICTIONAL.replace('"10.00"', "10.00"))


@pytest.mark.parametrize("bad", ['"0"', '"-1"', '"NaN"', '"abc"', "10"])
def test_bad_amounts_are_rejected(bad):
    with pytest.raises(RatesError):
        parse(FICTIONAL.replace('"10.00"', bad))


def test_missing_rate_is_rejected():
    raw = json.loads(FICTIONAL)
    del raw["base_rates"]["test_level_1"]["weekly"]
    with pytest.raises(RatesError, match="weekly"):
        parse(json.dumps(raw))


@pytest.mark.parametrize(("field", "bad"), [("clause", ""), ("page", 0), ("page", "21")])
def test_every_number_needs_a_clause_and_page(field, bad):
    for section, key in (("base_rates", "test_level_1"), ("penalties", "sunday")):
        raw = json.loads(FICTIONAL)
        raw[section][key][field] = bad
        with pytest.raises(RatesError, match=field):
            parse(json.dumps(raw))


def test_a_rate_with_a_stale_effective_date_is_rejected():
    raw = json.loads(FICTIONAL)
    raw["base_rates"]["test_level_1"]["effective_from"] = "2025-07-01"
    with pytest.raises(RatesError, match="effective date"):
        parse(json.dumps(raw))


@pytest.mark.parametrize(
    "url",
    ["https://example.com/", "http://www.fairwork.gov.au/", "https://fairwork.gov.au.evil.com/"],
)
def test_real_rates_need_an_official_source(url):
    raw = json.loads(FICTIONAL)
    raw["fictional"] = False
    raw["source"]["url"] = url
    with pytest.raises(RatesError, match="official"):
        parse(json.dumps(raw))


def test_overlapping_tables_are_rejected(tmp_path):
    (tmp_path / "a.json").write_text(FICTIONAL)
    (tmp_path / "b.json").write_text(FICTIONAL.replace('"2026-07-01"', '"2026-09-01"'))
    with pytest.raises(RatesError, match="both cover"):
        load_all(tmp_path)


def test_the_app_ships_with_real_rates():
    """Never skip this: without a rates file the app can check nothing."""
    tables = load_all(ROOT / "app/rates")
    assert tables, "app/rates has no rates file, so the app cannot check any pay"
    assert all(t.award_code == "MA000002" and not t.fictional for t in tables)
