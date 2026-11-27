import pytest

from forgeai.corpus import Corpus
from forgeai.groundability import apply_findings, check_groundability, check_topic
from forgeai.intake import MAX_QUESTIONS, no_answers, notes_answerer, run_intake
from forgeai.models import ClarifyingQuestion, Requirements

from .conftest import FIXTURES, mock_llm

MINI = FIXTURES / "mini_corpus"
BRIEF = ("I need an assistant for staff travel questions: booking rules, meal allowances and laptop security. "
         "It should also explain the company pension scheme.")


@pytest.fixture
def corpus():
    return Corpus.build(MINI)


def _draft(**overrides):
    base = {"objective": "o", "scope": "s", "audience": "a", "tone": "t",
            "must_answer": ["meal allowance"], "must_refuse": [], "required_capabilities": [],
            "output_format": "short", "questions": []}
    return lambda v: {**base, **overrides}


def test_intake_unattended_records_assumptions(settings, corpus):
    req = run_intake(BRIEF, corpus, mock_llm(settings), no_answers)
    assert isinstance(req, Requirements)
    assert req.knowledge_sources == ["hotels.csv", "security.txt", "travel_policy.md"]
    assert req.questions and all(q.answer is None and q.assumption for q in req.questions)
    assert req.assumptions == [q.assumption for q in req.questions]
    assert any("pension" in t for t in req.must_answer)  # brief topic kept even if docs lack it


def test_intake_caps_and_dedupes_questions(settings, corpus):
    subjects = ["audience", "tone", "hotels", "laptops", "receipts", "currency", "approvals", "visas", "taxis"]
    qs = [{"question": f"What should the assistant say about {s}?", "reason": "r", "default_assumption": "d"}
          for s in subjects]
    qs.insert(1, {"question": "What should the assistant say about audience?", "reason": "dup",
                  "default_assumption": "d"})
    llm = mock_llm(settings, {"intake_analyze": _draft(questions=qs)})
    req = run_intake(BRIEF, corpus, llm, no_answers)
    assert len(req.questions) == MAX_QUESTIONS
    assert [q.question.split()[-1] for q in req.questions] == ["audience?", "tone?", "hotels?", "laptops?",
                                                                "receipts?"]


def test_intake_cleans_topics(settings, corpus):
    llm = mock_llm(settings, {"intake_analyze": _draft(must_answer=["Meal allowance.", "meal allowance", " ", "booking"])})
    assert run_intake(BRIEF, corpus, llm, no_answers).must_answer == ["Meal allowance", "booking"]


def test_finalize_cannot_drop_topics(settings, corpus):
    responders = {
        "intake_analyze": _draft(must_answer=["meal allowance", "laptop passwords"],
                                 questions=[{"question": "Who is the audience?", "reason": "r",
                                             "default_assumption": "staff"}]),
        "intake_finalize": lambda v: {**v["draft"], "must_answer": ["meal allowance"], "audience": "engineers"},
    }
    req = run_intake(BRIEF, corpus, mock_llm(settings, responders), lambda q: "engineers")
    assert req.audience == "engineers"
    assert "laptop passwords" in req.must_answer
    assert req.questions[0].answer == "engineers"


def test_empty_brief_rejected(settings, corpus):
    with pytest.raises(ValueError):
        run_intake("   ", corpus, mock_llm(settings), no_answers)


def test_notes_answerer_matches_by_overlap_and_uses_each_note_once():
    answer = notes_answerer(["The audience is engineers in the shore office.", "Tone should be formal."])
    q = lambda text: ClarifyingQuestion(question=text, reason="")
    assert answer(q("Who is the intended audience?")) == "The audience is engineers in the shore office."
    assert answer(q("Who is the audience exactly?")) is None  # note already used; the other doesn't match
    assert answer(q("What tone should answers have?")) == "Tone should be formal."


def test_groundability_supported_and_unsupported(settings, corpus):
    req = run_intake(BRIEF, corpus, mock_llm(settings), no_answers)
    req.must_answer = ["daily meal allowance international trips", "company pension scheme contributions"]
    report = check_groundability(req, corpus, mock_llm(settings))
    status = {f.topic: f.status for f in report.findings}
    assert status["daily meal allowance international trips"] == "supported"
    assert status["company pension scheme contributions"] == "unsupported"
    supported = report.findings[0]
    assert supported.evidence and all(e.verified for e in supported.evidence)
    assert supported.evidence[0].doc_id == "travel_policy.md"

    updated = apply_findings(req, report)
    assert updated.unsupported_requirements == ["company pension scheme contributions"]
    assert any("pension" in r and "not covered" in r for r in updated.must_refuse)


def test_groundability_downgrades_fabricated_quotes(settings, corpus):
    lying = {"groundability_topic": lambda v: {
        "status": "supported", "note": "",
        "evidence": [{"chunk_id": v["excerpts"][0]["chunk_id"],
                      "quote": "Employees receive a pension contribution of 12 percent of salary."}]}}
    finding, _ = check_topic("meal allowance", corpus, mock_llm(settings, lying))
    assert finding.status == "unsupported" and finding.downgraded and not finding.evidence


def test_groundability_rejects_quotes_from_chunks_not_shown(settings, corpus):
    sneaky = {"groundability_topic": lambda v: {
        "status": "supported", "note": "",
        "evidence": [{"chunk_id": "security.txt#0", "quote": "Laptops must be locked with a password"}]}}
    finding, _ = check_topic("daily meal allowance", corpus, mock_llm(settings, sneaky))
    assert finding.status == "unsupported"


def test_groundability_no_hits_needs_no_llm(settings, corpus):
    llm = mock_llm(settings)
    finding, _ = check_topic("zzzz qqqq", corpus, llm)
    assert finding.status == "unsupported" and llm.provider.calls == []


def test_contradiction_detected_between_documents(settings, tmp_path):
    (tmp_path / "policy.md").write_text("# Leave\nEmployees receive 8 days of casual leave per year.\n")
    (tmp_path / "handbook.md").write_text("# Summary\nEmployees receive 10 days of casual leave per year.\n")
    corpus = Corpus.build(tmp_path)
    req = Requirements(brief="b", objective="o", scope="s", audience="a", tone="t",
                       must_answer=["casual leave days per year"], must_refuse=[], knowledge_sources=[])
    report = check_groundability(req, corpus, mock_llm(settings))
    assert len(report.contradictions) == 1
    c = report.contradictions[0]
    assert {c.a.doc_id, c.b.doc_id} == {"policy.md", "handbook.md"} and c.a.verified and c.b.verified


def test_unverifiable_contradiction_is_dropped(settings, tmp_path):
    (tmp_path / "a.md").write_text("Employees receive 8 days of casual leave per year.\n")
    (tmp_path / "b.md").write_text("Casual leave cannot be carried forward to next year.\n")
    corpus = Corpus.build(tmp_path)
    fake = {"groundability_conflict": lambda v: {"conflicts": [{
        "a_chunk_id": "a.md#0", "a_quote": "Employees receive 8 days of casual leave per year.",
        "b_chunk_id": "b.md#0", "b_quote": "Employees receive 12 days of casual leave per year.",
        "explanation": "invented"}]}}
    req = Requirements(brief="b", objective="o", scope="s", audience="a", tone="t",
                       must_answer=["casual leave per year"], must_refuse=[], knowledge_sources=[])
    assert check_groundability(req, corpus, mock_llm(settings, fake)).contradictions == []


def test_questions_with_invented_fact_assumptions_are_dropped(settings, corpus):
    qs = [{"question": "How far in advance must leave be requested?", "reason": "r",
           "default_assumption": "Employees must apply 14 days in advance."},
          {"question": "Should answers be formal or casual?", "reason": "r",
           "default_assumption": "Use a neutral, friendly tone."}]
    llm = mock_llm(settings, {"intake_analyze": _draft(questions=qs)})
    req = run_intake(BRIEF, corpus, llm, no_answers)
    assert [q.question for q in req.questions] == ["Should answers be formal or casual?"]


def test_tool_capabilities_are_not_judged_against_documents(settings, corpus):
    req = Requirements(brief="b", objective="o", scope="s", audience="a", tone="t", knowledge_sources=[],
                       must_answer=["check weather forecast at the destination", "convert costs to another currency"],
                       must_refuse=[], required_capabilities=["check weather forecast at the destination",
                                                              "convert costs to another currency"])
    report = check_groundability(req, corpus, mock_llm(settings))
    by_topic = {f.topic: f for f in report.findings}
    assert by_topic["check weather forecast at the destination"].tool == "weather"
    assert by_topic["check weather forecast at the destination"].status == "supported"
    # No tool provides exchange rates, so this one must still be checked against the documents.
    assert by_topic["convert costs to another currency"].status == "unsupported"
    assert by_topic["convert costs to another currency"].tool is None


def test_unsupported_topic_that_names_a_tool_capability_is_kept(settings, corpus):
    # Intake forgot to list the capability; the topic wording still names it.
    req = Requirements(brief="b", objective="o", scope="s", audience="a", tone="t", knowledge_sources=[],
                       must_answer=["weather check at the destination", "order total calculation",
                                    "cost conversion to another currency"],
                       must_refuse=[], required_capabilities=[])
    report = check_groundability(req, corpus, mock_llm(settings))
    by_topic = {f.topic: f for f in report.findings}
    assert by_topic["weather check at the destination"].tool == "weather"
    assert by_topic["order total calculation"].tool == "calculator"
    assert by_topic["cost conversion to another currency"].status == "unsupported"

    from forgeai.generator import gate_tools
    selected, notes = gate_tools([], apply_findings(req, report), corpus, report)
    assert {t.name for t in selected} >= {"weather", "calculator"}
