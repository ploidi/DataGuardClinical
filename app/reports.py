"""Metadata-only reports with safe spreadsheet text and paginated PDF layout."""
import csv
import io
import json

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from app.store import public_finding


def spreadsheet_text(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
    ):
        return "'" + value
    return value


def export(run, format_name):
    findings = [public_finding(item) for item in run["findings"]]
    if format_name == "json":
        document = {field: run[field] for field in ("id", "created_at", "source", "summary")}
        document["engine_version"] = run["config"]["engine"]
        document["findings"] = findings
        return json.dumps(document, indent=2).encode(), "application/json"
    if format_name == "csv":
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(["row", "rule_id", "severity", "fields", "message", "stable_identity"])
        for item in findings:
            writer.writerow(map(spreadsheet_text, (
                item["row"], item["rule_id"], item["severity"], " | ".join(item["fields"]), item["message"], item["stable"],
            )))
        return stream.getvalue().encode("utf-8-sig"), "text/csv"
    return pdf_report(run, findings), "application/pdf"


def pdf_report(run, findings):
    output = io.BytesIO()
    pdf = Canvas(output, pagesize=A4, pageCompression=1)
    pdf.setTitle("DataGuard Clinical | Validation report")
    width, height = A4
    summary = run["summary"]
    page_size = 24
    pages = max(1, (len(findings) + page_size - 1) // page_size)
    navy = HexColor("#14283c")
    teal = HexColor("#087c71")
    muted = HexColor("#4b6275")
    for page in range(pages):
        pdf.setFillColor(navy)
        pdf.rect(0, height - 132, width, 132, fill=1, stroke=0)
        pdf.setFillColor(white)
        pdf.setFont("Helvetica-Bold", 23)
        pdf.drawString(44, height - 51, "DataGuard Clinical")
        pdf.setFont("Helvetica", 13)
        pdf.drawString(44, height - 75, "Validation report")
        pdf.setFont("Helvetica", 9)
        pdf.drawString(44, height - 100, f"Run {run['id']}  |  {run['created_at'][:19]} UTC")
        pdf.setFillColor(teal)
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(44, height - 161, (
            f"{summary['rows']:,} records    {summary['findings']:,} findings    "
            f"{summary['affected']:,} affected    {summary['pass_rate']:g}% passed"
        ))
        y = height - 194
        pdf.setFont("Helvetica-Bold", 9)
        for label, position in (("RECORD", 44), ("SEVERITY", 106), ("RULE", 175), ("DETAIL", 343)):
            pdf.drawString(position, y, label)
        y -= 22
        pdf.setFont("Helvetica", 8)
        subset = findings[page * page_size:(page + 1) * page_size]
        if not subset:
            pdf.drawString(44, y, "No findings in this run.")
        for index, item in enumerate(subset):
            if index % 2 == 0:
                pdf.setFillColor(HexColor("#edf4f5"))
                pdf.rect(40, y - 7, width - 80, 20, fill=1, stroke=0)
            pdf.setFillColor(navy)
            pdf.drawString(44, y, str(item["row"]))
            pdf.drawString(106, y, item["severity"].title())
            rule_id = item["rule_id"]
            fit = min(8, 160 / stringWidth(rule_id, "Helvetica", 1))
            pdf.setFont("Helvetica", fit)
            pdf.drawString(175, y, rule_id)
            pdf.setFont("Helvetica", 8)
            pdf.drawString(343, y, item["message"])
            y -= 23
        pdf.setFillColor(muted)
        pdf.drawString(44, 35, "Synthetic-data workspace | Source cell values omitted")
        pdf.drawRightString(width - 44, 35, f"Page {page + 1} of {pages}")
        pdf.showPage()
    pdf.save()
    return output.getvalue()
