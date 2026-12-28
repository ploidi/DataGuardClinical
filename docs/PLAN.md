# Development plan

The direct project request defines scope. The attached blueprint supplies a 30-row reference fixture, a six-finding acceptance target, later-occurrence duplicate semantics, an explicit mapping workflow, and a correction demo. Its Streamlit proposal and deferred Excel scope are superseded by the requested FastAPI application and CSV/Excel support. Role-based access is outside the synthetic, local-first deployment.

| Stage | Work | Acceptance |
| --- | --- | --- |
| 1. Define the reference contract | Generate independent clean, seeded, and one-fix datasets. Store a manually specified finding manifest. | Seeded run matches all six expected rule/row pairs. The clean run returns zero. |
| 2. Build ingestion and validation | Bound file dimensions, validate CSV/XLSX structure, map canonical fields, evaluate declarative rules with Pandas. | Missing, duplicate, type, range, date and logical errors are distinguishable. |
| 3. Persist and compare | Store versioned rules, mappings, summaries and findings in SQLite. Assign stable comparison keys to canonical visit IDs. | A reordered dataset compares correctly when identity is unambiguous. One correction closes exactly one finding. |
| 4. Build review workspace | Implement upload, mapping, rule editing, severity and rule filters, record details, run history, audit and exports. | Complete the reference workflow from the browser. CSV, JSON and PDF downloads contain finding metadata. |
| 5. Verify and package | Run unit/API integration tests and a browser smoke test. Add Docker, CI and portfolio evidence. | A reviewer can reproduce the workflow from a fresh install and inspect measured results and limitations. |

## Architecture

```text
Browser workspace → FastAPI → bounded CSV/XLSX ingestion → Pandas DataFrame
                         ├─ declarative rule engine → findings and summary
                         ├─ SQLite → run snapshots and append-only app events
                         ├─ comparison → opened, closed, persistent findings
                         └─ JSON / spreadsheet-safe CSV / PDF reports
```

The UI and API share one origin. The browser sends a file for header inspection and again for submission. Mapping and rule settings are captured in the run snapshot. Source files and cell values are not written into SQLite or included in reports. Comparison stores derived, keyed finding identities and suppresses comparisons between incompatible validation configurations. Stable, unique visit IDs are necessary for reliable row-level comparisons. A row-number fallback is shown with a limitation when identity is unavailable.

The full workflow is for local, synthetic data. It has no application login, multi-user boundary, or independently tamper-evident audit trail. The local database and comparison key require filesystem protection.
