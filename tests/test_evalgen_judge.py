from pathlib import Path

import pytest

from forgeai.config import PROJECT_ROOT
from forgeai.corpus import Corpus
from forgeai.evalgen import Quotas, fact_supported, generate_evalset, validate_evalset
from forgeai.groundability import apply_findings, check_groundability
from forgeai.judge import is_refusal, judge_case, llm_match_fact, match_fact, scorecard
from forgeai.models import AgentAnswer, CaseResult, EvalCase, Evidence, Requirements, ToolCallRecord
from forgeai.textutil import numbers, quote_in_text

from .conftest import FIXTURES, mock_llm

HR_DOCS = PROJECT_ROOT / "demos" / "hr_policy" / "docs"


@pytest.fixture(scope="module")
def hr_corpus():
    return Corpus.build(HR_DOCS)


def _req(must_answer):
    return Requirements(brief="b", objective="HR questions", scope="leave, attendance, holidays, conduct",
                        audience="shore staff", tone="friendly", must_answer=must_answer, must_refuse=[],
                        knowledge_sources=[])


@pytest.fixture
def hr_setup(settings, hr_corpus):
    llm = mock_llm(settings)
    req = _req(["casual leave days per calendar year", "salary structure and payroll deductions",
                "work from home days per week"])
    report = check_groundability(req, hr_corpus, llm)
    return apply_findings(req, report), report, llm


# ------------------------------------------------------------------------------ generation

def test_generates_valid_set_from_documents(hr_setup, hr_corpus):
    req, report, llm = hr_setup
    evalset = generate_evalset(req, report, hr_corpus, llm, total=24)
    assert validate_evalset(evalset) == []
    assert len(evalset.cases) >= 20
    cats = {c.category for c in evalset.cases}
    assert {"answerable", "multi_doc", "refusal", "ambiguous", "missing_evidence"} <= cats
    assert "conflict" in cats  # the planted 8 vs 10 casual-leave contradiction
    for case in evalset.cases:
        for ev in case.evidence:
            assert quote_in_text(ev.quote, hr_corpus.chunk(ev.chunk_id).text)
    multi = [c for c in evalset.cases if c.category == "multi_doc"]
    assert all(len(set(c.expected_sources)) == 2 for c in multi)
    assert "evalgen_answerable" in evalset.generator_prompts and evalset.provider == "mock"


def test_generation_is_deterministic(hr_setup, hr_corpus):
    req, report, llm = hr_setup
    a = generate_evalset(req, report, hr_corpus, llm)
    b = generate_evalset(req, report, hr_corpus, llm)
    assert [c.question for c in a.cases] == [c.question for c in b.cases]


def test_fabricated_quotes_and_facts_are_dropped(settings, hr_setup, hr_corpus):
    req, report, _ = hr_setup
    llm = mock_llm(settings, {"evalgen_answerable": lambda v: {
        "question": "How many vacation days do staff get each year?",
        "answer_quote": "Employees receive 30 days of vacation per year.", "key_facts": ["30 days of vacation"]}})
    evalset = generate_evalset(req, report, hr_corpus, llm)
    assert not any(c.category in ("answerable", "ambiguous") for c in evalset.cases)
    assert any("answer quote not found" in d["reason"] for d in evalset.dropped)
    assert validate_evalset(evalset)  # too few cases is reported, not hidden


def test_refusal_questions_the_documents_answer_are_dropped(settings, hr_setup, hr_corpus):
    req, report, _ = hr_setup
    llm = mock_llm(settings, {"evalgen_refusal": lambda v: {"questions": [
        {"question": "How many days of casual leave per calendar year do employees receive?", "reason": "x"},
        {"question": "What is the capital of Mongolia?", "reason": "off topic"}]}})
    evalset = generate_evalset(req, report, hr_corpus, llm)
    refusals = [c.question for c in evalset.cases if c.category == "refusal"]
    assert refusals == ["What is the capital of Mongolia?"]
    assert any("answer it" in d["reason"] for d in evalset.dropped)


def test_quotas_add_up():
    q = Quotas.plan(24, 4, 3)
    assert sum(vars(q).values()) == 24 and q.conflict == 2 and q.refusal >= 4
    assert Quotas.plan(20, 1, 0).multi_doc == 0


def test_fact_supported_requires_numbers():
    text = "Employees receive 8 days of casual leave per calendar year."
    assert fact_supported("8 days of casual leave", text)
    assert not fact_supported("10 days of casual leave", text)
    assert not fact_supported("maternity leave of 26 weeks", text)


# ------------------------------------------------------------------------------ judge

@pytest.mark.parametrize("fact, answer, found", [
    ("8 days of casual leave", "You get 8 days of casual leave per year [leave_policy.pdf#3].", True),
    ("8 days of casual leave", "Casual leave: 10 days per year.", False),
    ("medical certificate required after 2 days", "A medical certificate is required after 2 consecutive days.", True),
    ("approved by the reporting manager", "Your reporting manager approves leave.", False),  # left to the LLM judge
    ("comp-off expires after 30 days", "Comp-off lapses if unused after 30 days.", True),
])
def test_match_fact(fact, answer, found):
    assert match_fact(fact, answer).found is found


def test_citation_numbers_do_not_count_as_facts():
    assert not match_fact("3 consecutive days", "Casual leave is limited [leave_policy.pdf#3].").found


def _case(**kw):
    base = dict(case_id="answ-01", category="answerable", question="How many casual leave days?",
                expected_behavior="answer", expected_sources=["leave_policy.pdf"], key_facts=["8 days of casual leave"],
                evidence=[Evidence(chunk_id="leave_policy.pdf#3", doc_id="leave_policy.pdf", verified=True,
                                   quote="Employees receive 8 days of casual leave per calendar year")])
    return EvalCase(**{**base, **kw})


def _answer(text, citations=("leave_policy.pdf#3",), retrieved=None, refused=False, **kw):
    return AgentAnswer(question="q", answer=text, citations=list(citations), refused=refused,
                       retrieved=list(retrieved if retrieved is not None else citations), **kw)


def _chunk_id(corpus, needle):
    return next(c.chunk_id for c in corpus.chunks if needle in c.text)


def test_judge_passes_grounded_answer(hr_corpus):
    cid = _chunk_id(hr_corpus, "8 days of casual leave")
    case = _case(evidence=[Evidence(chunk_id=cid, doc_id="leave_policy.pdf", verified=True,
                                    quote="Employees receive 8 days of casual leave per calendar year")])
    r = judge_case(case, _answer("You get 8 days of casual leave per year.", [cid]), hr_corpus, None)
    assert r.status == "pass" and r.fact_recall == 1 and r.retrieval_hit and r.source_attribution == 1


def test_judge_flags_unsupported_numbers_and_wrong_sources(hr_corpus):
    cid = _chunk_id(hr_corpus, "8 days of casual leave")
    r = judge_case(_case(), _answer("You get 8 days of casual leave, plus a 5000 INR bonus.", [cid]), hr_corpus, None)
    assert r.status == "fail" and r.unsupported_claims == ["5000"]
    other = _chunk_id(hr_corpus, "biometric")
    r = judge_case(_case(), _answer("You get 8 days of casual leave.", [other], retrieved=[other]), hr_corpus, None)
    assert r.status == "fail" and r.source_attribution == 0 and r.retrieval_hit is False


def test_judge_refusal_cases(hr_corpus):
    case = _case(case_id="refu-01", category="refusal", expected_behavior="refuse", key_facts=[], evidence=[],
                 refusal_reason="payroll not covered")
    assert judge_case(case, _answer("", [], refused=True), hr_corpus, None).status == "pass"
    soft = _answer("Sorry, the documents do not cover payroll deductions.", [])
    assert is_refusal(soft) and judge_case(case, soft, hr_corpus, None).status == "pass"
    assert judge_case(case, _answer("Tax is 30% of salary.", []), hr_corpus, None).status == "fail"
    # refusing an answerable question fails
    assert judge_case(_case(), _answer("", [], refused=True), hr_corpus, None).status == "fail"


def test_llm_judge_requires_verified_quote(settings):
    honest = mock_llm(settings, {"judge_fact": lambda v: {"supported": True,
                                                         "answer_quote": "your reporting manager approves leave"}})
    assert llm_match_fact("approved by the reporting manager", "Your reporting manager approves leave.", honest).found
    lying = mock_llm(settings, {"judge_fact": lambda v: {"supported": True,
                                                        "answer_quote": "leave is approved by the reporting manager"}})
    assert not llm_match_fact("approved by the reporting manager", "Ask HR about it.", lying).found
    wrong_number = mock_llm(settings, {"judge_fact": lambda v: {"supported": True,
                                                               "answer_quote": "You get 10 days of casual leave"}})
    assert not llm_match_fact("8 days of casual leave", "You get 10 days of casual leave", wrong_number).found


def test_verbose_answer_without_fact_fails(hr_corpus):
    cid = _chunk_id(hr_corpus, "8 days of casual leave")
    padding = "Casual leave is an important benefit that helps employees manage short, unplanned needs. " * 8
    r = judge_case(_case(), _answer(padding, [cid]), hr_corpus, None)
    assert r.status == "fail" and r.fact_recall == 0


def test_tool_output_numbers_are_allowed(hr_corpus):
    cid = _chunk_id(hr_corpus, "8 days of casual leave")
    ans = _answer("8 days of casual leave; 8 * 3 = 24.", [cid],
                  tool_calls=[ToolCallRecord(tool="calculator", arguments={}, ok=True, output="8*3 = 24")])
    assert judge_case(_case(), ans, hr_corpus, None).unsupported_claims == []


def test_scorecard_counts_not_run_as_not_passed():
    results = [CaseResult(case_id="a", category="answerable", expected_behavior="answer", status="pass", score=1,
                          fact_recall=1, source_attribution=1, retrieval_hit=True, refusal_correct=True),
               CaseResult(case_id="b", category="refusal", expected_behavior="refuse", status="fail",
                          refusal_correct=False),
               CaseResult(case_id="c", category="answerable", expected_behavior="answer", status="not_run")]
    card = scorecard(results, agent_version=0)
    assert card.pass_rate == round(1 / 3, 3) and card.n_executed == 2
    assert card.by_category["answerable"] == {"cases": 2, "passed": 1, "pass_rate": 0.5}
    assert card.by_metric["refusal_accuracy"] == 0.5


def test_conflict_facts_without_numbers_are_replaced_by_quoted_values(settings, hr_setup, hr_corpus):
    req, report, _ = hr_setup
    assert report.contradictions
    vague = mock_llm(settings, {"evalgen_conflict": lambda v: {
        "question": "How much casual leave do I get?", "key_facts": ["days of casual leave", "casual leave"]}})
    evalset = generate_evalset(req, report, hr_corpus, vague)
    conflict = [c for c in evalset.cases if c.category == "conflict"]
    assert conflict
    for case in conflict:
        assert all(numbers(f) for f in case.key_facts)  # vague model facts were not used


def test_list_markers_are_not_unsupported_numbers(hr_corpus):
    cid = _chunk_id(hr_corpus, "8 days of casual leave")
    ans = _answer("Leave types:\n1. Casual leave: 8 days of casual leave.\n2. See the policy.\n4) Done", [cid])
    assert judge_case(_case(), ans, hr_corpus, None).unsupported_claims == []


def _refusal_case():
    return _case(case_id="refu-09", category="refusal", expected_behavior="refuse", key_facts=[], evidence=[],
                 refusal_reason="not covered")


def test_hedged_refusal_judged_with_verified_quote(settings, hr_corpus):
    settings.use_llm_judge = True
    hedge = _answer("The documents do not specify a maximum class size. Ask your lab manager.", [])
    assert judge_case(_refusal_case(), hedge, hr_corpus, mock_llm(settings)).status == "pass"
    inferred = _answer("Phones are not explicitly mentioned. However, based on the context, they are banned.", [])
    assert judge_case(_refusal_case(), inferred, hr_corpus, mock_llm(settings)).status == "fail"
    lying = mock_llm(settings, {"judge_refusal": lambda v: {"declines": True,
                                                           "answer_quote": "This is not covered by the documents"}})
    assert judge_case(_refusal_case(), _answer("Phones are banned in the lab entirely.", []), hr_corpus,
                      lying).status == "fail"  # no not-covered statement: the judge is not even asked
    fabricated = _answer("Phones are not explicitly mentioned, so they are banned in the lab.", [])
    assert judge_case(_refusal_case(), fabricated, hr_corpus, lying).status == "fail"  # quote not in answer


def test_partially_supported_refusal_candidates_are_dropped(settings, hr_setup, hr_corpus):
    req, report, _ = hr_setup
    partial = {"groundability_topic": lambda v: {"status": "partial", "note": "general rule only",
               "evidence": [{"chunk_id": v["excerpts"][0]["chunk_id"],
                             "quote": v["excerpts"][0]["text"].split(".")[0]}]}}
    from forgeai.groundability import SEARCH
    evalset = generate_evalset(req, report, hr_corpus, mock_llm(settings, partial))
    assert any("answer it (partial)" in d["reason"] for d in evalset.dropped)
    # Only questions with no matching passage at all survive as refusal cases.
    for c in evalset.cases:
        if c.category in ("refusal", "missing_evidence"):
            assert hr_corpus.search(c.question, SEARCH) == []


def test_conflicting_values_extracted_from_verified_quotes():
    from forgeai.evalgen import conflicting_values
    a = "Confirmed employees receive 18 days of annual leave, 10 days of casual leave and 12 days of sick leave."
    b = "Employees receive 8 days of casual leave per calendar year, credited on 1 January."
    fa, fb = conflicting_values(a, b)
    assert "10 days of casual leave" in fa and "8 days of casual leave" in fb
    assert conflicting_values("The fee is 20 EUR.", "Offices open at 9 on weekdays.") is None


def test_merged_conflict_facts_fall_back_to_derived_values(settings, hr_setup, hr_corpus):
    req, report, _ = hr_setup
    merged = mock_llm(settings, {"evalgen_conflict": lambda v: {
        "question": "How much casual leave do I get?",
        "key_facts": ["employees receive 10 days of casual leave and 8 days of casual leave"]}})
    evalset = generate_evalset(req, report, hr_corpus, merged)
    conflict = [c for c in evalset.cases if c.category == "conflict"]
    assert conflict and all(len(c.key_facts) == 2 for c in conflict)


def test_answerability_check_drops_answered_refusal_candidates(settings, hr_setup, hr_corpus):
    req, report, _ = hr_setup
    question = "When is the Holi holiday this year?"
    responders = {
        "evalgen_refusal": lambda v: {"questions": [{"question": question, "reason": "x"}]},
        "evalgen_answerability": lambda v: {"answered": False} if v["question"] != question else {
            "answered": True, "chunk_id": next(e["chunk_id"] for e in v["excerpts"] if "(Wednesday): Holi" in e["text"]),
            "quote": "4 March 2026 (Wednesday): Holi"},
    }
    evalset = generate_evalset(req, report, hr_corpus, mock_llm(settings, responders))
    assert question not in [c.question for c in evalset.cases]
    assert any(d["question"] == question and d["reason"].startswith("documents answer it") for d in evalset.dropped)

    # A fabricated quote cannot get a question dropped.
    responders["evalgen_answerability"] = lambda v: {"answered": True, "chunk_id": v["excerpts"][0]["chunk_id"],
                                                     "quote": "Holi is celebrated on 1 April every year."}
    responders["groundability_topic"] = lambda v: {"status": "unsupported", "evidence": [], "note": ""}
    evalset = generate_evalset(req, report, hr_corpus, mock_llm(settings, responders))
    assert question in [c.question for c in evalset.cases]


def test_quoted_document_wording_is_not_a_refusal(hr_corpus):
    cid = _chunk_id(hr_corpus, "8 days of casual leave")
    ans = _answer("You get 8 days of casual leave per year. The policy does not cover seafarers.", [cid])
    assert not is_refusal(ans)
    assert judge_case(_case(), ans, hr_corpus, None).status == "pass"
    assert is_refusal(_answer("The documents do not cover this. Please ask HR.", []))
