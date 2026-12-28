# Portfolio copy

## CV bullets

- Developed a clinical visit data-quality workspace using Python, Pandas, FastAPI, and SQLite, with CSV/XLSX ingestion, configurable validation rules, and severity-based review.
- Implemented record-level comparison and traceable run history, with metadata-only CSV, JSON, and PDF exports. Verified six seeded findings across 30 synthetic visits, zero findings in the clean control, and one resolved finding after a targeted correction.
- Verified 26 unit and integration tests locally and in GitHub Actions, plus a Docker Compose smoke test covering validation and SQLite history after a container restart.

## LinkedIn Projects description

**DataGuard Clinical | Clinical Research Data Quality**

I developed DataGuard Clinical as a portfolio project applying my Molecular Biology and Genetics background to clinical research data workflows. The application imports CSV and Excel visit extracts, validates them against configurable rules, and gives reviewers a severity-filtered dashboard with record-level findings. It compares follow-up runs with a baseline and tracks completed validations, comparisons, and report generation in SQLite.

The 30-record synthetic reference dataset produced all six expected findings in both CSV and Excel. The clean control produced zero findings, and one targeted correction closed exactly one finding. The project uses Python, Pandas, FastAPI, SQLite, Docker, and GitHub Actions.

**Skills:** Clinical Research Data, Data Quality, Python, Pandas, FastAPI, SQLite, pytest, Docker

## Evidence for applications

- [Reproducible results](VERIFICATION.md)
- [Browser demo and screenshots](DEMO.md)
- [Technical decisions and scope](TECHNICAL.md)
- [Verified GitHub Actions run](https://github.com/ploidi/DataGuardClinical/actions/runs/52252980218)
- [GitHub profile](https://github.com/ploidi)
