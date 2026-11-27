"""Requirement 8: generic agent runner.

Loads any valid AgentDefinition, rebuilds the retrieval index from the
definition's own corpus and chunking settings, attaches only the tools the
definition lists, and answers with the fixed JSON response protocol.
Nothing in here knows which domain the agent is for.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .config import PROJECT_ROOT
from .corpus import Corpus
from .llm.base import BudgetExceeded, LLMError
from .llm.client import LLM
from .models import AgentAnswer, AgentDefinition
from .tools.registry import ToolContext, load_builtin_tools, run_tool

MAX_TOOL_STEPS = 3
EXCERPT_CHARS = 1200


class AgentStep(BaseModel):
    action: Literal["answer", "tool"] = "answer"
    tool: str = ""
    arguments: dict = Field(default_factory=dict)
    answer: str = ""
    citations: list[str] = Field(default_factory=list)
    refused: bool = False
    refusal_reason: str = ""


def resolve_corpus_path(definition: AgentDefinition, override: str | Path | None = None) -> Path:
    if override:
        return Path(override)
    path = Path(definition.corpus.path)
    return path if path.is_absolute() else PROJECT_ROOT / path


def load_definition(path: str | Path) -> AgentDefinition:
    return AgentDefinition.model_validate_json(Path(path).read_text())


class Agent:
    def __init__(self, definition: AgentDefinition, corpus: Corpus, llm: LLM):
        self.definition = definition
        self.corpus = corpus
        self.llm = llm
        registry = load_builtin_tools()
        self.tool_names = [t.name for t in definition.tools if t.name in registry]
        self.tool_specs = [registry[n].spec() for n in self.tool_names]
        self.tool_ctx = ToolContext(corpus_folder=corpus.folder, csv_files=[d.doc_id for d in corpus.csv_docs])
        self.system_prompt = definition.prompt.render()
        self.warnings: list[str] = []

    @classmethod
    def load(cls, path: str | Path, llm: LLM, corpus_path: str | Path | None = None) -> "Agent":
        return cls.from_definition(load_definition(path), llm, corpus_path)

    @classmethod
    def from_definition(cls, definition: AgentDefinition, llm: LLM, corpus_path: str | Path | None = None,
                        corpus: Corpus | None = None) -> "Agent":
        """`corpus` may be passed to reuse an already-built index with the same chunking."""
        if corpus is None or corpus.chunking != definition.chunking:
            corpus = Corpus.build(resolve_corpus_path(definition, corpus_path), definition.chunking, llm,
                                  use_embeddings=definition.retrieval.use_embeddings)
        agent = cls(definition, corpus, llm)
        if corpus.fingerprint != definition.corpus.fingerprint:
            agent.warnings.append("documents have changed since this agent was generated and evaluated")
        if definition.retrieval.use_embeddings and corpus.index.mode != "hybrid":
            agent.warnings.append("embedding model unavailable: retrieval is running BM25-only")
        return agent

    def ask(self, question: str) -> AgentAnswer:
        result = AgentAnswer(question=question)
        hits = self.corpus.search(question, self.definition.retrieval)
        result.retrieved = [h.chunk.chunk_id for h in hits]

        # Nothing relevant retrieved and no tools that could help: refusing without a model call is
        # both cheaper and safer than letting the model improvise.
        if not hits and not self.tool_names:
            result.refused = True
            result.refusal_reason = "No relevant passage was found in the documents."
            result.answer = ""
            return result

        excerpts = [{"chunk_id": h.chunk.chunk_id, "section": h.chunk.section, "text": h.chunk.text[:EXCERPT_CHARS]}
                    for h in hits]
        tool_results: list[dict] = []
        step = None
        for _ in range(MAX_TOOL_STEPS + 1):
            try:
                step = self.llm.json(
                    "runner_agent", AgentStep, agent_prompt=self.system_prompt, question=question,
                    excerpts=excerpts or "(none found)", conflicts=self.definition.known_conflicts or "(none)",
                    tools=self.tool_specs or "(no tools: answer from the excerpts only)",
                    tool_results=tool_results or "(none)", next_step=self._next_step(tool_results),
                    max_tokens=700,
                )
            except BudgetExceeded:
                raise  # the evaluation loop marks remaining cases as not run
            except LLMError as exc:
                result.error = str(exc)
                result.contract_ok = False
                return result
            if step.action != "tool":
                break
            if len(result.tool_calls) >= MAX_TOOL_STEPS:
                step = None
                break
            record = run_tool(step.tool, step.arguments, self.tool_ctx, allowed=self.tool_names)
            result.tool_calls.append(record)
            tool_results.append(record.model_dump())

        if step is None or step.action != "answer":
            result.error = f"no final answer after {MAX_TOOL_STEPS} tool calls"
            result.contract_ok = False
            return result

        result.answer = step.answer.strip()
        result.refused = step.refused
        result.refusal_reason = step.refusal_reason.strip()
        self._check_contract(result, step.citations)
        return result

    def _next_step(self, tool_results: list[dict]) -> str:
        # Small models ignore tool instructions buried in the system prompt; a local, explicit
        # decision step right before they answer works much better.
        if not self.tool_names:
            return "Now reply with your JSON answer."
        if not tool_results:
            return ("Before answering, decide: does this question need arithmetic, an exact table lookup, a date "
                    "calculation or weather data? If yes, reply now with ONE tool call. If not, reply with your "
                    "JSON answer.")
        return ("Use the tool results above. Call another tool only if something is still missing; otherwise "
                "reply with your JSON answer and cite the ids you used.")

    def _check_contract(self, result: AgentAnswer, citations: list[str]) -> None:
        """Keep only citations the agent was actually shown; flag contract violations."""
        shown = set(result.retrieved)
        for call in result.tool_calls:
            if call.ok and call.tool == "csv_lookup":
                shown.update(row["row_id"] for row in _rows(call.output))
        valid = [c.strip() for c in citations if c.strip() in shown]
        result.citations = list(dict.fromkeys(valid))
        invalid = [c for c in citations if c.strip() not in shown]
        result.invalid_citations = invalid
        problems = []
        if invalid:
            problems.append(f"cited ids that were not provided: {invalid}")
        if not result.refused and not result.answer:
            problems.append("empty answer without refusal")
        if not result.refused and result.answer and not result.citations and not result.tool_calls:
            problems.append("answer has no valid citation")
        if result.refused and not result.refusal_reason:
            result.refusal_reason = self.definition.refusal_message
        words = len(result.answer.split())
        if words > self.definition.output_contract.max_words * 1.5:
            problems.append(f"answer is {words} words, contract max is {self.definition.output_contract.max_words}")
        if problems:
            result.contract_ok = False
            result.error = "; ".join(problems)


def _rows(tool_output: str) -> list[dict]:
    start = tool_output.find("[")
    if start == -1:
        return []
    try:
        rows = json.loads(tool_output[start:])
    except json.JSONDecodeError:
        return []
    return [r for r in rows if isinstance(r, dict) and "row_id" in r]
