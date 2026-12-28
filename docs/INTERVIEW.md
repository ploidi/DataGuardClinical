# Technical interview preparation

## 45-second project introduction

“I built DataGuard Clinical to answer a practical question from clinical data review. When an extract has problems, which records failed which rules, and which findings close after a correction? The workspace imports CSV or Excel, maps the source columns, and uses Pandas to evaluate declarative rules. FastAPI serves the review dashboard, and SQLite stores the validation snapshot and audit events. I verified the result against a hand-written expected findings manifest. The seeded fixture has six expected findings across 30 visits, the clean control has zero, and a targeted date correction closes one finding.”

## Questions and sample answers

**What happens if a duplicate visit also has a missing subject ID?**

“I evaluate requiredness and uniqueness independently. The subject ID rule flags the missing value. The duplicate rule looks at the visit ID, and for an exact match it flags the later occurrence. If both predicates fail, I return two findings with separate rule IDs and severities against the same record. The dashboard counts two findings and one affected record. When the visit ID itself is absent, the required visit rule reports it and uniqueness skips the blank key. I test a missing subject ID and a repeated visit ID in the same record.”

**How do you distinguish malformed dates from reversed dates?**

“I parse ISO calendar dates and surface invalid or impossible values with a date-type finding. Date order runs only when both dates parse. A malformed endpoint produces a type finding, and two valid dates with a reversed interval produce a date-order finding. This keeps remediation instructions specific.”

**Why Pandas, FastAPI, and SQLite?**

“Pandas gives me column-oriented masks and predictable duplicate detection. FastAPI defines a small API that both the browser and an independent demo client can call. SQLite makes local history easy to reproduce and lets the run snapshot and completion event commit together. I use SQL to retrieve recent events and JSON inside each run to preserve the exact effective rule set.”

**How do you compare rows after the file is reordered?**

“I derive a keyed comparison identifier from the rule ID and a unique canonical visit ID, so the same issue can move rows and remain persistent. The UI shows the before and after positions. When records have missing or duplicate visit IDs, matching uses positions and the UI calls out the limitation. A production design for multiple studies would need an explicit study scope and a reliable business key.”

**What makes the audit useful?**

“It records completion, comparison, and report-generation events with UTC timestamps and run UUIDs. The completion event and run share a transaction, and SQLite triggers reject ordinary updates and deletions of audit rows. The database owner can still modify the database and schema, so I describe it as an application audit trail.”

**How did you validate the security-related behavior?**

“I tested malformed inputs, unsupported workbook shapes, formulas, upload limits, cross-origin checks, and report sanitization. Raw patient data is outside the project scope. The included records are synthetic, and report metadata excludes source cell values and original file names.”

**What would you demonstrate live?**

“Run the sample and open record #11. I expect six findings overall. Compare the one-fix run against the baseline and point out one closed date-order finding and five persistent findings. Then show the expected-pair test and explain positional matching for repeated or missing visit IDs.”

## Evidence to keep ready

- [Expected finding manifest](../data/expected_seeded.json) and [engine tests](../tests/test_engine.py)
- [HTTP integration tests](../tests/test_api.py) and [local verification results](VERIFICATION.md)
- [Change comparison screenshot](media/compare-runs.png)
