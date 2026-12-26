"""parse -> retrieve (SQL/regex) -> LLM (optional) -> verify."""
from __future__ import annotations

from .llm import build_prompt, parse_llm_json
from .parser import parse
from .verify import verify_hypotheses


def _first_line_with(text: str, needles) -> str | None:
    for line in text.splitlines():
        low = line.lower()
        if any(n and n.lower() in low for n in needles):
            return line.strip()[:300]
    return None


def _rules_hypotheses(text, ev, matches) -> list:
    items = []
    for m in matches[:3]:
        issue = m.issue
        needles = [str(issue.get("status_code") or ""), issue.get("error_code") or ""]
        if issue.get("pattern"):
            import re
            hit = re.search(issue["pattern"], text, re.I)
            needles.append(hit.group(0) if hit else "")
        quote = _first_line_with(text, needles) or (ev.key_lines[0] if ev.key_lines else "")
        items.append({
            "cause": issue["cause"],
            "confidence": "high" if m.score >= 4 else "medium" if m.score >= 2 else "low",
            "evidence": [quote] if quote else [],
            "kb_ids": [issue["id"]],
            "next_checks": issue["checks"],
            "source": "rules",
        })
    return items


def analyze(text: str, kb, llm=None) -> dict:
    ev = parse(text)
    matches = kb.lookup(ev, text)
    corpus = text + "\n" + "\n".join(ev.key_lines)
    notes, hypotheses, mode = [], [], "rules"

    if llm is not None:
        try:
            data = parse_llm_json(llm.generate(build_prompt(text, ev, matches)))
            hypotheses = verify_hypotheses(data.get("hypotheses", []), corpus, kb, matches)
            mode = "llm"
            if not hypotheses:
                notes.append("The model returned no usable hypotheses; showing rule-based results.")
        except Exception as exc:  # network down, bad JSON, etc.
            notes.append(f"LLM step failed ({type(exc).__name__}: {exc}); showing rule-based results.")

    if not hypotheses:
        mode = "rules"
        hypotheses = verify_hypotheses(_rules_hypotheses(text, ev, matches), corpus, kb, matches)
    if not hypotheses:
        notes.append("No known issue matched. Paste more of the log (the lines around the first error).")

    return {
        "mode": mode,
        "signals": ev.to_dict(),
        "kb_matches": [m.to_dict() for m in matches],
        "hypotheses": hypotheses,
        "notes": notes,
    }
