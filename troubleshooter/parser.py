"""Extract structured signals (status codes, error codes, exceptions, key lines)
from a raw log or an API response. Pure regex + json: no model involved."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict

STATUS_PATTERNS = [
    re.compile(r'HTTP/\d(?:\.\d)?"?\s+([1-5]\d\d)\b'),                        # access logs
    re.compile(r'\bstatus(?:[ _-]?code)?["\']?\s*[:=]?\s*["\']?([1-5]\d\d)\b', re.I),  # status: 500 / statusCode=500 / status code 404
    re.compile(r"\b(?:GET|POST|PUT|PATCH|DELETE)\s+\S+\s+([1-5]\d\d)\b"),     # GET https://x/y 404
]
ERROR_CODE_RE = re.compile(
    r"\b(ECONNREFUSED|ECONNRESET|ETIMEDOUT|ENOTFOUND|EADDRINUSE|ENOENT|EACCES|EPIPE|E11000)\b"
)
EXCEPTION_RE = re.compile(r"\b([A-Za-z_][\w.]*(?:Error|Exception))\b")
LEVEL_RE = re.compile(r"\b(FATAL|CRITICAL|ERROR|WARN(?:ING)?)\b", re.I)
ENDPOINT_RE = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\s+(\S+)")
USEFUL_JSON_KEYS = {
    "error", "errors", "message", "msg", "code", "status", "statuscode", "status_code",
    "detail", "title", "type", "reason", "retry_after", "retry_after_seconds",
}
MAX_LINE = 300
MAX_KEY_LINES = 15


@dataclass
class Evidence:
    is_json: bool = False
    levels: list = field(default_factory=list)
    status_codes: list = field(default_factory=list)
    error_codes: list = field(default_factory=list)
    exceptions: list = field(default_factory=list)
    endpoints: list = field(default_factory=list)
    key_lines: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _uniq(seq):
    seen, out = set(), []
    for item in seq:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _walk(obj, path=""):
    """Yield (key, scalar_value) pairs from nested JSON."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path.split(".")[-1].split("[")[0], obj


def _json_signal_lines(obj):
    for key, value in _walk(obj):
        if key.lower() in USEFUL_JSON_KEYS and value is not None:
            yield f'"{key}": {json.dumps(value)}'[:MAX_LINE]


def parse(text: str) -> Evidence:
    ev = Evidence()
    json_lines = []
    try:
        obj = json.loads(text.strip())
        if isinstance(obj, (dict, list)):
            ev.is_json = True
            json_lines = list(_json_signal_lines(obj))
    except ValueError:
        pass

    hit_lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        hit = False
        for pat in STATUS_PATTERNS:
            for m in pat.finditer(line):
                ev.status_codes.append(int(m.group(1)))
                hit = True
        for m in ERROR_CODE_RE.finditer(line):
            ev.error_codes.append(m.group(1))
            hit = True
        for m in EXCEPTION_RE.finditer(line):
            ev.exceptions.append(m.group(1))
            hit = True
        lvl = LEVEL_RE.search(line)
        if lvl:
            ev.levels.append(lvl.group(1).upper())
            hit = True
        for m in ENDPOINT_RE.finditer(line):
            ev.endpoints.append(f"{m.group(1)} {m.group(2)}")
        if hit:
            hit_lines.append(line[:MAX_LINE])

    ev.status_codes = _uniq(ev.status_codes)
    ev.error_codes = _uniq(ev.error_codes)
    ev.exceptions = _uniq(ev.exceptions)
    ev.levels = _uniq(ev.levels)
    ev.endpoints = _uniq(ev.endpoints)
    ev.key_lines = _uniq(json_lines + hit_lines)[:MAX_KEY_LINES]
    return ev
