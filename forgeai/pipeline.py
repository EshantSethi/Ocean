"""Orchestrates the factory end to end and writes every artifact to a run folder.

Each stage is a method so the CLI can run them all and the UI can run them one
at a time (with the human checkpoint between intake and generation).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

from pydantic import BaseModel

from . import __version__
from .corpus import Corpus
from .diagnose import diagnose, failure_counts
from .evalgen import generate_evalset, validate_evalset
from .generator import generate_agent
from .groundability import apply_findings, check_groundability
from .intake import Answerer, run_intake
from .judge import evaluate, scorecard
from .llm.base import BudgetExceeded
from .llm.client import LLM
from .models import (AgentDefinition, CaseResult, EvalSet, GroundabilityReport, IterationRecord, Requirements,
                     Scorecard, utc_now)
from .optimizer import optimize
from .report import render_report, requirements_markdown, iteration_log_markdown
from .runner import Agent

Progress = Callable[[str], None]

# Hard cap from the assignment; settings can lower it but never raise it.
MAX_ITERATIONS = 3


def _git_commit() -> str:
    """Commit of the factory code that produced a run (with '+dirty' for uncommitted changes)."""
    import subprocess

    from .config import PROJECT_ROOT
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT, capture_output=True,
                             text=True, timeout=5).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "forgeai", "prompts"], cwd=PROJECT_ROOT,
                               capture_output=True, text=True, timeout=5).stdout.strip()
        return (sha + ("+dirty" if dirty else "")) or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _jsonable(data):
    if isinstance(data, BaseModel):
        return data.model_dump(mode="json")
    if isinstance(data, (list, tuple)):
        return [_jsonable(x) for x in data]
    if isinstance(data, dict):
        return {k: _jsonable(v) for k, v in data.items()}
    return data


def _write(path: Path, data) -> None:
    path.write_text(json.dumps(_jsonable(data), indent=2, ensure_ascii=False))


class FactoryRun:
    def __init__(self, brief: str, docs: str | Path, out_dir: str | Path, llm: LLM, progress: Progress | None = None):
        self.brief = brief.strip()
        self.docs = Path(docs)
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.llm = llm
        self.progress = progress or (lambda msg: None)
        llm.log_path = self.out / "llm_calls.jsonl"
        self.started = time.monotonic()

        self.corpus: Corpus | None = None
        self.requirements: Requirements | None = None
        self.groundability: GroundabilityReport | None = None
        self.definition: AgentDefinition | None = None
        self.generation_notes: list[str] = []
        self.evalset: EvalSet | None = None
        self.scorecards: list[Scorecard] = []
        self.iterations: list[IterationRecord] = []
        self.final_results: list[CaseResult] = []
        self.stop_reason = ""

        self.meta = {
            "factory_version": __version__, "provider": llm.provider.name, "model": llm.model_name,
            "judge_model": ("none (mock)" if llm.is_mock else llm.settings.effective_judge_model)
            if llm.settings.use_llm_judge else "(LLM judge off)",
            "mock": llm.is_mock, "docs": str(self.docs), "started_at": utc_now(),
            "target_score": llm.settings.target_score, "max_iterations": llm.settings.max_iterations,
            "git_commit": _git_commit(),
        }
        (self.out / "brief.txt").write_text(self.brief + "\n")
        _write(self.out / "run_meta.json", self.meta)

    # ------------------------------------------------------------------ stages

    def load_documents(self) -> Corpus:
        self.progress("loading documents")
        self.corpus = Corpus.build(self.docs, llm=self.llm)
        self.meta["retrieval_mode"] = self.corpus.index.mode
        self.meta["skipped_files"] = self.corpus.skipped
        _write(self.out / "corpus_inventory.json", {"documents": self.corpus.inventory(),
                                                   "skipped": self.corpus.skipped,
                                                   "chunks": len(self.corpus.chunks)})
        return self.corpus

    def intake(self, answer: Answerer) -> Requirements:
        self.progress("intake: analysing brief and documents")
        self.requirements = run_intake(self.brief, self.corpus, self.llm, answer)
        self.save_requirements()
        return self.requirements

    def save_requirements(self) -> None:
        _write(self.out / "requirements.json", self.requirements)
        (self.out / "requirements.md").write_text(requirements_markdown(self.requirements, self.groundability))

    def check_groundability(self) -> GroundabilityReport:
        self.groundability = check_groundability(self.requirements, self.corpus, self.llm, self.progress)
        self.requirements = apply_findings(self.requirements, self.groundability)
        _write(self.out / "groundability.json", self.groundability)
        self.save_requirements()
        return self.groundability

    def generate(self) -> AgentDefinition:
        self.progress("generating agent definition")
        self.definition, self.generation_notes = generate_agent(
            self.requirements, self.groundability, self.corpus, self.llm,
            embeddings_available=self.corpus.index.mode == "hybrid")
        _write(self.out / "agent_v0.json", self.definition)
        _write(self.out / "generation_notes.json", self.generation_notes)
        return self.definition

    def generate_evals(self) -> EvalSet:
        self.evalset = generate_evalset(self.requirements, self.groundability, self.corpus, self.llm,
                                        total=self.llm.settings.num_eval_cases, progress=self.progress)
        _write(self.out / "evalset.json", self.evalset)
        problems = validate_evalset(self.evalset)
        self.meta["evalset_problems"] = problems
        if problems:
            self.progress(f"eval set warnings: {problems}")
        return self.evalset

    def _evaluate(self, definition: AgentDefinition, label: int) -> tuple[list[CaseResult], Scorecard]:
        agent = Agent.from_definition(definition, self.llm, corpus=self.corpus)
        results = diagnose(evaluate(agent, self.evalset, self.llm, self.progress))
        card = scorecard(results, definition.provenance.version)
        _write(self.out / f"results_iter{label}.json", results)
        return results, card

    def optimize_loop(self) -> None:
        settings = self.llm.settings
        results, card = self._evaluate(self.definition, 0)
        self.scorecards = [card]
        best_def, best_results, best_card = self.definition, results, card
        tried: set[str] = set()
        max_iterations = min(MAX_ITERATIONS, settings.max_iterations)
        next_version = self.definition.provenance.version + 1
        self.stop_reason = f"iteration budget exhausted ({max_iterations} iterations)"

        for it in range(1, max_iterations + 1):
            if best_card.pass_rate >= settings.target_score:
                self.stop_reason = (f"target reached: pass rate {best_card.pass_rate:.0%} >= "
                                    f"target {settings.target_score:.0%}")
                break
            failed = [r for r in best_results if r.failure_category]
            if not failed:
                self.stop_reason = "no diagnosable failures left (remaining cases did not run)"
                break
            self.progress(f"iteration {it}: optimizing {len(failed)} failures")
            try:
                opt = optimize(best_def, best_results, self.evalset, self.llm, tried)
            except BudgetExceeded as exc:
                self.stop_reason = f"LLM call budget exhausted during optimization: {exc}"
                break
            # Every candidate gets its own version number, including ones that are later reverted.
            opt.definition.provenance.version = next_version
            next_version += 1
            record = IterationRecord(
                iteration=it, agent_version_before=best_def.provenance.version,
                agent_version_after=opt.definition.provenance.version, score_before=best_card.pass_rate,
                failed_cases=[r.case_id for r in failed], failure_categories=failure_counts(best_results),
                causes=[f"{r.case_id} [{r.failure_category}]: {r.diagnosis}" for r in failed],
                changes=opt.changes, note="; ".join(opt.notes))
            if not opt.changes:
                record.kept = False
                record.remaining_failures = [r.case_id for r in best_results if r.status != "pass"]
                record.note = (record.note + "; " if record.note else "") + "no applicable fix left"
                self.iterations.append(record)
                self.stop_reason = "no applicable fix left for the remaining failures"
                break

            _write(self.out / f"agent_v{opt.definition.provenance.version}.json", opt.definition)
            try:
                results, card = self._evaluate(opt.definition, it)
            except BudgetExceeded as exc:
                self.stop_reason = f"LLM call budget exhausted during evaluation: {exc}"
                break
            self.scorecards.append(card)
            before = {r.case_id: r.status for r in best_results}
            after = {r.case_id: r.status for r in results}
            record.score_after = card.pass_rate
            record.newly_fixed = [c for c, s in after.items() if s == "pass" and before.get(c) != "pass"]
            record.newly_broken = [c for c, s in after.items() if s != "pass" and before.get(c) == "pass"]
            record.remaining_failures = [r.case_id for r in results if r.status != "pass"]
            record.regression = card.pass_rate < best_card.pass_rate or bool(record.newly_broken)
            # Keep the new version only if it measurably improves (pass rate, then mean score); a change that
            # does not help is reverted so the agent does not accumulate untested prompt noise.
            record.kept = (card.pass_rate, card.mean_score) > (best_card.pass_rate, best_card.mean_score)
            if not record.kept:
                record.note = (record.note + "; " if record.note else "") + \
                    f"reverted to v{best_def.provenance.version}: no improvement"
            self.iterations.append(record)
            if record.kept:
                best_def, best_results, best_card = opt.definition, results, card
        else:
            if best_card.pass_rate >= settings.target_score:
                self.stop_reason = (f"target reached: pass rate {best_card.pass_rate:.0%} >= "
                                    f"target {settings.target_score:.0%}")

        self.definition, self.final_results = best_def, best_results
        _write(self.out / "agent_final.json", best_def)
        _write(self.out / "scorecards.json", self.scorecards)
        _write(self.out / "iteration_log.json", self.iterations)
        (self.out / "iteration_log.md").write_text(iteration_log_markdown(self.iterations, self.scorecards))

    def report(self) -> str:
        self.meta["finished_at"] = utc_now()
        self.meta["duration_s"] = round(time.monotonic() - self.started, 1)
        self.meta["llm_usage"] = self.llm.stats()
        self.meta["stop_reason"] = self.stop_reason
        _write(self.out / "run_meta.json", self.meta)
        text = render_report(self)
        (self.out / "report.md").write_text(text)
        self.progress(f"report written to {self.out / 'report.md'}")
        return text

    # ------------------------------------------------------------------ all stages

    def run_all(self, answer: Answerer, review: Callable[["FactoryRun"], None] | None = None) -> "FactoryRun":
        self.load_documents()
        self.intake(answer)
        self.check_groundability()
        if review:  # human checkpoint: requester may edit requirements before generation
            review(self)
        self.generate()
        self.generate_evals()
        self.optimize_loop()
        self.report()
        return self
