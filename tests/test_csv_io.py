import csv

import pytest

from app import csv_io
from app.checker import PayLine, Result
from app.csv_io import COLUMNS, CsvError, read_pay_run, write_report

GOOD = "F1,Fake,test_level_1,casual,40,2026-07-06,38,0,0,1024.50,0,0"


def pay_run(*rows):
    return "\n".join([",".join(COLUMNS), *rows]).encode()


def test_reads_a_row_even_with_an_excel_byte_order_mark():
    (item,) = read_pay_run(b"\xef\xbb\xbf" + pay_run(GOOD))
    assert isinstance(item, PayLine)


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "1e9", "-5", "$10", "1,000", "", "\u0663"])
def test_bad_numbers_mark_the_row_not_checked(bad):
    (item,) = read_pay_run(pay_run(GOOD.replace("1024.50", f'"{bad}"')))
    assert isinstance(item, Result)
    assert item.status == "not_checked"
    assert "weekday_paid" in item.reason


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("2026-07-06", "06/07/2026"),
        ("2026-07-06", "2026-13-01"),
        (",40,", ",forty,"),
        ("F1,", ","),
        (",0,0", ""),
    ],
)
def test_bad_rows_do_not_stop_good_ones(old, new):
    bad, good = read_pay_run(pay_run(GOOD.replace(old, new), GOOD.replace("F1", "F2")))
    assert bad.status == "not_checked"
    assert isinstance(good, PayLine)


def test_duplicate_employee_week_is_flagged():
    _, second = read_pay_run(pay_run(GOOD, GOOD))
    assert "twice" in second.reason


@pytest.mark.parametrize("data", [b"", b"a,b\n1,2", pay_run(), b"\xff\xfe\x00", b"x" * 1_000_001])
def test_unusable_files_are_rejected(data):
    with pytest.raises(CsvError):
        read_pay_run(data)


def test_row_limit(monkeypatch):
    monkeypatch.setattr(csv_io, "MAX_ROWS", 1)
    with pytest.raises(CsvError, match="More than 1 rows"):
        read_pay_run(pay_run(GOOD, GOOD))


def test_report_cannot_carry_a_spreadsheet_formula():
    result = Result("=1+1", "@evil", "2026-07-06", "not_checked", "-x")
    row = list(csv.reader(write_report([result], []).splitlines()))[1]
    assert (row[0], row[1], row[-1]) == ("'=1+1", "'@evil", "'-x")
