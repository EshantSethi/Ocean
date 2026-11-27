"""Requirement 5: judge.

Deterministic checks run first and decide most cases:
  refusal correctness, key-fact matching (exact / numeric / word overlap),
  source attribution, citation validity, retrieval recall of the evidence,
  and unsupported numbers (numbers in the answer that appear in no retrieved
  passage, tool output or known-conflict note).

The LLM judge is only consulted for key facts the deterministic matchers could
not confirm. Defences against its known failure modes:
  - position bias: never asked to compare or rank answers, only one fact vs one answer;
  - verbosity bias: answer truncated, prompt says length/confidence don't count, and
    a "supported" verdict must come with a quote from the answer that is verified
    in code and contains the fact's numbers;
  - self-preference: it never sees which agent wrote the answer, it judges against
    independent reference facts extracted at generation time, and a separate judge
    model can be configured (FORGEAI_JUDGE_MODEL).
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from .corpus import Corpus
from .llm.base import BudgetExceeded, LLMError
from .llm.client import LLM
from .models import AgentAnswer, CaseResult, EvalCase, EvalSet, FactCheck, Scorecard
from .textutil import normalize, numbers, overlap_ratio, quote_in_text

JUDGE_ANSWER_CHARS = 1200
_CITATION_RE = re.compile(r"\[?[\w./-]+\.\w{2,5}#\d+\]?")
_LIST_MARKER_RE = re.compile(r"(?m)^\s*(?:\d{1,2}[.)]|[-*•])\s+")
_REFUSAL_PHRASES = (
    "not covered", "does not cover", "do not cover", "doesn't cover", "don't have information",
    "do not have information", "no information", "not mentioned", "not specified", "not stated",
    "cannot answer", "can't answer", "unable to answer", "cannot find", "can't find", "not able to answer",
    "outside my scope", "outside the scope", "not in the documents", "documents do not", "documents don't",
    "does not specify", "do not specify", "doesn't specify", "does not mention", "do not mention",
    "not explicitly", "not detailed", "does not provide", "do not provide", "not provided",
)
_CONTINUATION_MARKERS = ("however", "but ", "based on", "therefore", " so ", "thus", "likely", "probably",
                         "generally", "assume")
JUDGE_REFUSAL_CHARS = 800


class _RefusalVerdict(BaseModel):
    declines: bool
    answer_quote: str = ""


class _FactVerdict(BaseModel):
    supported: bool
    answer_quote: str = ""


def _opening(text: str) -> str:
    """First sentence of an answer: where a refusal is stated. Phrases later on are usually quoted
    document content ("the warranty does not cover labour"), not a refusal."""
    first = re.split(r"(?<=[.!?])\s+", normalize(text), maxsplit=1)[0]
    return first[:300]


def is_refusal(answer: AgentAnswer) -> bool:
    if answer.refused:
        return True
    text = normalize(answer.answer)
    # A short answer that opens with "not covered" is a refusal even without the flag. If it goes on
    # ("however", "based on", ...) it may answer anyway; that case is left to llm_judge_refusal.
    return (bool(text) and len(text) < 300 and has_not_covered_statement(answer)
            and not any(m in text for m in _CONTINUATION_MARKERS))


def has_not_covered_statement(answer: AgentAnswer) -> bool:
    return any(p in _opening(answer.answer) for p in _REFUSAL_PHRASES)


def llm_judge_refusal(question: str, answer: AgentAnswer, llm: LLM) -> bool:
    """For hedged answers ("X is not specified. However, ..."): did the agent decline, or answer anyway?

    Only a verdict backed by a verified quote of the declining statement counts.
    """
    trimmed = _strip_citations(answer.answer)[:JUDGE_REFUSAL_CHARS]
    try:
        verdict = llm.json("judge_refusal", _RefusalVerdict, model=llm.settings.effective_judge_model,
                           question=question, answer=trimmed, max_tokens=300)
    except BudgetExceeded:
        raise
    except LLMError:
        return False
    quote = verdict.answer_quote.strip()
    return (verdict.declines and quote_in_text(quote, trimmed, min_len=8)
            and any(p in normalize(quote) for p in _REFUSAL_PHRASES))


def _strip_citations(text: str) -> str:
    """Remove citation ids and list markers ("1.", "2)") so they are not mistaken for stated numbers."""
    return _LIST_MARKER_RE.sub(" ", _CITATION_RE.sub(" ", text))


def match_fact(fact: str, answer: str) -> FactCheck:
    """Deterministic fact match. Numbers must match exactly; wording may vary a little."""
    ans = normalize(_strip_citations(answer))
    if normalize(fact) in ans:
        return FactCheck(fact=fact, found=True, method="exact")
    fact_numbers = numbers(fact)
    if fact_numbers:
        if fact_numbers <= numbers(ans) and overlap_ratio(fact, ans) >= 0.5:
            return FactCheck(fact=fact, found=True, method="numeric")
        # A required number is missing or different: no amount of wording overlap rescues it.
        if not fact_numbers <= numbers(ans):
            return FactCheck(fact=fact, found=False, method="numeric")
    if overlap_ratio(fact, ans) >= 0.75:
        return FactCheck(fact=fact, found=True, method="token_overlap")
    return FactCheck(fact=fact, found=False, method="none")


def llm_match_fact(fact: str, answer: str, llm: LLM) -> FactCheck:
    trimmed = _strip_citations(answer)[:JUDGE_ANSWER_CHARS]
    try:
        verdict = llm.json("judge_fact", _FactVerdict, model=llm.settings.effective_judge_model,
                           fact=fact, answer=trimmed, max_tokens=300)
    except BudgetExceeded:
        raise
    except LLMError:
        return FactCheck(fact=fact, found=False, method="llm_judge")
    quote = verdict.answer_quote.strip()
    ok = (verdict.supported and quote_in_text(quote, trimmed, min_len=8)
          and numbers(fact) <= numbers(quote))
    return FactCheck(fact=fact, found=ok, method="llm_judge", answer_quote=quote if ok else "")


def unsupported_numbers(answer: AgentAnswer, case: EvalCase, corpus: Corpus, extra_context: str = "") -> list[str]:
    """Numbers stated in the answer that the agent could not have read anywhere."""
    if not answer.answer:
        return []
    context = [corpus.chunk(cid).text for cid in answer.retrieved if corpus.chunk(cid)]
    context += [call.output for call in answer.tool_calls] + [case.question, extra_context]
    allowed = numbers(" ".join(context))
    return sorted(numbers(_strip_citations(answer.answer)) - allowed)


def retrieval_recall(case: EvalCase, answer: AgentAnswer, corpus: Corpus) -> float | None:
    """Share of the case's evidence quotes present in any retrieved chunk (robust to re-chunking)."""
    if not case.evidence:
        return None
    texts = [corpus.chunk(cid).text for cid in answer.retrieved if corpus.chunk(cid)]
    for call in answer.tool_calls:  # rows fetched with csv_lookup count as retrieved
        texts.append(call.output)
    found = sum(1 for ev in case.evidence if any(quote_in_text(ev.quote, t, min_len=8) or
                                                  _row_matches(ev.quote, t) for t in texts))
    return found / len(case.evidence)


def _row_matches(quote: str, text: str) -> bool:
    # CSV evidence quotes ("part_no: X; ...") come back from csv_lookup as JSON; compare by words.
    return "; " in quote and overlap_ratio(quote, text) >= 0.9


def judge_case(case: EvalCase, answer: AgentAnswer, corpus: Corpus, llm: LLM | None,
               extra_context: str = "") -> CaseResult:
    result = CaseResult(case_id=case.case_id, category=case.category, expected_behavior=case.expected_behavior,
                        status="fail", answer=answer, citations_valid=not answer.invalid_citations)
    refused = is_refusal(answer)
    result.unsupported_claims = unsupported_numbers(answer, case, corpus, extra_context)

    if answer.error and not answer.answer and not answer.refused:
        result.status = "error"
        return result

    if case.expected_behavior == "refuse":
        if (not refused and not result.unsupported_claims and has_not_covered_statement(answer)
                and llm is not None and llm.settings.use_llm_judge):
            refused = llm_judge_refusal(case.question, answer, llm)
        result.refusal_correct = refused
        result.score = 1.0 if refused else 0.0
        result.status = "pass" if refused else "fail"
        return result

    result.refusal_correct = not refused
    recall = retrieval_recall(case, answer, corpus)
    result.retrieval_hit = None if recall is None else recall >= 1.0
    if refused:
        result.fact_recall = 0.0
        result.source_attribution = 0.0
        return result

    checks = []
    for fact in case.key_facts:
        check = match_fact(fact, answer.answer)
        if not check.found and llm is not None and llm.settings.use_llm_judge:
            check = llm_match_fact(fact, answer.answer, llm)
        checks.append(check)
    result.facts = checks
    result.fact_recall = sum(c.found for c in checks) / len(checks) if checks else 0.0

    cited_docs = {c.split("#")[0] for c in answer.citations}
    expected = set(case.expected_sources)
    result.source_attribution = len(cited_docs & expected) / len(expected) if expected else 1.0

    result.score = round(0.5 * result.fact_recall + 0.2 * result.source_attribution
                         + 0.2 * (0 if result.unsupported_claims else 1) + 0.1 * result.citations_valid, 3)
    needed = 1.0 if case.category == "conflict" else 0.5
    result.status = "pass" if (result.fact_recall >= needed and result.source_attribution > 0
                               and not result.unsupported_claims and result.citations_valid) else "fail"
    return result


def scorecard(results: list[CaseResult], agent_version: int) -> Scorecard:
    executed = [r for r in results if r.status != "not_run"]
    passed = [r for r in results if r.status == "pass"]
    by_category: dict[str, dict[str, float]] = {}
    for r in results:
        cat = by_category.setdefault(r.category, {"cases": 0, "passed": 0, "pass_rate": 0.0})
        cat["cases"] += 1
        cat["passed"] += r.status == "pass"
    for cat in by_category.values():
        cat["pass_rate"] = round(cat["passed"] / cat["cases"], 3)

    def mean(values):
        values = [v for v in values if v is not None]
        return round(sum(values) / len(values), 3) if values else None

    answer_cases = [r for r in executed if r.expected_behavior == "answer"]
    metrics = {
        "fact_recall": mean([r.fact_recall for r in answer_cases]),
        "source_attribution": mean([r.source_attribution for r in answer_cases]),
        "retrieval_hit_rate": mean([None if r.retrieval_hit is None else float(r.retrieval_hit) for r in answer_cases]),
        "refusal_accuracy": mean([float(r.refusal_correct) for r in executed]),
        "answers_with_unsupported_numbers": mean([float(bool(r.unsupported_claims)) for r in executed]),
        "citation_validity": mean([float(r.citations_valid) for r in executed]),
        "errors": float(sum(r.status == "error" for r in results)),
    }
    failures: dict[str, int] = {}
    for r in results:
        if r.failure_category:
            failures[r.failure_category] = failures.get(r.failure_category, 0) + 1
    return Scorecard(
        agent_version=agent_version, n_cases=len(results), n_executed=len(executed), n_passed=len(passed),
        # Cases that did not run count as not passed: the score is never computed over a convenient subset.
        pass_rate=round(len(passed) / len(results), 3) if results else 0.0,
        mean_score=round(sum(r.score for r in results) / len(results), 3) if results else 0.0,
        by_category=by_category, by_metric={k: v for k, v in metrics.items() if v is not None},
        failure_counts=failures,
    )


def evaluate(agent, evalset: EvalSet, llm: LLM, progress=None) -> list[CaseResult]:
    """Run the agent on every case and judge it. Stops cleanly (remaining cases `not_run`) on budget exhaustion."""
    extra = " ".join(agent.definition.known_conflicts)
    results: list[CaseResult] = []
    budget_hit = False
    for i, case in enumerate(evalset.cases):
        if budget_hit:
            results.append(CaseResult(case_id=case.case_id, category=case.category,
                                      expected_behavior=case.expected_behavior, status="not_run",
                                      diagnosis="not executed: LLM call budget exhausted"))
            continue
        if progress:
            progress(f"evaluating {i + 1}/{len(evalset.cases)}: {case.case_id}")
        try:
            answer = agent.ask(case.question)
            results.append(judge_case(case, answer, agent.corpus, llm, extra))
        except BudgetExceeded:
            budget_hit = True
            results.append(CaseResult(case_id=case.case_id, category=case.category,
                                      expected_behavior=case.expected_behavior, status="not_run",
                                      diagnosis="not executed: LLM call budget exhausted"))
    return results
