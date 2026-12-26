"""Optional local-LLM step (Ollama). The app works without it."""
from __future__ import annotations

import json
import re

import requests

MAX_INPUT_CHARS = 6000

INSTRUCTIONS = """You are a technical-support troubleshooting assistant.
Diagnose the problem using ONLY the INPUT and KNOWN ISSUES below.

Rules:
1. Every hypothesis must cite 1-3 evidence quotes copied EXACTLY, character for character, from the INPUT. Never paraphrase a quote.
2. If the input does not contain enough information, give a low-confidence hypothesis and list the missing information under next_checks.
3. Only cite kb_ids that appear in KNOWN ISSUES.
4. Reply with JSON only, in this shape:
{"hypotheses": [{"cause": "...", "confidence": "high|medium|low", "evidence": ["exact quote"], "kb_ids": ["KB-000"], "next_checks": ["..."]}]}
Give at most 3 hypotheses, most likely first."""


class OllamaClient:
    def __init__(self, model: str = "llama3.2", host: str = "http://localhost:11434", timeout: int = 120):
        self.model, self.host, self.timeout = model, host.rstrip("/"), timeout

    def generate(self, prompt: str) -> str:
        resp = requests.post(
            f"{self.host}/api/generate",
            json={"model": self.model, "prompt": prompt, "stream": False, "format": "json",
                  "options": {"temperature": 0.1}},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json().get("response", "")


def _clip(text: str) -> str:
    if len(text) <= MAX_INPUT_CHARS:
        return text
    half = MAX_INPUT_CHARS // 2
    return text[:half] + "\n...[truncated]...\n" + text[-half:]


def build_prompt(raw_text: str, ev, matches) -> str:
    kb_block = "\n".join(
        f"- {m.issue['id']}: {m.issue['title']} | likely cause: {m.issue['cause']}" for m in matches
    ) or "(none matched)"
    signals = json.dumps({k: v for k, v in ev.to_dict().items() if k != "key_lines" and v}, indent=None)
    return (
        f"{INSTRUCTIONS}\n\nINPUT:\n<<<\n{_clip(raw_text)}\n>>>\n\n"
        f"EXTRACTED SIGNALS: {signals}\n\nKNOWN ISSUES:\n{kb_block}\n"
    )


def parse_llm_json(text: str) -> dict:
    try:
        return json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError("no JSON object in model output")
        return json.loads(m.group(0))
