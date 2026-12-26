"""Command-line interface:  python -m troubleshooter.cli samples/express_mongo.log"""
from __future__ import annotations

import argparse
import json
import sys

from .kb import KnowledgeBase
from .llm import OllamaClient
from .pipeline import analyze

ICON = {"verified": "[VERIFIED]", "partial": "[PARTIAL]", "unsupported": "[UNSUPPORTED]"}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Diagnose an error log or API response.")
    p.add_argument("file", help="path to a log/JSON file, or - for stdin")
    p.add_argument("--llm", action="store_true", help="use a local Ollama model (default: rules only)")
    p.add_argument("--model", default="llama3.2")
    p.add_argument("--host", default="http://localhost:11434")
    p.add_argument("--json", action="store_true", help="print the raw report as JSON")
    args = p.parse_args(argv)

    text = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()
    llm = OllamaClient(args.model, args.host) if args.llm else None
    report = analyze(text, KnowledgeBase(), llm)

    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    print(f"Mode: {report['mode']}")
    for n in report["notes"]:
        print(f"Note: {n}")
    for i, h in enumerate(report["hypotheses"], 1):
        print(f"\n{i}. {ICON[h['verdict']]} ({h['confidence']} confidence) {h['cause']}")
        for e in h["evidence"]:
            print(f"   {'ok ' if e['supported'] else 'MISSING'} evidence: {e['quote']}")
        for c in h["next_checks"]:
            print(f"   - check: {c}")
        for n in h["notes"]:
            print(f"   ! {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
