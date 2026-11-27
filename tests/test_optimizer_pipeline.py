import json

import pytest

from forgeai.config import PROJECT_ROOT
from forgeai.diagnose import classify
from forgeai.intake import no_answers, notes_answerer, load_notes
from forgeai.models import (AgentAnswer, CaseResult, EvalCase, EvalSet, FactCheck, IterationRecord, Scorecard)
from forgeai.optimizer import _check_rewrite, _retrieval_fix, optimize
from forgeai.pipeline import FactoryRun
from forgeai.runner import load_definition

from .conftest import FIXTURES, mock_llm

HR = PROJECT_ROOT / "demos" / "hr_policy"
SPARES = PROJECT_ROOT / "demos" / "ship_spares"
UNSEEN = FIXTURES / "unseen_corpus"


def _r(expected="answer", status="fail", **kw):
    base = dict(case_id="c1", category="answerable", expected_behavior=expected, status=status,
                refusal_correct=True, citations_valid=True, retrieval_hit=True, fact_recall=0.0,
                source_attribution=1.0, answer=AgentAnswer(question="q", answer="a"))
    return CaseResult(**{**base, **kw})


@pytest.mark.parametrize("result, category", [
    (_r(refusal_correct=False, retrieval_hit=False), "retrieval_miss"),
    (_r(refusal_correct=False, retrieval_hit=True), "wrong_refusal"),
    (_r(unsupported_claims=["42"]), "hallucination"),
    (_r(retrieval_hit=False), "retrieval_miss"),
    (_r(facts=[FactCheck(fact="8 days", found=False, method="none")]), "prompt_defect"),
    (_r(expected="refuse", refusal_correct=False), "wrong_refusal"),
    (_r(expected="refuse", refusal_correct=False, unsupported_claims=["30"]), "hallucination"),
    (_r(status="error"), "prompt_defect"),
    (_r(status="pass"), None),
    (_r(status="not_run"), None),
])
def test_failure_classification(result, category):
    assert classify(result)[0] == category


def test_rewrite_guard_blocks_overfitting():
    ex = [{"question": "How many casual leave days do shore staff get per year?"}]
    current = "Answer from the excerpts."
    assert _check_rewrite("Answer from the excerpts. Casual leave is 8 days per year for everyone here.",
                          current, "format", ex).startswith("rewrite introduces numbers")
    assert "restates a test question" in _check_rewrite(
        "Answer from the excerpts. How many casual leave days do shore staff get per year? Say so.", current,
        "format", ex)
    assert _check_rewrite("Answer from the excerpts. Always include exact limits and conditions stated.",
                          current, "format", ex) is None


def _definition(settings):
    run = FactoryRun("b", FIXTURES / "mini_corpus", "/tmp/forgeai-unused", mock_llm(settings))
    return run


def test_retrieval_fixes_are_tried_in_order_without_repeats(settings, tmp_path):
    from forgeai.models import (AgentDefinition, CorpusRef, PromptSections, Provenance)
    d = AgentDefinition(name="x", description="d", audience="a", scope="s", allowed_topics=[], disallowed_topics=[],
                        prompt=PromptSections(role="r", scope="s", grounding="g", refusal="r", citation="c", format="f"),
                        corpus=CorpusRef(path="p", fingerprint="f", files=[]),
                        provenance=Provenance(factory_version="0", provider="mock", model="m"))
    d.retrieval.use_embeddings = True
    tried = set()
    seen = []
    for _ in range(6):
        fix = _retrieval_fix(d, tried)
        if fix is None:
            break
        tried.add(f"{fix[0]}={fix[2]}")
        seen.append(fix[0])
    assert seen[0] == "retrieval.top_k" and "chunking.size" in seen and len(seen) == len(set(f"{s}" for s in tried))


def test_optimizer_targets_categories_and_never_repeats(settings):
    llm = mock_llm(settings)
    run = FactoryRun("brief", FIXTURES / "mini_corpus", settings.cache_dir / "run", llm)
    run.load_documents()
    run.intake(no_answers)
    run.check_groundability()
    definition = run.generate()
    evalset = EvalSet(cases=[EvalCase(case_id="c1", category="answerable", question="q1", expected_behavior="answer",
                                      key_facts=["f"], expected_sources=["d"]),
                             EvalCase(case_id="c2", category="refusal", question="q2", expected_behavior="refuse",
                                      refusal_reason="r")], generator_prompts={}, provider="mock", model="m")
    results = [_r(case_id="c1", refusal_correct=False, retrieval_hit=False),
               _r(case_id="c2", expected="refuse", refusal_correct=False, category="refusal")]
    from forgeai.diagnose import diagnose
    diagnose(results)
    tried: set[str] = set()
    out = optimize(definition, results, evalset, llm, tried)
    targets = [c.target for c in out.changes]
    assert targets == ["retrieval.top_k", "prompt.refusal"] or targets == ["prompt.refusal", "retrieval.top_k"]
    assert out.definition.retrieval.top_k == definition.retrieval.top_k + 2
    assert out.definition.prompt.refusal.startswith(definition.prompt.refusal[:40])
    second = optimize(definition, results, evalset, llm, tried)
    assert all(c.target != "prompt.refusal" for c in second.changes)  # under_refusal fix not repeated
    assert definition.retrieval.top_k != out.definition.retrieval.top_k  # original untouched


def _run(tmp_path, settings, docs, brief, answers=None, responders=None, target=1.0):
    settings.target_score = target
    llm = mock_llm(settings, responders)
    run = FactoryRun(brief, docs, tmp_path / "run", llm)
    answer = notes_answerer(load_notes(answers)) if answers else no_answers
    return run.run_all(answer)


ARTIFACTS = ["brief.txt", "run_meta.json", "corpus_inventory.json", "requirements.json", "requirements.md",
             "groundability.json", "agent_v0.json", "generation_notes.json", "evalset.json", "results_iter0.json",
             "agent_final.json", "scorecards.json", "iteration_log.json", "iteration_log.md", "report.md",
             "llm_calls.jsonl"]


def test_full_pipeline_on_unseen_corpus(settings, tmp_path):
    brief = (UNSEEN / "brief.txt").read_text()
    run = _run(tmp_path, settings, UNSEEN / "docs", brief)
    for name in ARTIFACTS:
        assert (run.out / name).exists(), name
    evalset = EvalSet.model_validate_json((run.out / "evalset.json").read_text())
    assert len(evalset.cases) >= 20
    assert len(run.iterations) <= 3
    cards = [Scorecard(**c) for c in json.loads((run.out / "scorecards.json").read_text())]
    report = (run.out / "report.md").read_text()
    assert "MOCK RUN" in report
    final = next(c for c in cards if c.agent_version == run.definition.provenance.version)
    assert f"**{final.pass_rate:.0%}** ({final.n_passed}/{final.n_cases}" in report
    # generated agent loads with the generic runner
    assert load_definition(run.out / "agent_final.json") == run.definition


def test_iteration_cap_is_hard(settings, tmp_path):
    settings.max_iterations = 10
    run = _run(tmp_path, settings, HR / "docs", (HR / "brief.txt").read_text(), HR / "answers.json")
    assert len(run.iterations) <= 3
    versions = [it.agent_version_after for it in run.iterations]
    assert len(versions) == len(set(versions))  # every candidate gets its own version


def test_harmful_change_is_logged_as_regression_and_reverted(settings, tmp_path):
    from forgeai.llm.mock_responders import DEFAULT_RESPONDERS

    def sabotaged_runner(v):
        # After the optimizer edits the prompt, this "model" starts refusing everything.
        if "SABOTAGE" in v["agent_prompt"]:
            return {"action": "answer", "refused": True, "refusal_reason": "sabotaged"}
        return DEFAULT_RESPONDERS["runner_agent"](v)

    responders = {
        "runner_agent": sabotaged_runner,
        "optimizer_section": lambda v: {"revised_section": v["current"] + " SABOTAGE: be extremely cautious.",
                                        "rationale": "test"},
    }
    run = _run(tmp_path, settings, HR / "docs", (HR / "brief.txt").read_text(), HR / "answers.json", responders)
    prompt_iters = [it for it in run.iterations if any(c.target.startswith("prompt.") for c in it.changes)]
    assert prompt_iters
    it = prompt_iters[0]
    assert it.regression and not it.kept and it.newly_broken
    assert "SABOTAGE" not in run.definition.prompt.render()
    log = (run.out / "iteration_log.md").read_text()
    assert "regression:** YES" in log


def test_both_demos_use_the_same_factory_and_get_different_tools(settings, tmp_path):
    hr = _run(tmp_path / "hr", settings, HR / "docs", (HR / "brief.txt").read_text(), HR / "answers.json", target=0)
    sp = _run(tmp_path / "sp", settings, SPARES / "docs", (SPARES / "brief.txt").read_text(), SPARES / "answers.json",
              target=0)
    hr_tools = {t.name for t in hr.definition.tools}
    sp_tools = {t.name for t in sp.definition.tools}
    assert "weather" not in hr_tools and "csv_lookup" not in hr_tools
    assert "csv_lookup" in sp_tools
    assert hr.stop_reason.startswith("target reached")


def test_factory_code_has_no_demo_specific_strings():
    banned = ["harbourline", "casual leave", "nordic", "oceanic", "konkan", "spares_catalogue", "shore staff"]
    for path in (PROJECT_ROOT / "forgeai").rglob("*.py"):
        text = path.read_text().lower()
        for word in banned:
            assert word not in text, f"{word!r} found in {path.name}"
    for path in (PROJECT_ROOT / "prompts").glob("*.md"):
        text = path.read_text().lower()
        assert not any(w in text for w in banned if w != "casual leave"), path.name


def test_optimizer_escalates_to_next_section_then_stops(settings):
    llm = mock_llm(settings)
    run = FactoryRun("brief", FIXTURES / "mini_corpus", settings.cache_dir / "run", llm)
    run.load_documents()
    run.intake(no_answers)
    run.check_groundability()
    definition = run.generate()
    evalset = EvalSet(cases=[EvalCase(case_id="c2", category="refusal", question="q2", expected_behavior="refuse",
                                      refusal_reason="r")], generator_prompts={}, provider="mock", model="m")
    from forgeai.diagnose import diagnose
    results = diagnose([_r(case_id="c2", expected="refuse", refusal_correct=False, category="refusal")])
    tried: set[str] = set()
    targets = [c.target for _ in range(3) for c in optimize(definition, results, evalset, llm, tried).changes]
    assert targets == ["prompt.refusal", "prompt.scope"]  # third attempt: nothing new left to try
