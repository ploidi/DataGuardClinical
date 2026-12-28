import json
from pathlib import Path

import pytest

from app.engine import DEFAULT_RULES, validate
from app.ingest import read_table

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.mark.parametrize("name, expected", [
    ("visits_seeded.csv", json.loads((DATA / "expected_seeded.json").read_text())),
    ("visits_seeded.xlsx", json.loads((DATA / "expected_seeded.json").read_text())),
    ("visits_clean.csv", []),
])
def test_reference_contract(name, expected):
    frame = read_table((DATA / name).read_bytes(), name)
    findings, _ = validate(frame, DEFAULT_RULES, b"test-key")
    assert [[item["row"], item["rule_id"]] for item in findings] == expected


def test_type_range_date_and_logic_are_distinct():
    frame = read_table((
        "subject_id,visit_id,start_date,end_date,age,status,consent\n"
        "S,A,2025-02-30,2025-01-01,NaN,Completed,No\n"
        "S,B,2025-02-02,2025-02-01,121,Unknown,Unknown\n"
        ",B,2025-02-01,2025-02-01,31,Scheduled,Yes\n"
    ).encode(), "test.csv")
    findings, _ = validate(frame, DEFAULT_RULES, b"test-key")
    assert [(item["row"], item["rule_id"]) for item in findings] == [
        (1, "age-number"), (1, "completed-consent"), (1, "start-date-type"),
        (2, "age-range"), (2, "consent-allowed"), (2, "date-order"), (2, "status-allowed"),
        (3, "subject-required"), (3, "unique-visit"),
    ]


def test_stable_identity_survives_row_reordering():
    from app.store import compare

    frame = read_table((DATA / "visits_clean.csv").read_bytes(), "test.csv")
    frame.loc[3, "subject_id"] = ""
    config = {"rules": [], "engine": "1"}
    findings, summary = validate(frame, DEFAULT_RULES, b"key")
    moved, moved_summary = validate(frame.iloc[::-1], DEFAULT_RULES, b"key")
    result = compare(
        {"findings": findings, "config": config, "summary": summary},
        {"findings": moved, "config": config, "summary": moved_summary},
    )
    assert result["closed"] == result["opened"] == []
    assert result["persistent"][0]["before_row"] == 4
    assert result["persistent"][0]["row"] == 27
