"""Generate three deterministic synthetic visit extracts and an XLSX mirror."""
import csv
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

DATA = Path(__file__).resolve().parents[1] / "data"
FIELDS = ("subject_id", "visit_id", "start_date", "end_date", "age", "status", "consent")


def generate():
    DATA.mkdir(exist_ok=True)
    clean = []
    for index in range(30):
        start = date(2025, 1, 6) + timedelta(days=index * 3)
        clean.append(dict(zip(FIELDS, (
            f"SYN-{index // 3 + 1:03}", f"V-{index + 1:03}", start.isoformat(),
            (start + timedelta(days=index % 3)).isoformat(),
            24 + (index // 3 * 7) % 46, "Completed" if index % 7 else "Scheduled", "Yes",
        ))))
    seeded = [record.copy() for record in clean]
    seeded[4] = seeded[3].copy()
    for position in (7, 13):
        seeded[position]["subject_id"] = ""
    for position in (10, 18, 26):
        start = date.fromisoformat(seeded[position]["start_date"])
        seeded[position]["end_date"] = (start - timedelta(days=1)).isoformat()
    corrected = [record.copy() for record in seeded]
    corrected[10]["end_date"] = clean[10]["end_date"]

    for name, records in (("seeded", seeded), ("one_fix", corrected), ("clean", clean)):
        with (DATA / f"visits_{name}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Synthetic visits"
    sheet.append(FIELDS)
    for record in seeded:
        sheet.append([record[field] for field in FIELDS])
    workbook.save(DATA / "visits_seeded.xlsx")


if __name__ == "__main__":
    generate()
