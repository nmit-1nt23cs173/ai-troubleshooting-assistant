# 🛠️ AI Troubleshooting Assistant

[![Live Demo](https://shields.io)](https://ai-troubleshooting-assistant-egapptuogdg9doqfgemxim5.streamlit.app/)
[![Tests](https://github.com)](https://github.com)

**Try it live:** [ai-troubleshooting-assistant-egapptuogdg9doqfgemxim5.streamlit.app](https://ai-troubleshooting-assistant-egapptuogdg9doqfgemxim5.streamlit.app/)

Paste an error log or an API response. The tool extracts the key signals, looks them up in a SQL-backed
knowledge base of known issues, optionally asks a local LLM (Ollama) for hypotheses, and then **verifies every
claim against your input** before showing it. You always make the final call.

> **Core idea:** an AI answer is a hypothesis, not a fact. Each suggested cause must quote the exact log lines
> it relies on, and the app checks that those lines really exist.

## How it works

```
raw log / API JSON
      â”‚
      â–¼
 1. parser.py   â€“ regex + json: status codes, error codes (ECONNREFUSEDâ€¦), exceptions, key lines
      â”‚
      â–¼
 2. kb.py       â€“ SQLite table of 21 known issues; SQL for status/error codes, regex for text patterns
      â”‚
      â–¼
 3. llm.py      â€“ (optional) local Ollama model proposes up to 3 hypotheses as JSON, citing exact quotes
      â”‚
      â–¼
 4. verify.py   â€“ every quote must appear in the input; unknown KB ids are dropped; confidence is capped
      â”‚
      â–¼
 report: âœ… verified / âš ï¸ partly verified / âŒ unsupported  +  â€œcheck these yourselfâ€ steps
```

If Ollama is not running, or the model returns invalid JSON, the app falls back to rule-based results and says so.

## Quick start

```bash
git clone https://github.com/nmit-1nt23cs173/ai-troubleshooting-assistant
cd ai-troubleshooting-assistant
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Web UI**
```bash
streamlit run app.py
```

**Command line**
```bash
python -m troubleshooter.cli samples/express_mongo.log            # rules only
python -m troubleshooter.cli samples/api_429.json --llm           # with a local LLM
cat error.log | python -m troubleshooter.cli - --json              # pipe in, JSON out
```

**Optional: local LLM**
```bash
ollama pull llama3.2
ollama serve            # then tick "Use local LLM" in the UI, or pass --llm to the CLI
```

## Example

Input (`samples/express_mongo.log`):
```
ERROR MongoServerSelectionError: connect ECONNREFUSED 127.0.0.1:27017
WARN  POST /api/chat HTTP/1.1 503 14ms
```
Output (abridged):
```
1. [VERIFIED] (high confidence) The application cannot reach any MongoDB server â€¦
   ok  evidence: â€¦ ERROR MongoServerSelectionError: connect ECONNREFUSED 127.0.0.1:27017
   - check: Verify the connection string / MONGO_URI
   - check: Check mongod is running, or the Atlas cluster is up
```

## Why the verification layer matters

| Model claim | What the app does |
|---|---|
| Quotes a line that is in the input | âœ… marks it supported |
| Quotes a line that is **not** in the input | âŒ flags it; hypothesis downgraded to *partial* or *unsupported*; confidence lowered |
| Cites a knowledge-base id that does not exist | drops it and adds a note |
| Cites no evidence at all | *unsupported*, confidence forced to low |

## Capture what you learn

After you investigate, the UI lets you record whether the suggestion was confirmed, partly right or wrong,
plus the real cause. Cases are appended to `data/resolved_cases.jsonl` (git-ignored) so they can later be turned
into new knowledge-base entries.

## Project layout

```
app.py                     Streamlit UI
troubleshooter/
  parser.py                signal extraction
  kb.py                    SQLite knowledge base + lookup
  llm.py                   Ollama client + prompt + JSON parsing
  verify.py                evidence verification
  pipeline.py              ties the steps together
  cases.py                 resolved-case storage
  cli.py                   command-line interface
data/known_issues.json     21 seed issues (HTTP, network, MongoDB, Python, CORS, SQLâ€¦)
samples/                   example logs and API responses
tests/test_all.py          16 tests (pytest)
docs/AI_DEBUG_LOG_TEMPLATE.md
```

## Tests

```bash
pytest -q
```
Covers the parser, SQL/regex lookup and ranking, the verifier (including a made-up quote being caught), the
pipeline with a fake LLM, fallback on LLM failure, and case storage.

## Limitations

- The knowledge base is small (21 issues) and hand-written; unknown problems return no match.
- Verification checks that quoted evidence *exists*, not that the model's *reasoning* is correct. That is why each
  result ends with steps you run yourself.
- Tested against a mocked Ollama server; model quality depends on the model you choose.
- Parsing is regex-based and tuned for common web/backend log shapes.

## Ideas for next steps

- Turn confirmed entries from `resolved_cases.jsonl` into knowledge-base entries.
- Add an MCP/tool interface so an AI agent can call the lookup and verify steps.
- Add embedding-based retrieval for logs that do not match any pattern.
- Add an evaluation set of labelled logs to measure accuracy per model.

## AI-assisted development

See [`docs/AI_DEBUG_LOG_TEMPLATE.md`](docs/AI_DEBUG_LOG_TEMPLATE.md) for the format used to record bugs found
and fixed with AI coding tools, including what the AI got wrong.

