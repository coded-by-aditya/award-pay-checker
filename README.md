# Award pay-rate checker

A demo that checks a pay run against the minimum rates in the Clerks - Private
Sector Award 2020 (MA000002). **Not legal or payroll advice. Use fake data only.**

It covers adults who aren't shiftworkers: ordinary hours, casual loading, and
Saturday and Sunday rates. Anything it can't check, it reports as "not checked".

## Run it

```bash
uv run dev_server.py
```

Open http://127.0.0.1:8000 and upload `sample_pay_run.csv`.

## Test it

```bash
uv run pytest
```

Rates come from the [Fair Work Commission's consolidated award][award]. Each one
is stored with its clause and page number, and the calculated rates are tested
against the award's own Schedule B.

[award]: https://www.fwc.gov.au/documents/modern_awards/pdf/ma000002.pdf
