"""Typed data models shared across the factory.

Everything the pipeline writes to disk is one of these models serialised as JSON,
so any stage can be re-run or inspected on its own.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- documents

class Document(BaseModel):
    doc_id: str  # file name relative to the corpus folder, used in citations
    kind: Literal["pdf", "md", "txt", "docx", "csv"]
    text: str
    pages: int = 1
    columns: list[str] = Field(default_factory=list)  # CSV only
    n_rows: int = 0  # CSV only
    warning: str | None = None  # e.g. "no extractable text"


class Chunk(BaseModel):
    chunk_id: str  # "<doc_id>#<n>"
    doc_id: str
    text: str
    page: int | None = None
    section: str | None = None


# --------------------------------------------------------------------------- intake

class ClarifyingQuestion(BaseModel):
    question: str
    reason: str  # which gap in the brief/documents this resolves
    answer: str | None = None
    assumption: str | None = None  # used when nobody answered (unattended mode)


class Requirements(BaseModel):
    brief: str
    objective: str
    scope: str
    audience: str
    tone: str
    must_answer: list[str]
    must_refuse: list[str]
    knowledge_sources: list[str]
    required_capabilities: list[str] = Field(default_factory=list)
    output_format: str = "Short answer with citations to source documents."
    unsupported_requirements: list[str] = Field(default_factory=list)
    questions: list[ClarifyingQuestion] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    approved_by_human: bool = False


# --------------------------------------------------------------------------- groundability

class Evidence(BaseModel):
    chunk_id: str
    doc_id: str
    quote: str
    verified: bool = False  # True only if the quote really occurs in the chunk


class TopicFinding(BaseModel):
    topic: str
    status: Literal["supported", "partial", "unsupported"]
    evidence: list[Evidence] = Field(default_factory=list)
    note: str = ""
    downgraded: bool = False  # model claimed support but its quotes failed verification
    tool: str | None = None  # topic is a capability served by this tool, not by the documents


class Contradiction(BaseModel):
    topic: str
    a: Evidence
    b: Evidence
    explanation: str


class GroundabilityReport(BaseModel):
    findings: list[TopicFinding]
    contradictions: list[Contradiction] = Field(default_factory=list)

    def by_status(self, status: str) -> list[TopicFinding]:
        return [f for f in self.findings if f.status == status]


# --------------------------------------------------------------------------- agent definition

class PromptSections(BaseModel):
    """System prompt kept in named sections so the optimizer can patch one at a time."""

    role: str
    scope: str
    grounding: str
    refusal: str
    citation: str
    format: str

    def render(self) -> str:
        parts = [
            ("Role", self.role),
            ("Scope", self.scope),
            ("Grounding rules", self.grounding),
            ("When to refuse", self.refusal),
            ("Citations", self.citation),
            ("Answer format", self.format),
        ]
        return "\n\n".join(f"## {title}\n{body.strip()}" for title, body in parts)


class CorpusRef(BaseModel):
    path: str
    fingerprint: str
    files: list[str]


class ChunkingConfig(BaseModel):
    size: int = Field(800, ge=200, le=4000)  # characters
    overlap: int = Field(120, ge=0, le=1000)


class RetrievalConfig(BaseModel):
    top_k: int = Field(5, ge=1, le=20)
    bm25_weight: float = Field(0.5, ge=0.0, le=1.0)  # 1.0 = keyword only, 0.0 = embeddings only
    min_score: float = Field(0.0, ge=0.0, le=1.0)
    use_embeddings: bool = True


class ToolSelection(BaseModel):
    name: str
    justification: str
    requirement: str  # the requirement text that needs this tool


class OutputContract(BaseModel):
    fields: dict[str, str] = Field(
        default_factory=lambda: {
            "answer": "string, the answer text (empty when refused)",
            "citations": "list of chunk ids like 'policy.pdf#3' that support the answer",
            "refused": "boolean, true when the question is out of scope or unsupported",
            "refusal_reason": "string, why the question was refused (empty otherwise)",
        }
    )
    citation_format: str = "<doc_id>#<chunk number>"
    max_words: int = 180


class Provenance(BaseModel):
    factory_version: str
    provider: str
    model: str
    version: int = 0
    parent_version: int | None = None
    created_at: str = Field(default_factory=utc_now)


class AgentDefinition(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    name: str
    description: str
    audience: str
    scope: str
    allowed_topics: list[str]
    disallowed_topics: list[str]
    prompt: PromptSections
    corpus: CorpusRef
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    tools: list[ToolSelection] = Field(default_factory=list)
    output_contract: OutputContract = Field(default_factory=OutputContract)
    refusal_message: str = "I can't answer that from the documents I have access to."
    known_conflicts: list[str] = Field(default_factory=list)
    target_score: float = 0.85
    provenance: Provenance


# --------------------------------------------------------------------------- running the agent

class ToolCallRecord(BaseModel):
    tool: str
    arguments: dict
    ok: bool
    output: str


class AgentAnswer(BaseModel):
    question: str
    answer: str = ""
    citations: list[str] = Field(default_factory=list)
    invalid_citations: list[str] = Field(default_factory=list)  # cited ids the agent was never shown
    refused: bool = False
    refusal_reason: str = ""
    retrieved: list[str] = Field(default_factory=list)  # chunk ids given to the model
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    contract_ok: bool = True
    error: str | None = None


# --------------------------------------------------------------------------- evaluation

CaseCategory = Literal["answerable", "multi_doc", "refusal", "ambiguous", "conflict", "missing_evidence"]
FailureCategory = Literal["retrieval_miss", "prompt_defect", "hallucination", "wrong_refusal"]


class EvalCase(BaseModel):
    case_id: str
    category: CaseCategory
    question: str
    expected_behavior: Literal["answer", "refuse"]
    expected_sources: list[str] = Field(default_factory=list)  # doc ids
    key_facts: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    refusal_reason: str = ""
    notes: str = ""


class EvalSet(BaseModel):
    cases: list[EvalCase]
    generator_prompts: dict[str, str]  # prompt name -> sha256 of the prompt file
    provider: str
    model: str
    created_at: str = Field(default_factory=utc_now)
    dropped: list[dict] = Field(default_factory=list)  # generated cases rejected by validation, with reasons


class FactCheck(BaseModel):
    fact: str
    found: bool
    method: Literal["exact", "numeric", "token_overlap", "llm_judge", "none"]
    answer_quote: str = ""


class CaseResult(BaseModel):
    case_id: str
    category: CaseCategory
    expected_behavior: str
    status: Literal["pass", "fail", "error", "not_run"]
    score: float = 0.0
    refusal_correct: bool = False
    fact_recall: float | None = None
    facts: list[FactCheck] = Field(default_factory=list)
    source_attribution: float | None = None
    citations_valid: bool = True
    retrieval_hit: bool | None = None
    unsupported_claims: list[str] = Field(default_factory=list)
    failure_category: FailureCategory | None = None
    diagnosis: str = ""
    answer: AgentAnswer | None = None


class Scorecard(BaseModel):
    agent_version: int
    n_cases: int
    n_executed: int
    n_passed: int
    pass_rate: float
    mean_score: float
    by_category: dict[str, dict[str, int | float]]
    by_metric: dict[str, float]
    failure_counts: dict[str, int] = Field(default_factory=dict)


# --------------------------------------------------------------------------- optimization

class Change(BaseModel):
    target: str  # e.g. "retrieval.top_k" or "prompt.grounding"
    before: str
    after: str
    reason: str
    addresses: list[str]  # case ids this change is meant to fix


class IterationRecord(BaseModel):
    iteration: int
    agent_version_before: int
    agent_version_after: int
    score_before: float
    failed_cases: list[str]
    failure_categories: dict[str, int]
    causes: list[str]
    changes: list[Change]
    score_after: float | None = None
    newly_fixed: list[str] = Field(default_factory=list)
    newly_broken: list[str] = Field(default_factory=list)
    remaining_failures: list[str] = Field(default_factory=list)
    regression: bool = False
    kept: bool = True
    note: str = ""
