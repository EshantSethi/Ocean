"""ForgeAI web UI: build an agent from a brief + documents, inspect the evidence, chat with the result.

Run with:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from forgeai.config import Settings  # noqa: E402
from forgeai.intake import analyze, finalize, interview  # noqa: E402
from forgeai.llm.client import make_llm  # noqa: E402
from forgeai.models import AgentDefinition, EvalSet, GroundabilityReport, Requirements  # noqa: E402
from forgeai.pipeline import FactoryRun  # noqa: E402
from forgeai.report import groundability_markdown, scorecard_table  # noqa: E402
from forgeai.runner import Agent  # noqa: E402

RUNS = ROOT / "runs"
DOC_FOLDERS = {
    "Demo A: HR policy": ROOT / "demos/hr_policy",
    "Demo B: ship-spares procurement": ROOT / "demos/ship_spares",
    "Unseen test corpus: lab safety": ROOT / "tests/fixtures/unseen_corpus",
}

st.set_page_config(page_title="ForgeAI", layout="wide")
state = st.session_state


# ------------------------------------------------------------------------------ helpers

def get_llm(mock: bool):
    settings = Settings.from_env()
    return make_llm(settings, "mock" if mock else None)


def list_runs() -> list[Path]:
    if not RUNS.exists():
        return []
    return sorted((p for p in RUNS.rglob("agent_final.json")), key=lambda p: p.stat().st_mtime, reverse=True)


def read_json(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def mock_banner(is_mock: bool) -> None:
    if is_mock:
        st.warning("**Test mode (mock provider).** No language model is used: outputs come from keyword "
                   "heuristics and scores say nothing about real quality.")


def lines(text: str) -> list[str]:
    return [x.strip() for x in text.splitlines() if x.strip()]


# ------------------------------------------------------------------------------ sidebar

st.sidebar.title("ForgeAI")
st.sidebar.caption("The agent that builds agents")
mode = st.sidebar.radio("View", ["Build a new agent", "Inspect a run", "Chat with an agent"])
use_mock = st.sidebar.checkbox("Test mode (mock, no model)", value=False, key="mock",
                               help="Runs the pipeline with deterministic heuristics instead of a model.")
llm_probe = get_llm(use_mock)
ok, detail = llm_probe.provider.available()
(st.sidebar.success if ok else st.sidebar.error)(f"{llm_probe.label()}: {detail[:120]}")


# ------------------------------------------------------------------------------ build

def build_view() -> None:
    st.header("Build a new agent")
    mock_banner(use_mock)
    stage = state.get("stage", "brief")

    if stage == "brief":
        source = st.radio("Documents", ["Upload files", *DOC_FOLDERS], key="doc_source")
        brief_default = ""
        if source in DOC_FOLDERS:
            brief_default = (DOC_FOLDERS[source] / "brief.txt").read_text()
        brief = st.text_area("Brief (one paragraph)", value=brief_default, height=150)
        uploads = st.file_uploader("Documents (PDF, DOCX, MD, TXT, CSV)", accept_multiple_files=True,
                                   type=["pdf", "docx", "md", "txt", "csv"]) if source == "Upload files" else None
        name = st.text_input("Run name", key="run_name", value=re.sub(r"[^a-z0-9]+", "_", source.lower())[:40].strip("_"))
        if st.button("Start intake", type="primary", disabled=not ok, key="start"):
            if not brief.strip():
                st.error("Please write a brief.")
                return
            out = RUNS / "ui" / (name or "run")
            if source == "Upload files":
                if not uploads:
                    st.error("Please upload at least one document.")
                    return
                docs = out / "uploaded_docs"
                docs.mkdir(parents=True, exist_ok=True)
                for f in uploads:
                    (docs / Path(f.name).name).write_bytes(f.getbuffer())
            else:
                docs = DOC_FOLDERS[source] / "docs"
            run = FactoryRun(brief, docs, out, get_llm(use_mock))
            with st.spinner("Reading documents and analysing the brief..."):
                run.load_documents()
                state.draft = analyze(run.brief, run.corpus, run.llm)
            state.run, state.stage = run, "interview"
            st.rerun()

    run: FactoryRun = state.get("run")
    if stage == "interview":
        st.subheader("Intake interview")
        st.caption(f"{len(run.corpus.docs)} documents loaded ({len(run.corpus.chunks)} chunks). "
                   + (f"Skipped: {run.corpus.skipped}" if run.corpus.skipped else ""))
        draft = state.draft
        if not draft.questions:
            st.info("The brief is clear enough: no clarifying questions.")
        answers = {}
        for i, q in enumerate(draft.questions):
            answers[i] = st.text_input(q.question, key=f"q{i}",
                                       help=f"Why: {q.reason}. If left empty: {q.default_assumption}")
        if st.button("Continue", type="primary", key="continue"):
            replies = iter(answers[i] for i in range(len(draft.questions)))
            qs = interview(draft, lambda _: next(replies, "") or None)  # questions are asked in order
            with st.spinner("Writing requirements and checking them against the documents..."):
                run.requirements = finalize(run.brief, draft, qs, run.corpus, run.llm)
                run.save_requirements()
                run.check_groundability()
            state.stage = "review"
            st.rerun()

    if stage == "review":
        req: Requirements = run.requirements
        st.subheader("Review requirements (human checkpoint)")
        left, right = st.columns(2)
        with left:
            objective = st.text_area("Objective", req.objective)
            audience = st.text_input("Audience", req.audience)
            tone = st.text_input("Tone", req.tone)
            output_format = st.text_input("Output format", req.output_format)
        with right:
            must_answer = st.text_area("Must answer (one per line)", "\n".join(req.must_answer), height=160)
            must_refuse = st.text_area("Must refuse (one per line)", "\n".join(req.must_refuse), height=120)
            caps = st.text_area("Required capabilities (one per line)", "\n".join(req.required_capabilities))
        st.subheader("Groundability findings")
        st.markdown(groundability_markdown(run.groundability))
        if req.unsupported_requirements:
            st.error("Not supported by the documents (the agent will refuse these): "
                     + "; ".join(req.unsupported_requirements))
        c1, c2 = st.columns(2)
        recheck = c1.button("Save edits and re-check groundability")
        approve = c2.button("Approve and build the agent", type="primary", key="approve")
        if recheck or approve:
            edited = req.model_copy(update=dict(
                objective=objective, audience=audience, tone=tone, output_format=output_format,
                must_answer=lines(must_answer), must_refuse=lines(must_refuse), required_capabilities=lines(caps),
                approved_by_human=approve))
            changed = (edited.must_answer != req.must_answer)
            run.requirements = edited
            if recheck or changed:
                with st.spinner("Re-checking groundability..."):
                    run.check_groundability()
            run.save_requirements()
            if approve:
                state.stage = "build"
            st.rerun()

    if stage == "build":
        with st.status("Building, evaluating and optimizing the agent...", expanded=True) as status:
            run.progress = lambda msg: status.write(msg)
            run.generate()
            run.generate_evals()
            run.optimize_loop()
            run.report()
            status.update(label="Done", state="complete")
        state.selected_run = run.out
        state.stage = "done"
        st.rerun()

    if stage == "done":
        st.success(f"Agent built. Artifacts in `{run.out.relative_to(ROOT)}`.")
        show_run(run.out)
        if st.button("Start another build"):
            for key in ("run", "draft", "stage"):
                state.pop(key, None)
            st.rerun()


# ------------------------------------------------------------------------------ inspect

def show_run(path: Path) -> None:
    meta = read_json(path / "run_meta.json") or {}
    mock_banner(meta.get("mock", False))
    cards = read_json(path / "scorecards.json") or []
    if cards:
        final = read_json(path / "agent_final.json")
        version = final["provenance"]["version"] if final else cards[-1]["agent_version"]
        best = next((c for c in cards if c["agent_version"] == version), cards[-1])
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Final pass rate", f"{best['pass_rate']:.0%}", f"{best['n_passed']}/{best['n_cases']} cases",
                  delta_color="off")
        m2.metric("Iterations", len(read_json(path / "iteration_log.json") or []))
        m3.metric("Model", meta.get("model", "?"))
        m4.metric("Stop reason", "", meta.get("stop_reason", "")[:60], delta_color="off")

    tabs = st.tabs(["Report", "Requirements", "Groundability", "Agent definition", "Eval set", "Iterations",
                    "Raw files"])
    with tabs[0]:
        report = path / "report.md"
        st.markdown(report.read_text() if report.exists() else "_No report yet._")
    with tabs[1]:
        req = path / "requirements.md"
        st.markdown(req.read_text() if req.exists() else "_No requirements yet._")
    with tabs[2]:
        g = path / "groundability.json"
        if g.exists():
            st.markdown(groundability_markdown(GroundabilityReport.model_validate_json(g.read_text())))
    with tabs[3]:
        d = path / "agent_final.json"
        if d.exists():
            definition = AgentDefinition.model_validate_json(d.read_text())
            st.markdown(f"**{definition.name}** (v{definition.provenance.version}) — {definition.description}")
            st.markdown("**Tools:** " + (", ".join(f"`{t.name}`" for t in definition.tools) or "none"))
            st.code(definition.prompt.render(), language="markdown")
            st.json(definition.model_dump(mode="json"), expanded=False)
    with tabs[4]:
        e = path / "evalset.json"
        if e.exists():
            evalset = EvalSet.model_validate_json(e.read_text())
            results = {r["case_id"]: r for r in (read_json(path / "results_iter0.json") or [])}
            st.caption(f"{len(evalset.cases)} generated cases; {len(evalset.dropped)} candidates rejected by "
                       "validation. Status shown for the initial agent (v0).")
            st.dataframe([{"id": c.case_id, "category": c.category, "expect": c.expected_behavior,
                           "question": c.question, "key facts": "; ".join(c.key_facts),
                           "sources": ", ".join(c.expected_sources),
                           "v0 status": results.get(c.case_id, {}).get("status", "")} for c in evalset.cases],
                         use_container_width=True, hide_index=True)
            if evalset.dropped:
                with st.expander("Rejected candidates"):
                    st.dataframe(evalset.dropped, use_container_width=True, hide_index=True)
    with tabs[5]:
        log = path / "iteration_log.md"
        if cards:
            from forgeai.models import Scorecard
            st.markdown(scorecard_table([Scorecard(**c) for c in cards]))
            st.line_chart({"pass rate": [c["pass_rate"] for c in cards]})
        st.markdown(log.read_text() if log.exists() else "_No iterations yet._")
    with tabs[6]:
        for f in sorted(path.glob("*")):
            if f.is_file() and f.suffix in (".json", ".md", ".txt", ".jsonl"):
                st.download_button(f.name, f.read_bytes(), file_name=f.name, key=str(f))


def inspect_view() -> None:
    st.header("Inspect a run")
    runs = list_runs()
    if not runs:
        st.info("No runs yet. Build an agent first, or run the demos from the CLI.")
        return
    labels = {str(p.parent.relative_to(ROOT)): p.parent for p in runs}
    choice = st.selectbox("Run", list(labels))
    show_run(labels[choice])


# ------------------------------------------------------------------------------ chat

def chat_view() -> None:
    st.header("Chat with a generated agent")
    runs = list_runs()
    if not runs:
        st.info("No generated agents found under runs/.")
        return
    labels = {str(p.relative_to(ROOT)): p for p in runs}
    choice = st.selectbox("Agent definition", list(labels))
    key = (choice, use_mock)
    if state.get("agent_key") != key:
        with st.spinner("Loading agent and indexing its documents..."):
            state.agent = Agent.load(labels[choice], get_llm(use_mock))
        state.agent_key, state.messages = key, []
    agent: Agent = state.agent
    d = agent.definition
    mock_banner(use_mock)
    st.caption(f"**{d.name}** v{d.provenance.version} · {len(agent.corpus.docs)} documents · tools: "
               f"{', '.join(agent.tool_names) or 'none'} · retrieval {agent.corpus.index.mode}, top_k "
               f"{d.retrieval.top_k}")
    for w in agent.warnings:
        st.warning(w)

    for msg in state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    question = st.chat_input("Ask a question")
    if question:
        state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                ans = agent.ask(question)
            text = f"_Refused:_ {ans.refusal_reason}" if ans.refused else ans.answer
            if ans.citations:
                text += "\n\n**Sources:** " + ", ".join(f"`{c}`" for c in ans.citations)
            for call in ans.tool_calls:
                text += f"\n\n`{call.tool}({json.dumps(call.arguments)})` → {'ok' if call.ok else 'error'}"
            if ans.error:
                text += f"\n\n:warning: {ans.error}"
            st.markdown(text)
            with st.expander("Retrieved passages"):
                for cid in ans.retrieved:
                    chunk = agent.corpus.chunk(cid)
                    st.markdown(f"**{cid}** — {chunk.text[:400] if chunk else ''}")
        state.messages.append({"role": "assistant", "content": text})


{"Build a new agent": build_view, "Inspect a run": inspect_view, "Chat with an agent": chat_view}[mode]()
