import csv
import io
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from pypdf import PdfReader

from app.main import create_app
from app.reports import spreadsheet_text

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def workspace(tmp_path):
    path = tmp_path / "runs.sqlite3"
    with TestClient(create_app(path)) as client:
        yield client, path


def demo(client, sample, **options):
    response = client.post("/api/demo", json={"sample": sample, **options})
    assert response.status_code == 201, response.text
    return response.json()


def upload(client, name, raw, options=None):
    return client.post("/api/runs", files={"file": (name, raw)}, data={"config": json.dumps(options or {})})


def test_upload_filter_mapping_and_report_workflow(workspace):
    client, path = workspace
    raw = (DATA / "visits_seeded.csv").read_bytes().replace(b"subject_id,", b"Patient code,", 1)
    inspected = client.post("/api/inspect", files={"file": ("synthetic.csv", raw)})
    assert inspected.status_code == 200
    info = inspected.json()
    assert info["rows"] == 30
    assert "Patient code" in info["columns"]
    assert upload(client, "visits.csv", raw).status_code == 422
    payload = {"mapping": {**info["mapping"], "subject_id": "Patient code"}}
    submitted = upload(client, "private-name.csv", raw, payload)
    assert submitted.status_code == 201, submitted.text
    run = submitted.json()
    assert run["summary"] == {
        "rows": 30, "affected": 6, "findings": 6, "pass_rate": 80.0,
        "severity": {"critical": 2, "high": 4, "medium": 0, "low": 0},
        "identity_fallback_rows": 2,
    }
    url = "/api/runs/" + run["id"]
    high = client.get(url, params={"severity": "high", "rule": "date-order", "limit": 2}).json()
    assert high["matched"] == 3
    assert [item["row"] for item in high["findings"]] == [11, 19]
    csv_report = client.get(url + "/report/csv")
    json_report = client.get(url + "/report/json")
    pdf_report = client.get(url + "/report/pdf")
    for report in (csv_report, json_report, pdf_report):
        assert report.status_code == 200
        assert report.headers["content-disposition"].startswith("attachment;")
        assert report.headers["cache-control"] == "no-store"
        assert b"SYN-001" not in report.content
        assert b"Patient code" not in report.content
    assert len(list(csv.DictReader(io.StringIO(csv_report.content.decode("utf-8-sig"))))) == 6
    assert "key" not in json_report.json()["findings"][0]
    text = PdfReader(io.BytesIO(pdf_report.content)).pages[0].extract_text()
    assert "DataGuard Clinical" in text and "date-order" in text
    with sqlite3.connect(path) as connection:
        stored = repr(connection.execute("SELECT * FROM runs").fetchall())
        assert all(value not in stored for value in ("SYN-001", "private-name.csv", "Patient code"))
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("DELETE FROM audit")
    assert [event["action"] for event in client.get("/api/audit").json()] == [
        "report.generated", "report.generated", "report.generated", "validation.completed",
    ]


def test_one_fix_clean_comparison_and_restart(workspace):
    client, path = workspace
    before = demo(client, "seeded")
    after = demo(client, "one_fix")
    clean = demo(client, "clean")
    with TestClient(create_app(path)) as restarted:
        assert len(restarted.get("/api/runs").json()) == 3
        result = restarted.get("/api/compare", params={"before": before["id"], "after": after["id"]}).json()
        assert [(item["row"], item["rule_id"]) for item in result["closed"]] == [(11, "date-order")]
        assert len(result["persistent"]) == 5 and result["opened"] == []
        assert result["position_fallback"]
        assert result["before"]["pass_rate"] == 80
        assert result["after"]["pass_rate"] == 83.33
        result = restarted.get("/api/compare", params={"before": after["id"], "after": clean["id"]}).json()
        assert len(result["closed"]) == 5 and result["persistent"] == result["opened"] == []
        assert restarted.get("/api/audit").json()[0]["action"] == "validation.compared"


def test_custom_rules_and_configuration_mismatch(workspace):
    client, _ = workspace
    rules = [{"id": "age-maximum", "kind": "range", "field": "age",
              "minimum": 18, "maximum": 30, "severity": "low"}]
    assert client.post("/api/rules/check", json={"rules": rules}).status_code == 200
    custom = demo(client, "clean", rules=rules)
    assert custom["summary"]["severity"]["low"] > 0
    assert custom["summary"]["severity"]["high"] == 0
    default = demo(client, "clean")
    assert client.get("/api/compare", params={"before": default["id"], "after": custom["id"]}).status_code == 409
    assert client.post("/api/rules/check", json={"rules": rules * 2}).status_code == 422
    assert client.post("/api/rules/check", json={"rules": [{**rules[0], "maximum": 10}]}).status_code == 422


@pytest.mark.parametrize("name, raw", [
    ("data.xls", b"a\n1\n"),
    ("data.xlsx", b"a\n1\n"),
    ("data.csv", b"\xff\xff"),
    ("data.csv", b"a,a\n1,2\n"),
    ("data.csv", b"a,b\n1\n"),
    ("data.csv", b"a\n" + b"a" * 513),
    ("data.csv", b"a\n" + b"x\n" * 10_001),
    ("data.csv", b""),
])
def test_invalid_input(workspace, name, raw):
    client, _ = workspace
    assert upload(client, name, raw).status_code == 422
    assert client.get("/api/runs").json() == []


def test_workbook_formulas_and_multiple_sheets_are_rejected(workspace):
    client, _ = workspace
    workbook = Workbook()
    workbook.active.append(["visit_id"])
    workbook.active.append(["=1+1"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    assert upload(client, "formula.xlsx", buffer.getvalue()).status_code == 422
    workbook.active["A2"] = "V-001"
    workbook.create_sheet()
    buffer = io.BytesIO()
    workbook.save(buffer)
    assert upload(client, "multiple.xlsx", buffer.getvalue()).status_code == 422


def test_body_and_origin_limits(workspace):
    client, _ = workspace
    assert client.post("/api/runs", headers={"content-length": "999999999"}).status_code == 413
    assert client.post("/api/demo", content=iter([b"x" * 30_000] * 2)).status_code == 413
    assert client.post("/api/demo", json={"sample": "seeded"}, headers={"origin": "https://example.com"}).status_code == 403
    assert client.get("/api/runs", headers={"host": "example.com"}).status_code == 400
    assert client.get("/api/runs").json() == []


@pytest.mark.parametrize("text", ["=1", " +1", "-4", "@x", "\tvalue", "＝1", "\rvalue"])
def test_spreadsheet_formula_neutralization(text):
    assert spreadsheet_text(text) == "'" + text


def test_pdf_pagination(workspace):
    client, _ = workspace
    result = upload(client, "synthetic.csv", ("visit_id\n" + "V\n" * 55).encode(), {
        "rules": [{"id": "visit-unique", "kind": "unique", "field": "visit_id", "severity": "high"}],
    })
    assert result.status_code == 201
    report = client.get(f"/api/runs/{result.json()['id']}/report/pdf")
    pages = PdfReader(io.BytesIO(report.content)).pages
    assert len(pages) == 3
    assert "Page 3 of 3" in pages[-1].extract_text()
