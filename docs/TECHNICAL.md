# Technical documentation

## Module boundaries

| Module | Responsibility |
| --- | --- |
| `app/ingest.py` | Decode CSV or XLSX, validate dimensions and headers, preserve identifiers as strings, return a Pandas DataFrame. |
| `app/engine.py` | Define and validate rule options, compute masks, build deterministic findings and metrics. |
| `app/store.py` | Initialize SQLite, save transactional snapshots, persist audit events and compare stored finding keys. |
| `app/reports.py` | Export finding metadata in CSV, JSON, and paginated PDF. |
| `app/main.py` | Apply HTTP limits, serve the browser workspace, coordinate API operations. |
| `app/static/` | Same-origin review, configuration, import, comparison, and audit UI. |

## Import contract

- **CSV** uses comma delimiters, a single header record, and UTF-8 with optional BOM. Every data record must match the header width.
- **XLSX** uses one sheet with a header on the first row. Date-only Excel cells become ISO date strings. Use values-only sheets. External workbook links are disabled, and workbook formulas and error cells are rejected.
- Uploads are limited to 5 MiB, 10,000 records, 64 columns, and 512 characters per cell. XLSX containers additionally have an archive entry limit of 128 and an estimated uncompressed cap of 25 MiB.
- A displayed record number is one-based and excludes the header. A multiline CSV record counts once.
- A mapping pairs each canonical field with one source header. A source column can be mapped once. The input must supply a mapped column for every field referenced by the active rules.

## Rule contract

Rules are declarative Pydantic objects. Conditions use a fixed set of operators and never execute an expression. A run may include 1–40 rules with unique IDs and up to 50,000 findings. IDs use lowercase letters, numbers, and hyphens. Custom fields use ASCII identifiers. Active UI edits stay in the tab and apply to future runs. Run history stores an engine version, the mapped canonical fields, and the full effective rule parameters.

| Kind | Options | Behavior |
| --- | --- | --- |
| `required` | None | Flag whitespace-only or empty values. |
| `unique` | None | Flag the later occurrences of a non-empty normalized value. |
| `date` | None | Flag non-empty strings outside ISO YYYY-MM-DD and impossible dates. |
| `number` | None | Flag non-empty values that cannot be interpreted as finite numbers. |
| `range` | `minimum`, `maximum` | Flag finite numbers outside inclusive bounds. |
| `allowed` | `values` | Flag non-empty values outside the allowed set. |
| `date_order` | `other` | Flag start dates later than the end date when both dates parse. |
| `implies` | `when`, `other`, `then` | When the first field matches, require the other field to match its expected value. |

Example rule:

```json
{
  "id": "protocol-age",
  "kind": "range",
  "field": "age",
  "severity": "medium",
  "minimum": 18,
  "maximum": 85
}
```

The engine trims surrounding whitespace and keeps case. Configure a required rule to flag an empty numeric or date value. Keep parsing rules alongside date ordering or range rules so malformed values are surfaced separately. Multiple independent violations on the same record produce multiple findings. Pass rate uses affected records rather than the total number of findings.

## Persistence and comparison

SQLite stores run UUIDs, UTC timestamps, file type, rule snapshots, summary counts, and findings as JSON within each run row. Application audit events use increasing sequence numbers and reference stored runs. Run and completion event are inserted in one transaction. SQLite WAL allows readers to coexist with a writer. Update and delete triggers protect audit rows through ordinary SQL operations. The database owner still controls the file and schema.

The engine derives a keyed digest from each rule ID and the unique normalized visit ID. If the visit ID is unavailable or repeated, the engine uses the one-based position instead. The key is generated at initialization and retained in SQLite so comparisons survive restarts. Neither digests nor visit IDs are returned in finding APIs and exports. Changes to a visit ID, duplication status, or position of ambiguous rows can alter matching. Select two extracts from the same study or review cohort. The application has no cohort registry. The comparison picker pages through run history and retains selected runs as the reviewer changes pages.

## API

The service provides a machine-readable schema at `/openapi.json`. Mutating endpoints accept only their documented input fields. History and audit use `limit` and `offset`. Finding review supports the same paging model plus `severity` and `rule` filters.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Process readiness |
| GET | `/api/schema` | Canonical fields and default rules |
| GET | `/api/examples/{sample}` | Download an included dataset |
| POST | `/api/inspect` | Inspect a multipart `file` |
| POST | `/api/runs` | Validate a multipart `file` with optional `config` JSON containing mapping and rules |
| POST | `/api/demo` | Validate a built-in `sample` with optional rules |
| POST | `/api/rules/check` | Check and normalize a rule set |
| GET | `/api/runs` | List saved run summaries |
| GET | `/api/runs/{id}` | Retrieve a run and filtered findings |
| GET | `/api/compare?before={id}&after={id}` | Retrieve results and record a comparison event |
| GET | `/api/runs/{id}/report/{format}` | Download a report and record a generation event |
| GET | `/api/audit` | Page through audit history |

## Operating boundary

Keep the server bound to loopback. Apply filesystem permissions and use `DATAGUARD_DB` to change the SQLite location. The default is `instance/dataguard.sqlite3`. Protect its database, WAL, and backup files as one logical store. Use SQLite's backup mechanism or shut the process down before copying the database. Configure a retention policy before long-term use. This project has no built-in retention scheduler or encryption at rest.

Uploads are bounded in the HTTP layer and in the parser, with allowed filename extensions and structural parsing. Raw upload bytes are handled transiently in request memory or framework temporary storage. Source filenames, header labels, and cell values are excluded from run snapshots and reports. Use generic rule IDs and settings because user-configured rule parameters are stored in the run snapshot. Generated attachments expose only issue metadata. CSV output adds a text prefix to formula-like cells as defense in depth. Use JSON to transfer the report between programs if spreadsheet behavior is a concern. [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) · [OWASP CSV injection guidance](https://community.owasp.org/attacks/CSV_Injection)

The application is intended for synthetic data on a trusted local computer. Same-origin controls, a restrictive content security policy, and local-host checks harden the dev workspace. Authentication, authorization, independent audit integrity and production threat assessment are outside this portfolio scope.
