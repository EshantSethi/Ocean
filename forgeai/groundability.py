"""Requirement 2: groundability guard.

For every must-answer topic: retrieve passages, ask the model whether they
really support the topic, and verify each quote it gives against the source
chunk. A "supported" verdict without a verifiable quote is downgraded to
"unsupported": the model is never taken at its word. Contradictions between
documents are found the same way (both quotes must verify, from different docs).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .corpus import Corpus
from .llm.base import LLMError
from .llm.client import LLM
from .models import Contradiction, Evidence, GroundabilityReport, Requirements, RetrievalConfig, TopicFinding
from .retrieval.index import Hit
from .tools.registry import tool_for_capability, tool_for_topic
from .textutil import overlap_ratio, quote_in_text

SEARCH = RetrievalConfig(top_k=6, bm25_weight=0.5)
EXCERPT_CHARS = 900


class _Quote(BaseModel):
    chunk_id: str
    quote: str


class _TopicVerdict(BaseModel):
    status: Literal["supported", "partial", "unsupported"]
    evidence: list[_Quote] = Field(default_factory=list)
    note: str = ""


class _Conflict(BaseModel):
    a_chunk_id: str
    a_quote: str
    b_chunk_id: str
    b_quote: str
    explanation: str = ""


class _Conflicts(BaseModel):
    conflicts: list[_Conflict] = Field(default_factory=list)


def excerpts(hits: list[Hit]) -> list[dict]:
    return [{"chunk_id": h.chunk.chunk_id, "text": h.chunk.text[:EXCERPT_CHARS]} for h in hits]


def verify_quote(chunk_id: str, quote: str, corpus: Corpus, allowed: set[str]) -> Evidence | None:
    """Return verified Evidence, or None if the chunk id is unknown/not shown or the quote is not in it."""
    chunk = corpus.chunk(chunk_id.strip())
    if chunk is None or chunk.chunk_id not in allowed:
        return None
    ok = quote_in_text(quote, chunk.text)
    return Evidence(chunk_id=chunk.chunk_id, doc_id=chunk.doc_id, quote=quote.strip(), verified=ok)


def check_topic(topic: str, corpus: Corpus, llm: LLM) -> tuple[TopicFinding, list[Hit]]:
    hits = corpus.search(topic, SEARCH)
    if not hits:
        return TopicFinding(topic=topic, status="unsupported",
                            note="No document passage matched this topic."), hits
    try:
        verdict = llm.json("groundability_topic", _TopicVerdict, topic=topic, excerpts=excerpts(hits),
                           max_tokens=700)
    except LLMError as exc:
        # Conservative: if we cannot check it, we do not promise it.
        return TopicFinding(topic=topic, status="unsupported",
                            note=f"Could not be checked ({exc}); treated as unsupported."), hits

    allowed = {h.chunk.chunk_id for h in hits}
    evidence = [e for q in verdict.evidence if (e := verify_quote(q.chunk_id, q.quote, corpus, allowed))]
    verified = list({(e.chunk_id, e.quote.lower()): e for e in evidence if e.verified}.values())
    finding = TopicFinding(topic=topic, status=verdict.status, evidence=verified, note=verdict.note.strip())
    if verdict.status != "unsupported" and not verified:
        finding.status = "unsupported"
        finding.downgraded = True
        finding.note = (f"Model said '{verdict.status}' but none of its quotes could be found in the cited "
                        f"documents. {finding.note}").strip()
    return finding, hits


def find_conflicts(topic: str, hits: list[Hit], corpus: Corpus, llm: LLM) -> list[Contradiction]:
    if len({h.chunk.doc_id for h in hits}) < 2:
        return []
    try:
        result = llm.json("groundability_conflict", _Conflicts, topic=topic, excerpts=excerpts(hits),
                          max_tokens=800)
    except LLMError:
        return []
    allowed = {h.chunk.chunk_id for h in hits}
    out = []
    for c in result.conflicts:
        a = verify_quote(c.a_chunk_id, c.a_quote, corpus, allowed)
        b = verify_quote(c.b_chunk_id, c.b_quote, corpus, allowed)
        if not (a and b and a.verified and b.verified):
            continue
        if a.doc_id == b.doc_id or a.quote.lower() == b.quote.lower():
            continue
        # The two statements must be about the same thing to be a contradiction.
        if overlap_ratio(a.quote, b.quote) < 0.25:
            continue
        out.append(Contradiction(topic=topic, a=a, b=b, explanation=c.explanation.strip()))
    return out


def check_groundability(req: Requirements, corpus: Corpus, llm: LLM, progress=None) -> GroundabilityReport:
    findings: list[TopicFinding] = []
    conflicts: list[Contradiction] = []
    seen_pairs: set[frozenset] = set()
    for i, topic in enumerate(req.must_answer):
        if progress:
            progress(f"groundability {i + 1}/{len(req.must_answer)}: {topic}")
        tool = tool_for_capability(topic, req.required_capabilities)
        if tool:
            findings.append(TopicFinding(topic=topic, status="supported", tool=tool,
                                         note=f"capability provided by the '{tool}' tool, not by the documents"))
            continue
        finding, hits = check_topic(topic, corpus, llm)
        if finding.status != "supported" and (tool := tool_for_topic(topic)):
            # Not in the documents, but the topic itself names something a tool does (e.g. "weather check at
            # the port"). Intake does not always list such capabilities; this keeps the feature instead of
            # building an agent that refuses it.
            finding = TopicFinding(topic=topic, status="supported", tool=tool, evidence=finding.evidence,
                                   note=f"not in the documents; capability provided by the '{tool}' tool")
        findings.append(finding)
        if finding.status == "unsupported" or finding.tool:
            continue
        for c in find_conflicts(topic, hits, corpus, llm):
            pair = frozenset((c.a.chunk_id, c.b.chunk_id))
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                conflicts.append(c)
    return GroundabilityReport(findings=findings, contradictions=conflicts)


def apply_findings(req: Requirements, report: GroundabilityReport) -> Requirements:
    """Flag unsupported topics in the requirements so the agent is built to refuse them."""
    updated = req.model_copy(deep=True)
    unsupported = [f.topic for f in report.by_status("unsupported")]
    updated.unsupported_requirements = unsupported
    for topic in unsupported:
        entry = f"{topic} (not covered by the provided documents)"
        if entry not in updated.must_refuse:
            updated.must_refuse.append(entry)
    return updated
