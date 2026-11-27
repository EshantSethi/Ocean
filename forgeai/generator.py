"""Requirement 3: agent generator.

The model writes the parts that need language (prompt sections, topic lists,
tool proposals). Everything checkable is decided or verified in code:
retrieval/chunking parameters come from corpus statistics, factory baseline
rules are always present in the prompt, and tools are gated so an agent only
gets a tool that a requirement actually needs.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

from . import __version__
from .config import PROJECT_ROOT
from .corpus import Corpus
from .docs.chunking import paragraphs
from .llm.client import LLM
from .models import (AgentDefinition, ChunkingConfig, CorpusRef, GroundabilityReport, PromptSections, Provenance,
                     Requirements, RetrievalConfig, ToolSelection)
from .tools.registry import load_builtin_tools

# Non-negotiable rules the factory puts at the start of each section. The model's text follows them.
BASELINE = {
    "grounding": ("Use only the document excerpts and tool results provided with the question. Do not add facts, "
                  "numbers or rules from general knowledge. If documents give different values for the same "
                  "thing, state both values and cite both sources instead of choosing one."),
    "refusal": ("If the excerpts and tool results do not contain the answer, or the question is outside your "
                "scope, set refused to true and explain briefly instead of guessing."),
    "citation": ("Cite the chunk id of every excerpt or table row you used. Never cite an id that was not "
                 "provided to you."),
}


class _GeneratedTool(BaseModel):
    name: str
    justification: str = ""
    requirement: str = ""


class _GeneratedAgent(BaseModel):
    name: str
    description: str
    prompt: PromptSections
    allowed_topics: list[str] = Field(default_factory=list)
    disallowed_topics: list[str] = Field(default_factory=list)
    tools: list[_GeneratedTool] = Field(default_factory=list)
    refusal_message: str = "I can't answer that from the documents I have access to."


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "generated-agent"


def corpus_path_for_definition(folder: Path) -> str:
    """Store paths relative to the project when possible so definitions are portable in the repo."""
    try:
        return folder.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(folder.resolve())


def choose_retrieval(corpus: Corpus, embeddings_available: bool) -> tuple[ChunkingConfig, RetrievalConfig, list[str]]:
    """Heuristic starting parameters from corpus statistics; the optimizer may adjust them later."""
    notes = []
    text_docs = [d for d in corpus.docs if d.kind != "csv"]
    # Heading-aware paragraphs, as the chunker sees them (PDF text often has no blank lines).
    paras = [p for d in text_docs for _, _, p in paragraphs(d)]
    avg_para = sum(len(p) for p in paras) / len(paras) if paras else 400
    # Keep a typical paragraph plus some context in one chunk, within sensible bounds.
    size = int(min(1200, max(500, avg_para * 2.5)) // 50 * 50)
    chunking = ChunkingConfig(size=size, overlap=min(150, size // 6))
    notes.append(f"chunk size {size} chars (average paragraph {avg_para:.0f} chars)")

    top_k = 5 + (1 if len(corpus.docs) > 3 else 0) + (1 if corpus.csv_docs else 0)
    retrieval = RetrievalConfig(top_k=min(top_k, 8), bm25_weight=0.5 if embeddings_available else 1.0,
                                use_embeddings=embeddings_available)
    notes.append(f"top_k {retrieval.top_k} ({len(corpus.docs)} documents, "
                 f"{'with' if corpus.csv_docs else 'no'} CSV); "
                 f"{'hybrid BM25+embeddings' if embeddings_available else 'BM25 only (no embedding model)'}")
    return chunking, retrieval, notes


def _requirement_text(req: Requirements) -> str:
    # The brief itself is excluded on purpose: a brief saying "never discuss the weather" must not
    # earn a weather tool. Capabilities and must-answer topics are what the agent must actually do.
    supported = [t for t in req.must_answer if t not in req.unsupported_requirements]
    return " ".join(req.required_capabilities + supported + [req.output_format]).lower()


def gate_tools(proposed: list[_GeneratedTool], req: Requirements, corpus: Corpus,
               report: GroundabilityReport | None = None) -> tuple[list[ToolSelection], list[str]]:
    registry = load_builtin_tools()
    text = _requirement_text(req)
    csv_ids = {d.doc_id for d in corpus.csv_docs}
    # Evidence beats keywords: a required topic verified against CSV rows needs exact table lookups.
    csv_topics = [f.topic for f in (report.findings if report else [])
                  if f.status != "unsupported" and any(e.doc_id in csv_ids for e in f.evidence)]
    selected: dict[str, ToolSelection] = {}
    notes: list[str] = []

    def triggers(tool) -> list[str]:
        found = [t for t in tool.trigger_terms if t in text]
        if tool.requires_csv and csv_topics:
            found.append(f"topics answered from CSV rows: {csv_topics[:3]}")
        return found

    for p in proposed:
        tool = registry.get(p.name.strip())
        if tool is None:
            notes.append(f"rejected '{p.name}': not in the tool registry")
            continue
        if tool.requires_csv and not corpus.csv_docs:
            notes.append(f"rejected '{tool.name}': the documents contain no CSV file")
            continue
        hits = triggers(tool)
        if not hits:
            notes.append(f"rejected '{tool.name}': no requirement mentions a need for it (proposed reason: "
                         f"{p.justification[:120]!r})")
            continue
        selected[tool.name] = ToolSelection(name=tool.name, justification=p.justification or tool.use_when,
                                            requirement=p.requirement or f"requirements mention: {', '.join(hits)}")
        notes.append(f"attached '{tool.name}': requirement terms {hits}")

    # Topics that groundability found are served by a tool need that tool, whatever the model proposed.
    for f in (report.findings if report else []):
        if f.tool and f.tool not in selected and f.tool in registry:
            if registry[f.tool].requires_csv and not corpus.csv_docs:
                continue
            selected[f.tool] = ToolSelection(name=f.tool, justification=registry[f.tool].use_when,
                                             requirement=f.topic)
            notes.append(f"attached '{f.tool}' by rule: required topic '{f.topic}' is a capability of this tool")

    # A CSV in the corpus that the requirements ask about gets exact lookups even if the model forgot.
    csv_tool = registry["csv_lookup"]
    if corpus.csv_docs and "csv_lookup" not in selected and triggers(csv_tool):
        selected["csv_lookup"] = ToolSelection(
            name="csv_lookup", justification="The documents include a table that the requirements ask about.",
            requirement=f"requirements mention: {', '.join(triggers(csv_tool))}")
        notes.append("attached 'csv_lookup' by rule: CSV present and requirements refer to its contents")
    return list(selected.values()), notes


def _with_baseline(section: str, key: str) -> str:
    base = BASELINE.get(key)
    return f"{base} {section.strip()}".strip() if base else section.strip()


def _conflict_lines(report: GroundabilityReport) -> list[str]:
    return [f'On "{c.topic}": {c.a.doc_id} says "{c.a.quote}" but {c.b.doc_id} says "{c.b.quote}".'
            for c in report.contradictions]


def generate_agent(req: Requirements, report: GroundabilityReport, corpus: Corpus, llm: LLM,
                   embeddings_available: bool) -> tuple[AgentDefinition, list[str]]:
    supported = [f"{f.topic}" + (f" (partial: {f.note})" if f.status == "partial" else "")
                 for f in report.findings if f.status != "unsupported"]
    unsupported = [f.topic for f in report.by_status("unsupported")]
    conflicts = _conflict_lines(report)
    tools = [t.spec() for t in load_builtin_tools().values()]
    req_view = req.model_dump(include={"objective", "scope", "audience", "tone", "must_answer", "must_refuse",
                                       "required_capabilities", "output_format", "assumptions"})

    gen = llm.json("generator_agent", _GeneratedAgent, requirements=req_view, supported_topics=supported or ["(none)"],
                   unsupported_topics=unsupported or ["(none)"], conflicts=conflicts or ["(none)"], tools=tools,
                   max_tokens=2500)

    notes: list[str] = []
    chunking, retrieval, retrieval_notes = choose_retrieval(corpus, embeddings_available)
    notes += retrieval_notes
    selected, tool_notes = gate_tools(gen.tools, req, corpus, report)
    notes += tool_notes

    prompt = PromptSections(**{k: _with_baseline(v, k) for k, v in gen.prompt.model_dump().items()})
    # Unsupported topics must be refused whatever the model wrote in its lists.
    disallowed = list(dict.fromkeys(gen.disallowed_topics + req.must_refuse))
    allowed = [t for t in (gen.allowed_topics or [f.topic for f in report.findings if f.status != "unsupported"])
               if t not in unsupported]

    definition = AgentDefinition(
        name=_slug(gen.name),
        description=gen.description.strip(),
        audience=req.audience,
        scope=req.scope,
        allowed_topics=allowed,
        disallowed_topics=disallowed,
        prompt=prompt,
        corpus=CorpusRef(path=corpus_path_for_definition(corpus.folder), fingerprint=corpus.fingerprint,
                         files=corpus.doc_ids),
        chunking=chunking,
        retrieval=retrieval,
        tools=selected,
        refusal_message=gen.refusal_message.strip() or "I can't answer that from the documents I have access to.",
        known_conflicts=conflicts,
        target_score=llm.settings.target_score,
        provenance=Provenance(factory_version=__version__, provider=llm.provider.name, model=llm.model_name),
    )
    return definition, notes
