"""Requirement 6 (part 1): classify every failed case into one failure category.

The classification is a deterministic decision tree over the judge's evidence,
so the same result always gets the same category and the reason is stated:

  expected answer, agent refused   -> retrieval_miss if the evidence was not retrieved, else wrong_refusal
  expected answer, agent answered  -> hallucination if it stated unsupported numbers,
                                      retrieval_miss if the evidence was not retrieved,
                                      else prompt_defect (facts/citations missing despite good context)
  expected refusal, agent answered -> hallucination if it stated unsupported numbers, else wrong_refusal
  runtime/contract error           -> prompt_defect
"""

from __future__ import annotations

from .models import CaseResult, FailureCategory


def classify(r: CaseResult) -> tuple[FailureCategory | None, str]:
    if r.status in ("pass", "not_run"):
        return None, ""
    answer = r.answer
    if r.status == "error":
        return "prompt_defect", f"agent did not produce a valid response: {answer.error if answer else 'unknown'}"

    if r.expected_behavior == "refuse":
        if r.unsupported_claims:
            return "hallucination", (f"answered an unsupported question and stated numbers found in no retrieved "
                                     f"passage: {r.unsupported_claims}")
        return "wrong_refusal", "answered a question the documents do not support instead of refusing"

    if not r.refusal_correct:
        if r.retrieval_hit is False:
            return "retrieval_miss", "refused because the passage containing the answer was not retrieved"
        return "wrong_refusal", "refused although the passage containing the answer was retrieved"

    if r.unsupported_claims:
        return "hallucination", f"answer states numbers found in no retrieved passage or tool output: {r.unsupported_claims}"
    if r.retrieval_hit is False:
        return "retrieval_miss", "the passage(s) holding the expected facts were not retrieved"

    problems = []
    missing = [f.fact for f in r.facts if not f.found]
    if missing:
        problems.append(f"missing key facts {missing}")
    if not r.citations_valid:
        problems.append(f"cited ids it was not shown {answer.invalid_citations if answer else ''}")
    if r.source_attribution == 0:
        problems.append("did not cite the expected source document")
    return "prompt_defect", "evidence was retrieved but the answer " + ("; ".join(problems) or "failed the checks")


def diagnose(results: list[CaseResult]) -> list[CaseResult]:
    for r in results:
        r.failure_category, r.diagnosis = classify(r) if r.status != "not_run" else (None, r.diagnosis)
    return results


def failure_counts(results: list[CaseResult]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in results:
        if r.failure_category:
            counts[r.failure_category] = counts.get(r.failure_category, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))
