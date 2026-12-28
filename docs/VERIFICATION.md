# Verified test results

These results were observed locally on macOS arm64 with Python 3.14.6, SQLite 3.53.3, pytest 9.2.0, and Chromium. A fresh virtual environment installed the declared dependencies successfully and returned **26 passing tests**. Dependency checks found no conflicts.

## Synthetic acceptance results

| Input | Records | Expected findings | Observed findings | Records passed |
| --- | ---: | ---: | ---: | ---: |
| Seeded CSV | 30 | 6 | 6 | 80% |
| Seeded XLSX | 30 | 6 | 6 | 80% |
| One-fix CSV | 30 | 5 | 5 | 83.33% |
| Clean CSV | 30 | 0 | 0 | 100% |

The seeded fixture matched all six expected record/rule pairs in both encodings. It identified one later duplicate, two missing subject IDs, and three reversed date intervals. The clean control produced zero findings across 30 records. On these fixtures, the seeded result had 6 true positives, 0 false positives, and 0 false negatives. These measurements describe the defined scenarios and their active rules.

The live HTTP comparison closed **record #11 / date-order**, left five findings persistent, and opened zero. The unit suite also covered numeric, date type, allowed-value, and conditional-logic errors separately, and verified finding identity after reordering.

## Evidence and reproduction

```text
$ python -m pip check
No broken requirements found.
$ python -m pytest -q
..........................                                               [100%]
26 passed
$ python -m scripts.demo
Seeded CSV   30 records | 6 findings | 80% pass
One-fix CSV  30 records | 5 findings | 83.33% pass
Clean CSV    30 records | 0 findings | 100% pass
Seeded Excel 30 records | 6 findings | 80% pass
Comparison   closed=1 (record 11, date-order) | persistent=5 | opened=0
```

The Chromium smoke test exercised the built-in sample, severity filter, record dialog, PDF download, one-fix comparison, audit, XLSX header mapping, custom severity, and a 390-pixel mobile viewport. The PDF's text and pagination were checked with pypdf, and the downloaded report's page rendering was visually inspected.

The smoke test can be repeated with the local server running:

```bash
npm install --no-save --no-package-lock playwright@1.62.1
npx playwright install chromium
node scripts/browser_smoke.cjs
```

Set `DATAGUARD_CHROME` to use an existing Chromium executable.

## Hosted CI and Docker

GitHub Actions on Ubuntu 26.04 passed all 26 tests, the dependency check, and the JavaScript syntax check. Docker Compose built and started the service. The health endpoint responded, the seeded validation returned six findings, and the same run was retrieved from SQLite after restarting the container.

[Successful GitHub Actions run](https://github.com/ploidi/DataGuardClinical/actions/runs/52252980218)

[Engine tests](../tests/test_engine.py) · [API tests](../tests/test_api.py) · [Browser smoke test](../scripts/browser_smoke.cjs) · [Demo](DEMO.md)
