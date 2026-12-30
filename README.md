# award-pay-checker

Checks Australian pay runs against award minimums. Upload a CSV and it shows who
was underpaid, by how much, and which award clause applies.

**This is a demo, not legal or payroll advice. Use fake data only.**

## What it checks

Adults under the Clerks - Private Sector Award 2020 (MA000002) who aren't
shiftworkers: ordinary hours, casual loading, and Saturday and Sunday rates, for
pay weeks starting from 1 July 2026.

Anything it can't check, such as junior rates or overtime, is reported as "not
checked" with a reason. It is never passed as OK. The checker trusts that the
hours you enter are ordinary hours.

## Run it

You need [uv](https://docs.astral.sh/uv/).

```bash
uv run dev_server.py
```

Open http://127.0.0.1:8000 and upload `sample_pay_run.csv`.

## Where the rates come from

Base rates and percentages are copied from the [Fair Work Commission's
consolidated award][award] into `app/rates/`, each with its clause and page
number. The app calculates everything else, and the tests compare its answers
with the award's own summary of hourly rates (Schedule B).

## The software factory

The other half of this project is how changes get made. The plan:

```
labelled issue -> AI agent opens a PR -> automatic checks -> a person approves -> deploy
```

| Part | Status |
|---|---|
| App and tests | Built |
| Automatic checks on every PR: lint, tests, security scan | Built |
| Failing PRs can't be merged | Planned |
| AWS Lambda hosting and deploy on merge | Planned |
| AI agent that turns a labelled issue into a PR | Planned |

The agent will never merge its own work. A person approves every change.

## Run the checks yourself

The security scan also needs `jq`.

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run --only-group checkov scripts/checkov.sh
```

[award]: https://www.fwc.gov.au/documents/modern_awards/pdf/ma000002.pdf
