"""Known-issues knowledge base stored in SQLite and queried with SQL.

Status codes and error codes are matched with SQL; free-text patterns
(e.g. 'ModuleNotFoundError') are matched with regex in Python."""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from .parser import Evidence

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "known_issues.json"
SCORES = {"error_code": 4, "pattern": 5, "status_code": 2}


@dataclass
class Match:
    issue: dict
    score: int = 0
    reasons: list = field(default_factory=list)

    def to_dict(self):
        return {"id": self.issue["id"], "title": self.issue["title"], "score": self.score, "reasons": self.reasons}


class KnowledgeBase:
    def __init__(self, path: Path | str = DEFAULT_PATH):
        # check_same_thread=False so the Streamlit UI can reuse one instance
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            """CREATE TABLE known_issues (
                id TEXT PRIMARY KEY, title TEXT, category TEXT,
                status_code INTEGER, error_code TEXT, pattern TEXT,
                cause TEXT, checks TEXT, fix TEXT)"""
        )
        for item in json.loads(Path(path).read_text(encoding="utf-8")):
            self.conn.execute(
                "INSERT INTO known_issues VALUES (?,?,?,?,?,?,?,?,?)",
                (item["id"], item["title"], item["category"], item.get("status_code"),
                 item.get("error_code"), item.get("pattern"), item["cause"],
                 json.dumps(item["checks"]), item["fix"]),
            )
        self.conn.commit()

    @staticmethod
    def _row(row) -> dict:
        d = dict(row)
        d["checks"] = json.loads(d["checks"])
        return d

    def ids(self) -> set:
        return {r["id"] for r in self.conn.execute("SELECT id FROM known_issues")}

    def get(self, issue_id: str):
        row = self.conn.execute("SELECT * FROM known_issues WHERE id = ?", (issue_id,)).fetchone()
        return self._row(row) if row else None

    def lookup(self, ev: Evidence, raw_text: str, limit: int = 5) -> list:
        found: dict = {}

        def add(row, kind, detail):
            m = found.setdefault(row["id"], Match(issue=self._row(row)))
            m.score += SCORES[kind]
            m.reasons.append(f"{kind}: {detail}")

        if ev.status_codes:
            q = ",".join("?" * len(ev.status_codes))
            for row in self.conn.execute(f"SELECT * FROM known_issues WHERE status_code IN ({q})", ev.status_codes):
                add(row, "status_code", row["status_code"])
        if ev.error_codes:
            q = ",".join("?" * len(ev.error_codes))
            for row in self.conn.execute(f"SELECT * FROM known_issues WHERE error_code IN ({q})", ev.error_codes):
                add(row, "error_code", row["error_code"])
        for row in self.conn.execute("SELECT * FROM known_issues WHERE pattern IS NOT NULL"):
            m = re.search(row["pattern"], raw_text, re.I)
            if m:
                add(row, "pattern", m.group(0))

        ranked = sorted(found.values(), key=lambda m: (-m.score, m.issue["id"]))
        return ranked[:limit]
