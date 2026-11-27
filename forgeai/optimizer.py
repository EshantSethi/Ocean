"""Requirement 6 (part 2): targeted fixes for diagnosed failures.

Each iteration addresses the (at most two) most frequent failure categories
with one change each, and every change records what it targets and why:

  retrieval_miss  -> a retrieval parameter (top_k, then keyword weight, then chunk size)
  hallucination   -> rewrite the "grounding" prompt section
  wrong_refusal   -> rewrite the "refusal" section (over- or under-refusing pattern)
  prompt_defect   -> rewrite the section the evidence points at (citation / format / grounding)

Prompt rewrites are checked before use: they must keep the factory's baseline
rule and must not smuggle in numbers or wording from the failing test cases,
which would overfit the eval set instead of fixing the agent.
The agent is never regenerated from scratch.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from pydantic import BaseModel

from .generator import BASELINE
from .llm.base import BudgetExceeded, LLMError
from .llm.client import LLM
from .models import AgentDefinition, CaseResult, Change, EvalSet
from .textutil import numbers, overlap_ratio

MAX_CHANGES_PER_ITERATION = 2
MAX_TOP_K = 10


class _SectionRewrite(BaseModel):
    revised_section: str
    rationale: str = ""


@dataclass
class OptimizeResult:
    definition: AgentDefinition
    changes: list[Change] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# If rewriting the first section does not fix a pattern, the next iteration escalates to the next one.
ESCALATION = {
    "hallucination": ["grounding", "format"],
    "over_refusal": ["refusal", "scope"],
    "under_refusal": ["refusal", "scope"],
    "contract": ["format"],
    "conflict": ["grounding", "format"],
    "citation": ["citation", "format"],
    "missing_facts": ["format", "grounding"],
}


@dataclass
class _Fix:
    category: str
    pattern_key: str
    section: str  # first section to try; see ESCALATION for the rest
    pattern: str
    cases: list[CaseResult]

    def attempts(self) -> list[tuple[str, str]]:
        """(tried-key, section) pairs in escalation order."""
        return [(f"{self.pattern_key}:{sec}", sec) for sec in ESCALATION.get(self.pattern_key, [self.section])]


def _prompt_fixes(category: str, failures: list[CaseResult]) -> list[_Fix]:
    """Candidate prompt fixes for a category, most relevant first (by number of cases they explain)."""
    if category == "hallucination":
        return [_Fix(category, "hallucination", "grounding",
                     "The assistant states facts or numbers that are not in the provided excerpts, or answers "
                     "questions the documents do not cover.", failures)]
    if category == "wrong_refusal":
        over = [f for f in failures if f.expected_behavior == "answer"]
        under = [f for f in failures if f.expected_behavior == "refuse"]
        fixes = [_Fix(category, "over_refusal", "refusal",
                      "The assistant refuses questions even though the provided excerpts contain the answer "
                      "(possibly phrased differently from the question).", over),
                 _Fix(category, "under_refusal", "refusal",
                      "The assistant answers questions that the documents do not cover or that are out of scope, "
                      "instead of refusing.", under)]
    else:  # prompt_defect: the section the evidence points at
        conflict = [f for f in failures if f.category == "conflict"]
        fixes = [
            _Fix(category, "contract", "format",
                 "The assistant's responses break the required JSON response format or are empty.",
                 [f for f in failures if f.status == "error"]),
            _Fix(category, "conflict", "grounding",
                 "When documents give different values for the same thing, the assistant reports only one of them "
                 "instead of stating both values with both sources.", conflict),
            _Fix(category, "citation", "citation",
                 "The assistant does not cite the chunk ids of the excerpts its answer is based on, or cites ids it "
                 "was not given.", [f for f in failures if not f.citations_valid or f.source_attribution == 0]),
            _Fix(category, "missing_facts", "format",
                 "Answers omit specific details (exact numbers, limits, conditions, names) that are present in the "
                 "retrieved excerpts.",
                 [f for f in failures if f.status != "error" and f.category != "conflict"
                  and any(not fc.found for fc in f.facts)]),
        ]
    return sorted((f for f in fixes if f.cases), key=lambda f: -len(f.cases))


def _example(r: CaseResult, case_by_id: dict) -> dict:
    case = case_by_id[r.case_id]
    out = {"question": case.question, "expected": case.expected_behavior,
           "agent_answer": (r.answer.answer if r.answer else "")[:400],
           "agent_refused": bool(r.answer and r.answer.refused), "diagnosis": r.diagnosis}
    if case.expected_behavior == "answer":
        out["expected_facts"] = case.key_facts
    else:
        out["why_refuse"] = case.refusal_reason
    return out


def _check_rewrite(revised: str, current: str, section: str, examples: list[dict]) -> str | None:
    """Return a rejection reason, or None if the rewrite is acceptable."""
    revised = revised.strip()
    if len(revised) < 40:
        return "rewrite is empty or too short"
    if len(revised) > 2500:
        return "rewrite is too long"
    new_numbers = numbers(revised) - numbers(current)
    if new_numbers:
        return f"rewrite introduces numbers {sorted(new_numbers)} (likely copied from test cases)"
    for ex in examples:
        if overlap_ratio(ex["question"], revised) >= 0.7:
            return "rewrite restates a test question (overfitting to the eval set)"
    return None


def _retrieval_fix(definition: AgentDefinition, tried: set[str]) -> tuple[str, str, str, str] | None:
    """Next untried retrieval change: (target, before, after, reason)."""
    r, c = definition.retrieval, definition.chunking
    options = []
    if r.top_k < MAX_TOP_K:
        new = min(MAX_TOP_K, r.top_k + 2)
        options.append(("retrieval.top_k", str(r.top_k), str(new),
                        "the evidence was not among the retrieved passages; retrieve more candidates"))
    if r.use_embeddings and r.bm25_weight < 0.7:
        options.append(("retrieval.bm25_weight", str(r.bm25_weight), "0.7",
                        "favour exact keyword matches (codes, names, numbers) over semantic similarity"))
    if r.use_embeddings and r.bm25_weight >= 0.7:
        options.append(("retrieval.bm25_weight", str(r.bm25_weight), "0.4",
                        "keyword matching misses paraphrased questions; favour semantic similarity"))
    if c.size > 500:
        options.append(("chunking.size", str(c.size), str(max(400, c.size - 250)),
                        "smaller chunks make specific passages rank higher instead of being diluted"))
    for opt in options:
        if f"{opt[0]}={opt[2]}" not in tried:
            return opt
    return None


def _apply_param(definition: AgentDefinition, target: str, value: str) -> None:
    group, name = target.split(".")
    obj = definition.retrieval if group == "retrieval" else definition.chunking
    current = getattr(obj, name)
    setattr(obj, name, type(current)(float(value)) if isinstance(current, (int, float)) else value)
    if group == "chunking" and name == "size":
        definition.chunking.overlap = min(definition.chunking.overlap, definition.chunking.size // 4)


def optimize(definition: AgentDefinition, results: list[CaseResult], evalset: EvalSet, llm: LLM,
             tried: set[str]) -> OptimizeResult:
    """Return a new definition version with targeted changes. `tried` is updated in place."""
    failures = [r for r in results if r.failure_category]
    new = definition.model_copy(deep=True)
    new.provenance.parent_version = definition.provenance.version
    new.provenance.version = definition.provenance.version + 1
    out = OptimizeResult(new)
    if not failures:
        return out

    case_by_id = {c.case_id: c for c in evalset.cases}
    by_category: dict[str, list[CaseResult]] = {}
    for r in failures:
        by_category.setdefault(r.failure_category, []).append(r)
    ranked = [cat for cat, _ in Counter({k: len(v) for k, v in by_category.items()}).most_common()]

    for category in ranked:
        if len(out.changes) >= MAX_CHANGES_PER_ITERATION:
            break
        cases = by_category[category]
        ids = [r.case_id for r in cases]

        if category == "retrieval_miss":
            fix = _retrieval_fix(new, tried)
            if fix is None:
                out.notes.append("retrieval_miss: every retrieval adjustment has already been tried")
                continue
            target, before, after, reason = fix
            _apply_param(new, target, after)
            tried.add(f"{target}={after}")
            out.changes.append(Change(target=target, before=before, after=after, reason=reason, addresses=ids))
            continue

        candidates = _prompt_fixes(category, cases)
        choice = next(((f, key, sec) for f in candidates for key, sec in f.attempts() if key not in tried), None)
        if choice is None:
            done = ", ".join(key for f in candidates for key, _ in f.attempts()) or "none"
            out.notes.append(f"{category}: every applicable prompt fix ({done}) was already tried")
            continue
        fix, key, section = choice
        fix.section = section
        tried.add(key)
        current = getattr(new.prompt, fix.section)
        examples = [_example(r, case_by_id) for r in fix.cases[:5]]
        try:
            rewrite = llm.json("optimizer_section", _SectionRewrite, section=fix.section, current=current,
                               pattern=fix.pattern, examples=examples, max_tokens=900)
        except BudgetExceeded:
            raise
        except LLMError as exc:
            out.notes.append(f"{category}: rewrite of '{fix.section}' failed ({exc})")
            continue
        problem = _check_rewrite(rewrite.revised_section, current, fix.section, examples)
        if problem:
            out.notes.append(f"{category}: rejected rewrite of '{fix.section}': {problem}")
            continue
        revised = rewrite.revised_section.strip()
        base = BASELINE.get(fix.section)
        if base:
            # Keep exactly one copy of the factory rule at the start, however the model echoed it.
            revised = f"{base} {revised.replace(base, ' ').strip()}"
            revised = " ".join(revised.split())
        setattr(new.prompt, fix.section, revised)
        out.changes.append(Change(target=f"prompt.{fix.section}", before=current, after=revised,
                                  reason=f"{fix.pattern} {rewrite.rationale}".strip(),
                                  addresses=[r.case_id for r in fix.cases]))
    return out
