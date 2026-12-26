"""Capture resolved cases so the knowledge grows with every investigation."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def save_case(path, input_text: str, cause: str, human_verdict: str, notes: str = "") -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input": input_text,
        "suggested_cause": cause,
        "human_verdict": human_verdict,   # confirmed | partly | wrong
        "notes": notes,
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def load_cases(path) -> list:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
