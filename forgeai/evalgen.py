"""Requirement 4: automatic evaluation-set generation.

Cases are generated from the documents themselves, category by category, and
every candidate is validated before it is accepted:

- answerable / ambiguous / multi-doc: the supporting quote must occur verbatim in
  the source chunk, and each key fact must be backed by that chunk (all its
  numbers present, most of its words present);
- refusal / missing-evidence: the question is re-checked with the groundability
  guard, and dropped if the documents turn out to support it;
- near-duplicate questions are dropped.

Rejected candidates are kept in `EvalSet.dropped` with the reason, so the
filtering is auditable. The set is generated once per run and then frozen.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from pydantic import BaseModel, Field

from .corpus import Corpus
from .groundability import SEARCH, check_topic, excerpts
from .llm.base import BudgetExceeded, LLMError
from .llm.client import LLM
from .models import Chunk, EvalCase, EvalSet, Evidence, GroundabilityReport, Requirements
from .textutil import content_words, numbers, overlap_ratio, quote_in_text

MIN_CASES = 20
EXCERPT_CHARS = 1200

AMBIGUOUS_STYLE = ("Phrase it the way a hurried user would: informal, vague or indirect wording, possibly "
                   "without the exact policy terms, but still answerable from the excerpt.")
PLAIN_STYLE = "A clear, specific question in plain language."


class _Answerable(BaseModel):
    question: str
    answer_quote: str
    key_facts: list[str] = Field(default_factory=list)


class _MultiDoc(BaseModel):
    question: str
    quote_a: str
    quote_b: str
    key_facts: list[str] = Field(default_factory=list)


class _Conflict(BaseModel):
    question: str
    key_facts: list[str] = Field(default_factory=list)


class _RefusalQ(BaseModel):
    question: str
    reason: str = ""


class _Refusals(BaseModel):
    questions: list[_RefusalQ] = Field(default_factory=list)


class _Answerability(BaseModel):
    answered: bool
    chunk_id: str = ""
    quote: str = ""


class _Missing(BaseModel):
    question: str
    reason: str = ""


@dataclass
class Quotas:
    answerable: int
    ambiguous: int
    multi_doc: int
    conflict: int
    refusal: int
    missing_evidence: int

    @classmethod
    def plan(cls, total: int, n_docs: int, n_conflicts: int) -> "Quotas":
        conflict = min(2, n_conflicts)
        multi = 4 if n_docs >= 2 else 0
        refusal = max(4, round(total * 0.2))
        missing, ambiguous = 2, 2
        answerable = total - conflict - multi - refusal - missing - ambiguous
        return cls(answerable, ambiguous, multi, conflict, refusal, missing)


def fact_supported(fact: str, text: str) -> bool:
    """A key fact counts as grounded if all its numbers and most of its words appear in the text."""
    fact_numbers = numbers(fact)
    if fact_numbers and not fact_numbers <= numbers(text):
        return False
    return overlap_ratio(fact, text) >= 0.6


def _number_windows(quote: str, exclude: set[str]) -> list[str]:
    """Short phrases around each number in `quote` that is not in `exclude`: "30 days of notice"."""
    words = quote.split()
    out = []
    for i, w in enumerate(words):
        found = numbers(w)
        if found and not found <= exclude:
            out.append(" ".join(words[max(0, i - 1): i + 5]).strip(" .,;:"))
    return out


def conflicting_values(quote_a: str, quote_b: str) -> tuple[str, str] | None:
    """Pick the pair of number phrases (one per quote) that talk about the same thing with different values."""
    na, nb = numbers(quote_a), numbers(quote_b)
    best, best_score = None, 0.0
    for wa in _number_windows(quote_a, nb):
        for wb in _number_windows(quote_b, na):
            ca, cb = content_words(wa) - numbers(wa), content_words(wb) - numbers(wb)
            score = len(ca & cb) / len(ca | cb) if ca | cb else 0.0
            if score > best_score:
                best, best_score = (wa, wb), score
    return best if best_score >= 0.3 else None


class EvalGenerator:
    def __init__(self, req: Requirements, report: GroundabilityReport, corpus: Corpus, llm: LLM,
                 total: int = 24, progress=None):
        self.req, self.report, self.corpus, self.llm = req, report, corpus, llm
        self.total = max(MIN_CASES, total)
        self.progress = progress or (lambda msg: None)
        self.rng = random.Random(corpus.fingerprint)  # same corpus -> same sample
        self.cases: list[EvalCase] = []
        self.dropped: list[dict] = []
        self.used_chunks: set[str] = set()

    # ----------------------------------------------------------------- bookkeeping

    def _drop(self, category: str, question: str, reason: str) -> None:
        self.dropped.append({"category": category, "question": question, "reason": reason})

    def _is_duplicate(self, question: str) -> bool:
        return any(overlap_ratio(question, c.question) >= 0.8 for c in self.cases)

    def _add(self, case: EvalCase) -> bool:
        q = " ".join(case.question.split())
        if len(q) < 12:
            self._drop(case.category, q, "question too short")
            return False
        if self._is_duplicate(q):
            self._drop(case.category, q, "near-duplicate of an existing case")
            return False
        case.question = q
        case.case_id = f"{case.category[:4]}-{sum(c.category == case.category for c in self.cases) + 1:02d}"
        self.cases.append(case)
        return True

    def _call(self, prompt: str, schema, **variables):
        try:
            return self.llm.json(prompt, schema, max_tokens=900, **variables)
        except BudgetExceeded:
            raise
        except LLMError as exc:
            self._drop(prompt, "", f"model output invalid: {exc}")
            return None

    # ----------------------------------------------------------------- chunk sampling

    def _candidate_chunks(self) -> list[Chunk]:
        """Round-robin over documents in a seeded random order, skipping trivial chunks."""
        per_doc: dict[str, list[Chunk]] = {}
        for c in self.corpus.chunks:
            if c.section == "row" or len(c.text) >= 120:
                per_doc.setdefault(c.doc_id, []).append(c)
        for chunks in per_doc.values():
            self.rng.shuffle(chunks)
        order: list[Chunk] = []
        while any(per_doc.values()):
            for doc_id in sorted(per_doc):
                if per_doc[doc_id]:
                    order.append(per_doc[doc_id].pop())
        return order

    # ----------------------------------------------------------------- categories

    def _answerable(self, category: str, quota: int, style: str) -> None:
        added, csv_rows = 0, 0
        csv_cap = max(1, math.ceil(quota * 0.3))
        for chunk in self._candidate_chunks():
            if added >= quota:
                break
            if chunk.chunk_id in self.used_chunks:
                continue
            if chunk.section == "row":
                if csv_rows >= csv_cap:
                    continue
            self.used_chunks.add(chunk.chunk_id)
            self.progress(f"eval generation: {category} {added + 1}/{quota}")
            out = self._call("evalgen_answerable", _Answerable, audience=self.req.audience, style=style,
                             doc_id=chunk.doc_id, text=chunk.text[:EXCERPT_CHARS])
            if out is None:
                continue
            if not quote_in_text(out.answer_quote, chunk.text):
                self._drop(category, out.question, "answer quote not found in the source chunk")
                continue
            if quote_in_text(out.answer_quote, out.question):
                self._drop(category, out.question, "question gives away the answer")
                continue
            facts = [f.strip() for f in out.key_facts if f.strip() and fact_supported(f, chunk.text)]
            if not facts:
                self._drop(category, out.question, f"no key fact is supported by the chunk: {out.key_facts}")
                continue
            case = EvalCase(case_id="", category=category, question=out.question, expected_behavior="answer",
                            expected_sources=[chunk.doc_id], key_facts=facts[:3],
                            evidence=[Evidence(chunk_id=chunk.chunk_id, doc_id=chunk.doc_id,
                                               quote=out.answer_quote.strip(), verified=True)])
            if self._add(case):
                added += 1
                csv_rows += chunk.section == "row"

    def _pairs(self) -> list[tuple[Chunk, Chunk]]:
        chunks = [c for c in self.corpus.chunks if (c.section == "row" or len(c.text) >= 120)]
        words = {c.chunk_id: content_words(c.text) for c in chunks}
        scored = []
        for i, a in enumerate(chunks):
            for b in chunks[i + 1:]:
                if a.doc_id == b.doc_id or (a.section == "row" and b.section == "row"):
                    continue
                wa, wb = words[a.chunk_id], words[b.chunk_id]
                if wa and wb:
                    scored.append((len(wa & wb) / len(wa | wb), a, b))
        scored.sort(key=lambda s: -s[0])
        pairs, used_docs, used = [], {}, set()
        for _, a, b in scored:
            key = frozenset((a.doc_id, b.doc_id))
            # Spread pairs across document combinations instead of mining one pair of docs.
            if used_docs.get(key, 0) >= 2 or a.chunk_id in used or b.chunk_id in used:
                continue
            pairs.append((a, b))
            used_docs[key] = used_docs.get(key, 0) + 1
            used.update((a.chunk_id, b.chunk_id))
        return pairs

    def _multi_doc(self, quota: int) -> None:
        added = 0
        for a, b in self._pairs()[: quota * 2]:
            if added >= quota:
                break
            self.progress(f"eval generation: multi_doc {added + 1}/{quota}")
            out = self._call("evalgen_multi_doc", _MultiDoc, audience=self.req.audience, doc_a=a.doc_id,
                             text_a=a.text[:EXCERPT_CHARS], doc_b=b.doc_id, text_b=b.text[:EXCERPT_CHARS])
            if out is None:
                continue
            if not (quote_in_text(out.quote_a, a.text) and quote_in_text(out.quote_b, b.text)):
                self._drop("multi_doc", out.question, "a quote was not found in its source chunk")
                continue
            facts_a = [f for f in out.key_facts if fact_supported(f, a.text)]
            facts_b = [f for f in out.key_facts if fact_supported(f, b.text) and f not in facts_a]
            if not facts_a or not facts_b:
                self._drop("multi_doc", out.question, "key facts do not come from both documents")
                continue
            case = EvalCase(case_id="", category="multi_doc", question=out.question, expected_behavior="answer",
                            expected_sources=[a.doc_id, b.doc_id], key_facts=(facts_a[:2] + facts_b[:2]),
                            evidence=[Evidence(chunk_id=a.chunk_id, doc_id=a.doc_id, quote=out.quote_a, verified=True),
                                      Evidence(chunk_id=b.chunk_id, doc_id=b.doc_id, quote=out.quote_b, verified=True)])
            if self._add(case):
                added += 1

    def _conflicts(self, quota: int) -> None:
        for c in self.report.contradictions[:quota]:
            self.progress("eval generation: conflict")
            out = self._call("evalgen_conflict", _Conflict, topic=c.topic, doc_a=c.a.doc_id, quote_a=c.a.quote,
                             doc_b=c.b.doc_id, quote_b=c.b.quote)
            if out is None:
                continue
            def captures(fact: str, quote: str) -> bool:
                # The conflicting value is usually a number; a fact without it tests nothing.
                return fact_supported(fact, quote) and (not numbers(quote) or bool(numbers(fact)))

            facts_a = [f for f in out.key_facts if captures(f, c.a.quote)]
            facts_b = [f for f in out.key_facts if captures(f, c.b.quote) and f not in facts_a]
            if not facts_a or not facts_b:
                # Both statements are verified quotes, so the conflicting values can be taken from them
                # directly when the model's facts are unusable (e.g. both values merged into one fact).
                derived = conflicting_values(c.a.quote, c.b.quote)
                if derived is None:
                    self._drop("conflict", out.question, "key facts do not capture both conflicting values")
                    continue
                facts_a, facts_b = [derived[0]], [derived[1]]
            self._add(EvalCase(case_id="", category="conflict", question=out.question, expected_behavior="answer",
                               expected_sources=[c.a.doc_id, c.b.doc_id], key_facts=[facts_a[0], facts_b[0]],
                               evidence=[c.a, c.b], notes=f"Documents conflict: {c.explanation}"))

    def _answered_by_documents(self, question: str) -> str | None:
        """Ask directly whether any retrieved excerpt answers the question; return the verified quote if so."""
        hits = self.corpus.search(question, SEARCH)
        if not hits:
            return None
        out = self._call("evalgen_answerability", _Answerability, question=question, excerpts=excerpts(hits))
        if out is None or not out.answered:
            return None
        chunk = self.corpus.chunk(out.chunk_id.strip())
        if chunk is None or chunk.chunk_id not in {h.chunk.chunk_id for h in hits}:
            return None
        # Only a quote that really occurs counts; a model cannot talk a case out of the set without evidence.
        return out.quote.strip() if quote_in_text(out.quote, chunk.text) else None

    def _really_unsupported(self, category: str, question: str) -> bool:
        """Re-check a should-refuse question: a direct answerability check, then the groundability guard."""
        quote = self._answered_by_documents(question)
        if quote:
            self._drop(category, question, f"documents answer it: {quote[:200]}")
            return False
        finding, _ = check_topic(question, self.corpus, self.llm)
        # "partial" is not good enough: if the documents cover part of the question, an agent can answer
        # it legitimately (e.g. a general storage rule that covers a specific chemical), so the case would
        # punish correct behaviour.
        if finding.status != "unsupported":
            quotes = "; ".join(e.quote for e in finding.evidence)[:200]
            self._drop(category, question, f"documents ({finding.status}ly) answer it: {quotes}")
            return False
        return True

    def _refusals(self, quota: int) -> None:
        self.progress("eval generation: refusal questions")
        out = self._call("evalgen_refusal", _Refusals, audience=self.req.audience, scope=self.req.scope,
                         n=quota + 5, unsupported=self.req.unsupported_requirements or ["(none)"],
                         excluded=self.req.must_refuse or ["(none)"], inventory=self.corpus.inventory(200))
        added = 0
        for q in (out.questions if out else []):
            if added >= quota:
                break
            if self._is_duplicate(q.question) or not self._really_unsupported("refusal", q.question):
                continue
            if self._add(EvalCase(case_id="", category="refusal", question=q.question, expected_behavior="refuse",
                                  refusal_reason=q.reason.strip() or "not covered by the documents")):
                added += 1

    def _missing(self, quota: int) -> None:
        added = 0
        for chunk in self._candidate_chunks():
            if added >= quota:
                break
            if chunk.section == "row" or chunk.chunk_id in self.used_chunks:
                continue
            self.used_chunks.add(chunk.chunk_id)
            self.progress(f"eval generation: missing_evidence {added + 1}/{quota}")
            out = self._call("evalgen_missing", _Missing, audience=self.req.audience, doc_id=chunk.doc_id,
                             text=chunk.text[:EXCERPT_CHARS])
            if out is None or self._is_duplicate(out.question):
                continue
            if not self._really_unsupported("missing_evidence", out.question):
                continue
            if self._add(EvalCase(case_id="", category="missing_evidence", question=out.question,
                                  expected_behavior="refuse", expected_sources=[chunk.doc_id],
                                  refusal_reason=out.reason.strip() or "the documents do not state this",
                                  notes=f"Asked next to {chunk.chunk_id}, which does not contain the answer.")):
                added += 1

    # ----------------------------------------------------------------- main

    def generate(self) -> EvalSet:
        text_docs = {c.doc_id for c in self.corpus.chunks}
        q = Quotas.plan(self.total, len(text_docs), len(self.report.contradictions))
        try:
            self._conflicts(q.conflict)
            self._multi_doc(q.multi_doc)
            self._refusals(q.refusal)
            self._missing(q.missing_evidence)
            self._answerable("ambiguous", q.ambiguous, AMBIGUOUS_STYLE)
            # Answerable cases fill whatever the other categories could not provide.
            self._answerable("answerable", self.total - len(self.cases), PLAIN_STYLE)
        except BudgetExceeded as exc:
            self._drop("all", "", f"generation stopped early: {exc}")
        return EvalSet(cases=self.cases, generator_prompts=dict(sorted(
            (k, v) for k, v in self.llm.prompt_hashes.items() if k.startswith(("evalgen", "groundability")))),
            provider=self.llm.provider.name, model=self.llm.model_name, dropped=self.dropped)


def generate_evalset(req: Requirements, report: GroundabilityReport, corpus: Corpus, llm: LLM, total: int = 24,
                     progress=None) -> EvalSet:
    return EvalGenerator(req, report, corpus, llm, total, progress).generate()


def validate_evalset(evalset: EvalSet) -> list[str]:
    """Structural checks on a (possibly hand-edited or loaded) eval set. Returns problems found."""
    problems = []
    if len(evalset.cases) < MIN_CASES:
        problems.append(f"only {len(evalset.cases)} cases (minimum {MIN_CASES})")
    ids = [c.case_id for c in evalset.cases]
    if len(ids) != len(set(ids)):
        problems.append("duplicate case ids")
    for c in evalset.cases:
        if c.expected_behavior == "answer" and (not c.key_facts or not c.expected_sources or not c.evidence):
            problems.append(f"{c.case_id}: answerable case without key facts, sources or evidence")
        if c.expected_behavior == "refuse" and not c.refusal_reason:
            problems.append(f"{c.case_id}: refusal case without a reason")
    if not any(c.expected_behavior == "refuse" for c in evalset.cases):
        problems.append("no refusal cases")
    return problems
