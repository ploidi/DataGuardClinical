# DataGuard Clinical

[![CI](https://github.com/ploidi/DataGuardClinical/actions/workflows/ci.yml/badge.svg)](https://github.com/ploidi/DataGuardClinical/actions/workflows/ci.yml)

[Demo walkthrough](docs/DEMO.md) · [Validation evidence](docs/VERIFICATION.md) · [Technical architecture](docs/TECHNICAL.md)

**Clinical visit data validation and remediation tracking** · Portfolio project 06 by [Yigit Bozbay](https://github.com/ploidi)

DataGuard Clinical helps a clinical data reviewer identify which records need attention, explain which rules they failed, and verify which findings closed after a new extract arrives. It imports CSV and XLSX, supports configurable validation rules, and records each run in SQLite.

![Validation dashboard showing six findings across 30 synthetic visit records](docs/media/validation-overview.png)

## Run locally

Use Python 3.14. The workspace serves its English UI and API on the same local address.

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. Open [the local workspace](http://127.0.0.1:8000/).

With Docker Compose, run `docker compose up --build` and open the same address. The named volume preserves validation history across container restarts.

## Try the 90-second demo

1. Select **Run sample**. The workspace should show 30 records, **six findings**, and an **80% pass rate**.
2. Filter by **High** and **date-order**. Open record **#11** to review the rule and affected fields.
3. Open **Compare runs**, keep the baseline selected, and select **Run one-fix sample**. Compare the two runs. Record #11 closes, five findings persist, and zero open. The pass rate rises to **83.33%**.
4. Reopen a run from **Run history**, download a CSV, JSON, or PDF, and find the export event in **Audit log**.

The [demo walkthrough](docs/DEMO.md) includes screenshots and a reproducible command-line exercise. Run `python -m scripts.demo` in a second terminal with the local server running.

## Validation behavior

- Import UTF-8 CSV or one-sheet XLSX. Inspect the source header and map columns before validation.
- Customize required, duplicate, date, numeric, range, allowed-value, and cross-field rules. Assign critical, high, medium, or low severity.
- Review record positions, failed rules, canonical fields, and messages. The pass rate is the percentage of records with zero findings.
- Compare baseline and follow-up runs that used the same rule configuration. Stable visit IDs survive row reordering. Missing or repeated visit IDs use record position.
- Export metadata-only reports. Uploaded cell values and original filenames are omitted from persistent history and report payloads.

## Data and scope

All included records were generated in code for this portfolio project. They describe fictitious study visits, use artificial identifiers, and come from no patient records or external dataset. The default age range and consent logic are illustrative study rules. Regenerate the fixtures with `python -m scripts.generate_data`. View the [fixture manifest](data/expected_seeded.json) for the six independently specified record/rule pairs.

This is a local, single-user synthetic-data workspace. It has no application authentication, encrypted database, multi-user isolation, or independently tamper-evident audit trail. Source identity is stable only when the same visit IDs carry across extracts. This project makes no regulatory compliance or clinical certification claims.

## Architecture and evidence

```text
HTML / CSS / JavaScript → FastAPI → CSV / XLSX parser → Pandas rules
                             ├─ SQLite run snapshots and audit events
                             ├─ finding comparison
                             └─ CSV / JSON / PDF reports
```

```bash
python -m pip check
python -m pytest -q
```

The local suite covers exact seeded pairs, the clean control, row order, custom rules, one-fix comparison, export behavior, upload bounds, and persistence. [Verified test results](docs/VERIFICATION.md) · [GitHub Actions workflow](.github/workflows/ci.yml)

[Development plan](docs/PLAN.md) · [Technical documentation](docs/TECHNICAL.md) · [Demo](docs/DEMO.md) · [CV and LinkedIn copy](docs/PORTFOLIO.md) · [Technical interview preparation](docs/INTERVIEW.md) · [Development log](docs/DEVELOPMENT_LOG.md)
