"""Requirement 1: intake interviewer.

Brief + document inventory -> draft requirements and at most five clarifying
questions -> answers (interactive, requester notes, or recorded assumptions)
-> structured Requirements.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from .corpus import Corpus
from .llm.client import LLM
from .models import ClarifyingQuestion, Requirements
from .textutil import content_words, numbers, overlap_ratio

MAX_QUESTIONS = 5

Answerer = Callable[[ClarifyingQuestion], str | None]


class DraftQuestion(BaseModel):
    question: str
    reason: str = ""
    default_assumption: str = ""


class RequirementFields(BaseModel):
    objective: str
    scope: str
    audience: str
    tone: str
    must_answer: list[str]
    must_refuse: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    output_format: str = "Short answer with citations to source documents."


class IntakeDraft(RequirementFields):
    questions: list[DraftQuestion] = Field(default_factory=list)


def _clean_list(items: list[str], limit: int = 15) -> list[str]:
    """Trim, drop empties and near-duplicates (same content words), keep order."""
    out: list[str] = []
    seen: list[set[str]] = []
    for item in items:
        item = " ".join(str(item).split()).strip(" .;-")
        words = content_words(item)
        if not item or not words:
            continue
        if any(len(words & s) / len(words | s) >= 0.8 for s in seen):
            continue
        out.append(item)
        seen.append(words)
    return out[:limit]


def _select_questions(questions: list[DraftQuestion]) -> list[DraftQuestion]:
    unique: list[DraftQuestion] = []
    for q in questions:
        if not q.question.strip():
            continue
        # A default assumption that states a number is an invented fact ("apply 14 days in advance"),
        # not a preference. Such questions ask about document content, which the requester doesn't own.
        if numbers(q.default_assumption):
            continue
        if all(overlap_ratio(q.question, u.question) < 0.7 for u in unique):
            unique.append(q)
    # The cap is enforced here, not trusted to the prompt.
    return unique[:MAX_QUESTIONS]


def analyze(brief: str, corpus: Corpus, llm: LLM) -> IntakeDraft:
    draft = llm.json("intake_analyze", IntakeDraft, brief=brief, inventory=corpus.inventory(), max_tokens=2000)
    draft.must_answer = _clean_list(draft.must_answer)
    draft.must_refuse = _clean_list(draft.must_refuse)
    draft.required_capabilities = _clean_list(draft.required_capabilities, limit=8)
    draft.questions = _select_questions(draft.questions)
    if not draft.must_answer:
        raise ValueError("intake produced no must-answer topics; the brief may be empty or unreadable")
    return draft


def interview(draft: IntakeDraft, answer: Answerer) -> list[ClarifyingQuestion]:
    asked = []
    for q in draft.questions:
        cq = ClarifyingQuestion(question=q.question, reason=q.reason)
        reply = answer(cq)
        if reply and reply.strip():
            cq.answer = reply.strip()
        else:
            cq.assumption = q.default_assumption or "No answer given; the interviewer's draft is kept."
        asked.append(cq)
    return asked


def finalize(brief: str, draft: IntakeDraft, questions: list[ClarifyingQuestion], corpus: Corpus,
             llm: LLM) -> Requirements:
    fields = RequirementFields(**draft.model_dump(exclude={"questions"}))
    if any(q.answer for q in questions):
        qa = [{"question": q.question, "answer": q.answer, "assumption": q.assumption} for q in questions]
        updated = llm.json("intake_finalize", RequirementFields, brief=brief,
                           draft=fields.model_dump(), qa=qa, max_tokens=2000)
        # Guard: the finalize step may only add topics, never silently drop what the brief asked for.
        dropped = [t for t in fields.must_answer
                   if all(overlap_ratio(t, u) < 0.6 for u in updated.must_answer)]
        updated.must_answer = _clean_list(updated.must_answer + dropped)
        updated.must_refuse = _clean_list(updated.must_refuse)
        fields = updated
    return Requirements(
        brief=brief,
        knowledge_sources=corpus.doc_ids,
        questions=questions,
        assumptions=[q.assumption for q in questions if q.assumption],
        **fields.model_dump(),
    )


def run_intake(brief: str, corpus: Corpus, llm: LLM, answer: Answerer) -> Requirements:
    if not brief.strip():
        raise ValueError("the brief is empty")
    draft = analyze(brief, corpus, llm)
    questions = interview(draft, answer)
    return finalize(brief, draft, questions, corpus, llm)


# ---------------------------------------------------------------------------- answerers

def no_answers(_: ClarifyingQuestion) -> None:
    """Unattended mode: every question falls back to its recorded assumption."""
    return None


def cli_answerer(q: ClarifyingQuestion) -> str | None:
    print(f"\n? {q.question}\n  (why: {q.reason})")
    return input("  answer (enter to skip): ").strip() or None


def notes_answerer(notes: list[str], min_overlap: float = 0.2) -> Answerer:
    """Answer each question with the best-matching requester note; each note is used once."""
    remaining = list(notes)

    def answer(q: ClarifyingQuestion) -> str | None:
        if not remaining:
            return None
        scored = [(overlap_ratio(q.question, note), note) for note in remaining]
        score, best = max(scored, key=lambda s: s[0])
        if score < min_overlap:
            return None
        remaining.remove(best)
        return best

    return answer


def load_notes(path: str | Path) -> list[str]:
    data = json.loads(Path(path).read_text())
    if isinstance(data, list):
        return [str(x) for x in data]
    return [str(x) for x in data.get("requester_notes", [])]
