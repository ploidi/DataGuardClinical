"""Transactional SQLite run snapshots and application audit events."""
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


def timestamp():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Store:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, source TEXT NOT NULL,
                    config TEXT NOT NULL, summary TEXT NOT NULL, findings TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit (
                    sequence INTEGER PRIMARY KEY, created_at TEXT NOT NULL, action TEXT NOT NULL,
                    run_id TEXT NOT NULL REFERENCES runs(id), detail TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS runs_created ON runs(created_at DESC, id DESC);
                CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
                    BEGIN SELECT RAISE(ABORT, 'audit rows are append-only'); END;
                CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
                    BEGIN SELECT RAISE(ABORT, 'audit rows are append-only'); END;
            """)
            connection.execute("INSERT OR IGNORE INTO settings VALUES (?, ?)", ("comparison_key", secrets.token_bytes(32)))
            return connection.execute("SELECT value FROM settings WHERE name = 'comparison_key'").fetchone()["value"]

    @staticmethod
    def append_event(connection, action, run_id, detail):
        connection.execute("INSERT INTO audit(created_at, action, run_id, detail) VALUES (?, ?, ?, ?)",
                           (timestamp(), action, run_id, json.dumps(detail)))

    def event(self, action, run_id, detail):
        with self.connect() as connection:
            self.append_event(connection, action, run_id, detail)

    def save(self, run):
        with self.connect() as connection:
            connection.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?)", (
                run["id"], run["created_at"], run["source"], json.dumps(run["config"]),
                json.dumps(run["summary"]), json.dumps(run["findings"]),
            ))
            self.append_event(connection, "validation.completed", run["id"], {
                "rows": run["summary"]["rows"], "findings": run["summary"]["findings"],
            })

    def get(self, run_id):
        with self.connect() as connection:
            record = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if record is None:
            return None
        return decode(record, ("summary", "config", "findings"))

    def history(self, limit, offset):
        with self.connect() as connection:
            records = connection.execute(
                "SELECT id, created_at, source, summary FROM runs ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [decode(record, ("summary",)) for record in records]

    def audit(self, limit, offset):
        with self.connect() as connection:
            records = connection.execute(
                "SELECT * FROM audit ORDER BY sequence DESC LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
        return [decode(record, ("detail",)) for record in records]


def decode(record, fields):
    result = dict(record)
    for field in fields:
        result[field] = json.loads(result[field])
    return result


def public_finding(item):
    return {field: value for field, value in item.items() if field != "key"}


def compare(before, after):
    if before["config"]["rules"] != after["config"]["rules"] or before["config"]["engine"] != after["config"]["engine"]:
        raise ValueError("Compare runs that used the same rule configuration and engine version.")
    earlier = {item["key"]: item for item in before["findings"]}
    later = {item["key"]: item for item in after["findings"]}
    return {
        "before": before["summary"], "after": after["summary"],
        "closed": [public_finding(item) for key, item in earlier.items() if key not in later],
        "opened": [public_finding(item) for key, item in later.items() if key not in earlier],
        "persistent": [
            {**public_finding(item), "before_row": earlier[key]["row"]}
            for key, item in later.items() if key in earlier
        ],
        "position_fallback": bool(before["summary"]["identity_fallback_rows"] or after["summary"]["identity_fallback_rows"]),
    }
