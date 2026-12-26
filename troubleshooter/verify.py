"""Verification layer: never accept a model's claim at face value.

A hypothesis is 'verified' only if every evidence quote it cites really appears
in the input (or in the signal lines extracted from it), and every KB id it cites exists."""
from __future__ import annotations

import re

MIN_QUOTE_CHARS = 6
MAX_HYPOTHESES = 5


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def quote_supported(quote, corpus_norm: str) -> bool:
    q = _norm(quote)
    return len(q) >= MIN_QUOTE_CHARS and q in corpus_norm


def verify_hypotheses(items, corpus: str, kb, matches) -> list:
    corpus_norm = _norm(corpus)
    retrieved = {m.issue["id"] for m in matches}
    known = kb.ids()
    out = []
    for item in (items or [])[:MAX_HYPOTHESES]:
        if not isinstance(item, dict) or not str(item.get("cause", "")).strip():
            continue
        notes = []
        quotes = item.get("evidence") or []
        if isinstance(quotes, str):
            quotes = [quotes]
        evidence = [{"quote": str(q), "supported": quote_supported(q, corpus_norm)} for q in quotes][:3]

        if not evidence:
            verdict = "unsupported"
            notes.append("No evidence was cited.")
        else:
            ok = sum(e["supported"] for e in evidence)
            verdict = "verified" if ok == len(evidence) else ("partial" if ok else "unsupported")
            if ok < len(evidence):
                notes.append(f"{len(evidence) - ok} quoted line(s) were not found in the input.")

        kb_ids = []
        raw_ids = item.get("kb_ids") or []
        for kid in raw_ids if isinstance(raw_ids, list) else []:
            if kid not in known:
                notes.append(f"Cited unknown knowledge-base id {kid}; dropped.")
            else:
                kb_ids.append(kid)
                if kid not in retrieved:
                    notes.append(f"{kid} exists but was not among the retrieved matches.")

        confidence = str(item.get("confidence", "low")).lower()
        if confidence not in {"high", "medium", "low"}:
            confidence = "low"
        if verdict == "unsupported":
            confidence = "low"
        elif verdict == "partial" and confidence == "high":
            confidence = "medium"

        checks = item.get("next_checks") or []
        out.append({
            "cause": str(item["cause"]).strip(),
            "confidence": confidence,
            "evidence": evidence,
            "kb_ids": kb_ids,
            "next_checks": [str(c) for c in checks][:6] if isinstance(checks, list) else [],
            "verdict": verdict,
            "notes": notes,
            "source": item.get("source", "llm"),
        })
    return out
