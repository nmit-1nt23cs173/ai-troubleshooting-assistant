"""Streamlit UI:  streamlit run app.py"""
from pathlib import Path

import streamlit as st

from troubleshooter.cases import load_cases, save_case
from troubleshooter.kb import KnowledgeBase
from troubleshooter.llm import OllamaClient
from troubleshooter.pipeline import analyze

ROOT = Path(__file__).parent
CASES_FILE = ROOT / "data" / "resolved_cases.jsonl"
BADGE = {"verified": "✅ Verified", "partial": "⚠️ Partly verified", "unsupported": "❌ Unsupported"}

st.set_page_config(page_title="AI Troubleshooting Assistant", page_icon="🛠️", layout="wide")


@st.cache_resource
def get_kb():
    return KnowledgeBase()


def clear_report():
    st.session_state.pop("report", None)


st.title("🛠️ AI Troubleshooting Assistant")
st.caption("Paste an error log or API response. The tool proposes causes, then checks every claim against your input. "
           "You make the final call.")

with st.sidebar:
    st.header("Settings")
    use_llm = st.checkbox("Use local LLM (Ollama)", value=False,
                          help="Needs Ollama running locally. If it is unreachable, the app falls back to rules.")
    model = st.text_input("Ollama model", "llama3.2", disabled=not use_llm)
    host = st.text_input("Ollama host", "http://localhost:11434", disabled=not use_llm)
    st.caption(f"Resolved cases saved so far: {len(load_cases(CASES_FILE))}")

samples = {
    p.name: p.read_text(encoding="utf-8")
    for p in sorted((ROOT / "samples").glob("*"))
    if p.is_file() and not p.name.startswith(".")
}
choice = st.selectbox("Load a sample", ["(paste your own)"] + list(samples), on_change=clear_report)
text = st.text_area("Error log or API response", value=samples.get(choice, ""), height=240, key=f"input_{choice}")

if st.button("Analyze", type="primary") and text.strip():
    llm = OllamaClient(model, host) if use_llm else None
    with st.spinner("Analyzing..."):
        st.session_state.report = analyze(text, get_kb(), llm)
        st.session_state.input_text = text

report = st.session_state.get("report")
if report:
    st.subheader(f"Findings  ·  mode: {report['mode']}")
    for note in report["notes"]:
        st.warning(note)
    for i, h in enumerate(report["hypotheses"]):
        with st.expander(f"{i + 1}. {BADGE[h['verdict']]}  ·  {h['confidence']} confidence  ·  {h['cause']}", expanded=(i == 0)):
            st.markdown("**Evidence quoted from your input**")
            for e in h["evidence"]:
                st.markdown(f"{'✅' if e['supported'] else '❌'} {e['quote']}")
            if h["next_checks"]:
                st.markdown("**Check these yourself**")
                for c in h["next_checks"]:
                    st.markdown(f"- {c}")
            if h["kb_ids"]:
                st.caption("Knowledge-base entries: " + ", ".join(h["kb_ids"]))
            for n in h["notes"]:
                st.caption(f"⚠️ {n}")

    with st.expander("Extracted signals and knowledge-base matches"):
        st.json({"signals": report["signals"], "kb_matches": report["kb_matches"]})

    if report["hypotheses"]:
        st.subheader("After you investigate: save the outcome")
        with st.form("save_case"):
            idx = st.selectbox("Which hypothesis did you test?", range(len(report["hypotheses"])),
                               format_func=lambda i: f"{i + 1}. {report['hypotheses'][i]['cause'][:80]}")
            verdict = st.radio("What did you find?", ["confirmed", "partly", "wrong"], horizontal=True)
            notes = st.text_area("What was the real cause / fix?")
            if st.form_submit_button("Save case"):
                save_case(CASES_FILE, st.session_state.input_text, report["hypotheses"][idx]["cause"], verdict, notes)
                st.success("Saved to data/resolved_cases.jsonl")
                st.rerun()
