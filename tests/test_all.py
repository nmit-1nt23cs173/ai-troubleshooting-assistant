import json

import pytest

from troubleshooter.cases import load_cases, save_case
from troubleshooter.kb import KnowledgeBase
from troubleshooter.parser import parse
from troubleshooter.pipeline import analyze
from troubleshooter.verify import quote_supported, verify_hypotheses


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase()


# ---- parser ----
def test_parser_axios_status_and_code():
    ev = parse("Error: Request failed with status code 404\nError: connect ECONNREFUSED 127.0.0.1:5000")
    assert 404 in ev.status_codes
    assert "ECONNREFUSED" in ev.error_codes


def test_parser_access_log_and_endpoint():
    ev = parse('10.0.0.1 - "POST /api/chat HTTP/1.1" 500 12')
    assert ev.status_codes == [500]
    assert "POST /api/chat" in ev.endpoints


def test_parser_json_body():
    ev = parse('{"status": 429, "error": {"message": "Rate limit exceeded"}}')
    assert ev.is_json and 429 in ev.status_codes
    assert any("Rate limit exceeded" in line for line in ev.key_lines)


def test_parser_ignores_plain_numbers():
    assert parse("processed 2023 records in 4500 ms").status_codes == []


# ---- knowledge base (SQL + regex) ----
def test_kb_status_lookup(kb):
    text = "status: 429"
    top = kb.lookup(parse(text), text)[0]
    assert top.issue["id"] == "KB-004"


def test_kb_pattern_lookup(kb):
    text = "ModuleNotFoundError: No module named 'pandas'"
    assert kb.lookup(parse(text), text)[0].issue["id"] == "KB-016"


def test_kb_specific_beats_generic(kb):
    text = "MongoServerSelectionError: connect ECONNREFUSED 127.0.0.1:27017"
    assert kb.lookup(parse(text), text)[0].issue["id"] == "KB-015"


# ---- verification ----
def test_quote_supported_ignores_whitespace_and_case():
    assert quote_supported("connect  ECONNREFUSED\n127.0.0.1", "error: connect econnrefused 127.0.0.1:27017")


def test_verify_flags_made_up_quote(kb):
    text = "Error: connect ECONNREFUSED 127.0.0.1:27017"
    items = [{"cause": "DB down", "confidence": "high",
              "evidence": ["connect ECONNREFUSED 127.0.0.1:27017", "OutOfMemoryError: heap space"],
              "kb_ids": ["KB-009", "KB-999"]}]
    h = verify_hypotheses(items, text, kb, kb.lookup(parse(text), text))[0]
    assert h["verdict"] == "partial" and h["confidence"] == "medium"
    assert h["kb_ids"] == ["KB-009"]
    assert any("KB-999" in n for n in h["notes"])


def test_verify_no_evidence_is_unsupported(kb):
    h = verify_hypotheses([{"cause": "guess", "confidence": "high", "evidence": []}], "x", kb, [])[0]
    assert h["verdict"] == "unsupported" and h["confidence"] == "low"


# ---- pipeline ----
class FakeLLM:
    def __init__(self, reply):
        self.reply = reply

    def generate(self, prompt):
        assert "INPUT:" in prompt and "KNOWN ISSUES" in prompt
        return self.reply


def test_pipeline_rules_mode(kb):
    r = analyze("POST /api/chat HTTP/1.1 503", kb)
    assert r["mode"] == "rules" and r["hypotheses"][0]["verdict"] == "verified"


def test_pipeline_llm_hallucination_is_caught(kb):
    reply = json.dumps({"hypotheses": [{"cause": "Disk is full", "confidence": "high",
                                        "evidence": ["No space left on device"], "kb_ids": []}]})
    r = analyze("POST /api/chat HTTP/1.1 503", kb, FakeLLM(reply))
    assert r["mode"] == "llm"
    assert r["hypotheses"][0]["verdict"] == "unsupported"
    assert r["hypotheses"][0]["confidence"] == "low"


def test_pipeline_llm_failure_falls_back(kb):
    class Broken:
        def generate(self, prompt):
            raise ConnectionError("ollama not running")
    r = analyze("status: 429", kb, Broken())
    assert r["mode"] == "rules" and r["hypotheses"] and any("LLM step failed" in n for n in r["notes"])


def test_pipeline_bad_json_falls_back(kb):
    r = analyze("status: 429", kb, FakeLLM("not json at all"))
    assert r["mode"] == "rules"


def test_pipeline_unknown_input(kb):
    r = analyze("hello world", kb)
    assert r["hypotheses"] == [] and r["notes"]


# ---- cases ----
def test_cases_roundtrip(tmp_path):
    f = tmp_path / "cases.jsonl"
    save_case(f, "status: 429", "rate limit", "confirmed", "added backoff")
    cases = load_cases(f)
    assert len(cases) == 1 and cases[0]["human_verdict"] == "confirmed"
