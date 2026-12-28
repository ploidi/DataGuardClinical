"""Deterministic, declarative field and cross-field validation."""
import hmac
import json
import math
import re
from collections import Counter
from datetime import date
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

VERSION = "1"
FIELDS = ("subject_id", "visit_id", "start_date", "end_date", "age", "status", "consent")
SEVERITIES = ("critical", "high", "medium", "low")
MAX_FINDINGS = 50_000


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")
    kind: Literal["required", "unique", "date", "number", "range", "allowed", "date_order", "implies"]
    severity: Literal["critical", "high", "medium", "low"]
    field: str = Field(pattern=r"^[A-Za-z_][A-Za-z_0-9]{0,39}$")
    other: str | None = Field(None, pattern=r"^[A-Za-z_][A-Za-z_0-9]{0,39}$")
    minimum: float | None = None
    maximum: float | None = None
    values: list[str] | None = Field(None, min_length=1, max_length=30)
    when: str | None = Field(None, min_length=1, max_length=80)
    then: str | None = Field(None, min_length=1, max_length=80)

    @model_validator(mode="after")
    def check_options(self):
        required = {
            "range": {"minimum", "maximum"}, "allowed": {"values"},
            "date_order": {"other"}, "implies": {"other", "when", "then"},
        }.get(self.kind, set())
        supplied = {name for name in ("minimum", "maximum", "values", "other", "when", "then")
                    if getattr(self, name) is not None}
        if required != supplied:
            raise ValueError("Rule options must match the rule kind.")
        if self.kind == "range" and (
            not math.isfinite(self.minimum) or not math.isfinite(self.maximum) or self.minimum > self.maximum
        ):
            raise ValueError("Provide finite, ordered range bounds.")
        for value in [*(self.values or []), self.when, self.then]:
            if value is not None and (not value.strip() or len(value) > 80 or not value.isprintable()):
                raise ValueError("Rule values must be meaningful printable text up to 80 characters.")
        return self


def default(rule_id, kind, field, severity, **options):
    return Rule(id=rule_id, kind=kind, field=field, severity=severity, **options)


DEFAULT_RULES = (
    default("subject-required", "required", "subject_id", "critical"),
    default("visit-required", "required", "visit_id", "critical"),
    default("start-required", "required", "start_date", "high"),
    default("end-required", "required", "end_date", "high"),
    default("unique-visit", "unique", "visit_id", "high"),
    default("start-date-type", "date", "start_date", "high"),
    default("end-date-type", "date", "end_date", "high"),
    default("date-order", "date_order", "start_date", "high", other="end_date"),
    default("age-number", "number", "age", "medium"),
    default("age-range", "range", "age", "medium", minimum=18.0, maximum=85.0),
    default("status-allowed", "allowed", "status", "low", values=["Scheduled", "Completed", "Withdrawn"]),
    default("consent-allowed", "allowed", "consent", "medium", values=["Yes", "No"]),
    default("completed-consent", "implies", "status", "critical", other="consent", when="Completed", then="Yes"),
)

MESSAGES = {
    "required": "A required value is missing.",
    "unique": "This value repeats an earlier record.",
    "date": "Use a valid calendar date in YYYY-MM-DD format.",
    "number": "A finite numeric value is required.",
    "range": "The number is outside the configured inclusive range.",
    "allowed": "The value is outside the configured set.",
    "date_order": "The start date occurs after the end date.",
    "implies": "The conditional requirement is unmet.",
}


def iso_date(value):
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def failing(rule, values, dates, numbers):
    column = values[rule.field]
    present = column.ne("")
    if rule.kind == "required":
        return ~present
    if rule.kind == "unique":
        return present & column.duplicated()
    if rule.kind == "allowed":
        return present & ~column.isin(rule.values)
    if rule.kind == "implies":
        return column.eq(rule.when) & values[rule.other].ne(rule.then)
    if rule.kind == "date":
        return present & dates[rule.field].isna()
    if rule.kind == "date_order":
        return pd.Series(
            [start is not None and end is not None and start > end
             for start, end in zip(dates[rule.field], dates[rule.other])],
            index=column.index,
        )
    numeric = numbers[rule.field]
    if rule.kind == "number":
        return present & numeric.isna()
    return numeric.notna() & ~numeric.between(rule.minimum, rule.maximum)


def validate(frame, rules, key):
    values = frame.reset_index(drop=True).apply(lambda column: column.str.strip())
    fields = {field for rule in rules for field in (rule.field, rule.other) if field}
    missing = fields.difference(values.columns)
    if missing:
        raise ValueError("Map the fields used by the active rules: " + ", ".join(sorted(missing)))
    dates = {field: values[field].map(iso_date) for rule in rules
             for field in (rule.field, rule.other)
             if field and rule.kind in {"date", "date_order"}}
    numbers = {}
    for field in {rule.field for rule in rules if rule.kind in {"number", "range"}}:
        numeric = pd.to_numeric(values[field], errors="coerce")
        numbers[field] = numeric.mask(numeric.isin([float("inf"), float("-inf")]))
    identities = values["visit_id"].tolist() if "visit_id" in values else [""] * len(values)
    counts = Counter(identities)
    findings = []
    for rule in rules:
        mask = failing(rule, values, dates, numbers)
        for index in mask.index[mask]:
            row = int(index) + 1
            identity = identities[index]
            stable = bool(identity and counts[identity] == 1)
            token = ["visit", identity] if stable else ["position", row]
            digest = hmac.digest(key, json.dumps([rule.id, token]).encode(), "sha256").hex()
            findings.append({
                "row": row, "rule_id": rule.id, "severity": rule.severity,
                "fields": [field for field in (rule.field, rule.other) if field],
                "message": MESSAGES[rule.kind], "stable": stable, "key": digest,
            })
            if len(findings) > MAX_FINDINGS:
                raise ValueError("The run exceeds 50,000 findings. Split the extract or narrow the rules.")
    findings.sort(key=lambda item: (item["row"], item["rule_id"]))
    affected = len({item["row"] for item in findings})
    severity = Counter(item["severity"] for item in findings)
    return findings, {
        "rows": len(values), "affected": affected, "findings": len(findings),
        "pass_rate": round(100 * (len(values) - affected) / len(values), 2),
        "severity": {name: severity[name] for name in SEVERITIES},
        "identity_fallback_rows": sum(not value or counts[value] > 1 for value in identities),
    }
