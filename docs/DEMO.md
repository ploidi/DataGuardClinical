# DataGuard Clinical demo

![Browser walkthrough from baseline findings to remediation comparison and audit](media/demo.gif)

## 90-second walkthrough

| Time | In the workspace | What to show |
| --- | --- | --- |
| 0–20 s | Select **Run sample**. | Thirty synthetic visits, six findings, 80% pass rate. |
| 20–40 s | Filter by **High** and **date-order**, then open record **#11**. | The rule identifies the two date fields and says the start date is after the end date. |
| 40–70 s | Open **Compare runs** and select **Run one-fix sample**. Compare against the baseline. | The updated extract corrects record #11. One finding closes, five persist, and none open. Pass rate reaches 83.33%. |
| 70–90 s | Open a saved run, download a report, then open **Audit log**. | The run UUID connects the review and the report-generation event. |

The included follow-up changes only the end date for record #11. To demonstrate a manually supplied correction, upload [the one-fix CSV](../data/visits_one_fix.csv) with the same mapping and rule configuration, then select it as the follow-up.

## Command-line reproduction

Start Uvicorn as shown in the [README](../README.md). In another terminal:

```bash
python -m scripts.demo
```

The client submits seeded CSV, one-fix CSV, clean CSV and seeded XLSX to the live server. It checks the record counts, finding counts, and one-fix comparison and returns an error if they differ from the expected results.

## Screenshots

[Validation overview](media/validation-overview.png) · [Baseline versus follow-up](media/compare-runs.png)
