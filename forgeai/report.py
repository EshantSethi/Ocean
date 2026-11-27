"""Requirement 7: honest reporting.

Every number in the report is read from the run's own results; nothing here is
written by a model. Known limitations are derived from how the run actually
went (mock provider, no embeddings, same model for agent and judge, ...).
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from .models import GroundabilityReport, IterationRecord, Requirements, Scorecard

if TYPE_CHECKING:
    from .pipeline import FactoryRun

MOCK_BANNER = ("> **MOCK RUN — NOT MODEL OUTPUT.** This run used the deterministic mock provider (keyword "
               "heuristics, no language model). It demonstrates the pipeline only; its scores say nothing about "
               "real agent quality.\n")


def _bullets(items, empty="(none)") -> str:
    items = list(items)
    return "\n".join(f"- {i}" for i in items) if items else f"- {empty}"


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.0%}"


def _cell(text: str, limit: int = 120) -> str:
    text = " ".join(str(text).split()).replace("|", "/")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def requirements_markdown(req: Requirements, ground: GroundabilityReport | None = None) -> str:
    lines = [
        "# Requirements", "", f"**Brief:** {req.brief}", "",
        f"- **Objective:** {req.objective}", f"- **Scope:** {req.scope}", f"- **Audience:** {req.audience}",
        f"- **Tone:** {req.tone}", f"- **Output format:** {req.output_format}",
        f"- **Approved by a human before generation:** {'yes' if req.approved_by_human else 'no'}", "",
        "## Must answer", _bullets(req.must_answer), "", "## Must refuse", _bullets(req.must_refuse), "",
        "## Required capabilities", _bullets(req.required_capabilities), "",
        "## Unsupported requirements (flagged by the groundability guard)", _bullets(req.unsupported_requirements), "",
        "## Knowledge sources", _bullets(req.knowledge_sources), "", "## Clarifying questions",
    ]
    if not req.questions:
        lines.append("- (none asked)")
    for q in req.questions:
        reply = f"**Answer:** {q.answer}" if q.answer else f"**No answer; assumption:** {q.assumption}"
        lines.append(f"- {q.question} _(why: {q.reason})_ — {reply}")
    if ground:
        lines += ["", "## Groundability", groundability_markdown(ground)]
    return "\n".join(lines) + "\n"


def groundability_markdown(g: GroundabilityReport) -> str:
    lines = ["| Topic | Status | Evidence / note |", "|---|---|---|"]
    for f in g.findings:
        ev = "; ".join(f'{e.chunk_id}: "{_cell(e.quote, 90)}"' for e in f.evidence)
        note = (" — " if ev and f.note else "") + _cell(f.note, 150)
        status = f.status + (" (downgraded: quotes failed verification)" if f.downgraded else "") + \
            (f" (tool: {f.tool})" if f.tool else "")
        lines.append(f"| {_cell(f.topic, 60)} | {status} | {ev}{note} |")
    lines += ["", "**Contradictions between documents:**"]
    if not g.contradictions:
        lines.append("- none found")
    for c in g.contradictions:
        lines.append(f'- {c.topic}: {c.a.chunk_id} "{_cell(c.a.quote, 100)}" vs {c.b.chunk_id} '
                     f'"{_cell(c.b.quote, 100)}" — {_cell(c.explanation, 150)}')
    return "\n".join(lines)


def scorecard_table(cards: list[Scorecard]) -> str:
    cats = sorted({c for card in cards for c in card.by_category})
    metrics = ["fact_recall", "source_attribution", "retrieval_hit_rate", "refusal_accuracy",
               "answers_with_unsupported_numbers", "citation_validity"]
    head = "| Agent version | Pass rate | Mean score | Executed | " + " | ".join(cats) + " | " + " | ".join(metrics) + " |"
    lines = [head, "|" + "---|" * (4 + len(cats) + len(metrics))]
    for card in cards:
        cat_cells = []
        for cat in cats:
            v = card.by_category.get(cat)
            cat_cells.append(f"{int(v['passed'])}/{int(v['cases'])}" if v else "-")
        metric_cells = [_pct(card.by_metric.get(m)) for m in metrics]
        lines.append(f"| v{card.agent_version} | **{card.pass_rate:.0%}** ({card.n_passed}/{card.n_cases}) | "
                     f"{card.mean_score:.2f} | {card.n_executed}/{card.n_cases} | " + " | ".join(cat_cells)
                     + " | " + " | ".join(metric_cells) + " |")
    return "\n".join(lines)


def iteration_log_markdown(iterations: list[IterationRecord], cards: list[Scorecard]) -> str:
    lines = ["# Iteration log", "", "## Scorecards", "", scorecard_table(cards), ""]
    if not iterations:
        lines.append("No optimization iterations were run.")
    for it in iterations:
        after = "not evaluated" if it.score_after is None else f"{it.score_after:.0%}"
        lines += [
            f"## Iteration {it.iteration}: v{it.agent_version_before} → v{it.agent_version_after}", "",
            f"- **Pass rate before → after:** {it.score_before:.0%} → {after}",
            f"- **Kept:** {'yes' if it.kept else ('n/a (no change applied)' if not it.changes else 'no (reverted)')}; "
            f"**regression:** {'YES' if it.regression else 'no'}",
            f"- **Failure categories:** {it.failure_categories}",
            f"- **Newly fixed:** {it.newly_fixed or 'none'}",
            f"- **Newly broken:** {it.newly_broken or 'none'}",
            f"- **Still failing:** {it.remaining_failures or 'none'}",
        ]
        if it.note:
            lines.append(f"- **Notes:** {it.note}")
        lines += ["", "**Changes:**"]
        for ch in it.changes:
            lines += [f"- `{ch.target}`: {_cell(ch.before, 300)} → **{_cell(ch.after, 400)}**",
                      f"  - why: {ch.reason}", f"  - addresses: {', '.join(ch.addresses)}"]
        if not it.changes:
            lines.append("- none")
        lines += ["", "<details><summary>Diagnosed causes</summary>", "", _bullets(it.causes), "", "</details>", ""]
    return "\n".join(lines) + "\n"


def _limitations(run: "FactoryRun") -> list[str]:
    s = run.llm.settings
    out = []
    if run.llm.is_mock:
        out.append("Mock provider: no language model was used; results only exercise the pipeline.")
    if run.corpus and run.corpus.index.mode != "hybrid":
        out.append("Retrieval ran BM25-only (no embedding model available), so paraphrased questions are "
                   "harder to match.")
    if not s.use_llm_judge:
        out.append("LLM judge disabled: facts are matched deterministically only, so correct paraphrases may be "
                   "counted as missing (scores are pessimistic for wording, never optimistic).")
    elif s.effective_judge_model == s.model and not run.llm.is_mock:
        out.append(f"The judge uses the same model as the agent ({s.model}). Self-preference is limited by "
                   "per-fact checks with verified quotes, but a separate judge model would be stronger.")
    out.append("The eval set is generated by the same model that builds the agent and is also the set the "
               "optimizer improves against; there is no held-out set, so post-optimization scores are optimistic.")
    out.append("Unsupported-claim detection checks numbers only; a wrong non-numeric statement is caught only "
               "through missing key facts.")
    if run.meta.get("evalset_problems"):
        out.append(f"Eval set problems: {run.meta['evalset_problems']}")
    if run.corpus and run.corpus.skipped:
        out.append(f"Files that could not be used: {run.corpus.skipped}")
    return out


def render_report(run: "FactoryRun") -> str:
    req, g, d, ev = run.requirements, run.groundability, run.definition, run.evalset
    final = run.scorecards[-1] if run.scorecards else None
    best = next((c for c in run.scorecards if c.agent_version == d.provenance.version), final)
    usage = run.meta.get("llm_usage", {})
    lines = [f"# ForgeAI report: {d.name}", ""]
    if run.llm.is_mock:
        lines.append(MOCK_BANNER)
    lines += [
        f"- **Provider / model:** {run.meta['provider']} / {run.meta['model']} (judge: {run.meta['judge_model']})",
        f"- **Documents:** {len(run.corpus.docs)} files, {len(run.corpus.chunks)} chunks, retrieval mode "
        f"{run.corpus.index.mode}",
        f"- **Final agent:** `agent_final.json` (v{d.provenance.version})",
        f"- **Final pass rate:** **{best.pass_rate:.0%}** ({best.n_passed}/{best.n_cases} cases) — target "
        f"{run.llm.settings.target_score:.0%}",
        f"- **Stopped because:** {run.stop_reason}",
        f"- **LLM usage:** {usage.get('calls', 0)} calls ({usage.get('cached_calls', 0)} cached), "
        f"{usage.get('prompt_tokens', 0)} prompt + {usage.get('completion_tokens', 0)} completion tokens, "
        f"{usage.get('latency_s', 0)} s model time; run took {run.meta.get('duration_s', '?')} s"
        + (" (cached calls were generated by an earlier run with identical prompts, e.g. an interrupted run, and "
           "replayed here; their tokens and time are not counted above)" if usage.get('cached_calls') else ""),
        "", "## 1. Requirements", "", f"**Brief:** {req.brief}", "",
        f"- Objective: {req.objective}", f"- Audience: {req.audience}", f"- Tone: {req.tone}",
        f"- Must answer: {'; '.join(req.must_answer)}", f"- Must refuse: {'; '.join(req.must_refuse)}",
        f"- Clarifying questions asked: {len(req.questions)} "
        f"({sum(1 for q in req.questions if q.answer)} answered, {len(req.assumptions)} assumed)",
        "", "## 2. Groundability", "", groundability_markdown(g),
        "", "## 3. Agent definition", "",
        f"- **Description:** {d.description}",
        f"- **Tools:** " + (", ".join(f"`{t.name}` ({t.requirement})" for t in d.tools) or "none"),
        f"- **Retrieval:** top_k={d.retrieval.top_k}, bm25_weight={d.retrieval.bm25_weight}, "
        f"min_score={d.retrieval.min_score}, embeddings={d.retrieval.use_embeddings}",
        f"- **Chunking:** {d.chunking.size} chars, overlap {d.chunking.overlap}",
        f"- **Known conflicts given to the agent:** {len(d.known_conflicts)}",
        "", "Generation decisions:", _bullets(run.generation_notes), "",
        "<details><summary>Final system prompt</summary>", "", "```", d.prompt.render(), "```", "", "</details>",
        "", "## 4. Evaluation methodology", "",
        f"{len(ev.cases)} cases were generated from the documents ({dict(Counter(c.category for c in ev.cases))}); "
        f"{len(ev.dropped)} generated candidates were rejected by validation "
        f"({dict(Counter(_reason_key(x['reason']) for x in ev.dropped))}).",
        "Answerable cases carry a verified source quote and key facts; refusal cases were re-checked against "
        "the documents. A case passes when: answer cases state at least half of the key facts (all of them for "
        "conflict cases), cite an expected source document, cite only passages they were shown, and state no "
        "number absent from the retrieved passages and tool outputs; refusal cases pass when the agent refuses. "
        "Facts are matched deterministically first; the LLM judge is only asked about unmatched facts, one fact "
        "at a time, and its verdict counts only with a verified quote from the answer.",
        "", "## 5. Scorecards per iteration", "", scorecard_table(run.scorecards),
        "", "## 6. Iterations", "",
    ]
    if not run.iterations:
        lines.append("No optimization iterations ran.")
    for it in run.iterations:
        after = "n/a" if it.score_after is None else f"{it.score_after:.0%}"
        changes = "; ".join(f"`{c.target}`" for c in it.changes) or "none"
        lines.append(f"- **Iteration {it.iteration}:** {it.score_before:.0%} → {after}; changes: {changes}; "
                     f"fixed {len(it.newly_fixed)}, broke {len(it.newly_broken)}; "
                     f"{'kept' if it.kept else ('no change applied' if not it.changes else 'reverted')}"
                     f"{' — REGRESSION recorded' if it.regression else ''}")
    lines += ["", "Full details: `iteration_log.md`.", "", "## 7. What still fails and why", ""]
    failing = [r for r in run.final_results if r.status != "pass"]
    if not failing:
        lines.append("All cases pass on this eval set. Given the limitations below, treat this with suspicion "
                     "rather than as proof of quality.")
    else:
        case_q = {c.case_id: c.question for c in ev.cases}
        lines += ["| Case | Category | Failure | Question | Diagnosis |", "|---|---|---|---|---|"]
        for r in failing:
            lines.append(f"| {r.case_id} | {r.category} | {r.failure_category or r.status} | "
                         f"{_cell(case_q.get(r.case_id, ''), 90)} | {_cell(r.diagnosis, 160)} |")
    lines += ["", "## 8. Known limitations", "", _bullets(_limitations(run)), ""]
    return "\n".join(lines)


def _reason_key(reason: str) -> str:
    return reason.split(":")[0][:50]
