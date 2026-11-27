"""Command line interface.

  forgeai build --brief brief.txt --docs folder/ --out runs/name [--answers notes.json | --interactive] [--review]
  forgeai chat runs/name/agent_final.json [--question "..."]
  forgeai eval runs/name/agent_final.json --evalset runs/name/evalset.json --out runs/name/recheck
  forgeai check
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import Settings
from .llm.client import make_llm


def _progress(msg: str) -> None:
    print(f"  · {msg}", flush=True)


def _read_brief(value: str) -> str:
    path = Path(value)
    return path.read_text() if path.exists() else value


def _check_provider(llm) -> bool:
    ok, detail = llm.provider.available()
    label = "MOCK MODE (no model; outputs are heuristic, not model-generated)" if llm.is_mock else llm.label()
    print(f"provider: {label} — {detail}")
    return ok


def cmd_build(args, settings: Settings) -> int:
    from .intake import cli_answerer, load_notes, no_answers, notes_answerer
    from .models import Requirements
    from .pipeline import FactoryRun

    llm = make_llm(settings, args.provider)
    if not _check_provider(llm):
        print("The model provider is not reachable. Start Ollama (`ollama serve`) or use --provider mock "
              "to test the pipeline without a model.", file=sys.stderr)
        return 2
    if args.interactive:
        answer = cli_answerer
    elif args.answers:
        answer = notes_answerer(load_notes(args.answers))
    else:
        answer = no_answers

    def review(run: FactoryRun) -> None:
        path = run.out / "requirements.json"
        print(f"\nRequirements written to {run.out / 'requirements.md'}.\n"
              f"Edit {path} if needed, then press Enter to continue (Ctrl+C to stop).")
        input()
        run.requirements = Requirements.model_validate_json(path.read_text())
        run.requirements.approved_by_human = True
        run.save_requirements()

    run = FactoryRun(_read_brief(args.brief), args.docs, args.out, llm, _progress)
    run.run_all(answer, review if args.review else None)
    final = run.scorecards[-1] if run.scorecards else None
    best = next((c for c in run.scorecards if c.agent_version == run.definition.provenance.version), final)
    print(f"\nDone. Final agent: {run.out / 'agent_final.json'}")
    if best:
        print(f"Pass rate: {best.pass_rate:.0%} ({best.n_passed}/{best.n_cases}). Stop reason: {run.stop_reason}")
    print(f"Report: {run.out / 'report.md'}")
    return 0


def cmd_chat(args, settings: Settings) -> int:
    from .runner import Agent

    llm = make_llm(settings, args.provider)
    if not _check_provider(llm):
        return 2
    agent = Agent.load(args.agent, llm, args.docs)
    d = agent.definition
    print(f"Loaded agent '{d.name}' (v{d.provenance.version}): {d.description}")
    print(f"Documents: {len(agent.corpus.docs)} files | tools: {agent.tool_names or 'none'} | "
          f"retrieval: {agent.corpus.index.mode}, top_k={d.retrieval.top_k}")
    for w in agent.warnings:
        print(f"WARNING: {w}")

    def show(question: str) -> None:
        ans = agent.ask(question)
        if ans.refused:
            print(f"[refused] {ans.refusal_reason}")
        else:
            print(ans.answer)
        if ans.citations:
            print("sources: " + ", ".join(ans.citations))
        for call in ans.tool_calls:
            print(f"tool {call.tool}({json.dumps(call.arguments)}) -> {'ok' if call.ok else 'error'}")
        if ans.error:
            print(f"(contract warning: {ans.error})")

    if args.question:
        show(args.question)
        return 0
    print("Ask a question (empty line or Ctrl+D to quit).")
    while True:
        try:
            question = input("\n> ").strip()
        except EOFError:
            break
        if not question:
            break
        show(question)
    return 0


def cmd_eval(args, settings: Settings) -> int:
    from .diagnose import diagnose
    from .judge import evaluate, scorecard
    from .models import EvalSet
    from .report import scorecard_table
    from .runner import Agent

    llm = make_llm(settings, args.provider)
    if not _check_provider(llm):
        return 2
    agent = Agent.load(args.agent, llm, args.docs)
    for w in agent.warnings:
        print(f"WARNING: {w}")
    evalset = EvalSet.model_validate_json(Path(args.evalset).read_text())
    results = diagnose(evaluate(agent, evalset, llm, _progress))
    card = scorecard(results, agent.definition.provenance.version)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps([r.model_dump() for r in results], indent=2))
    (out / "scorecard.json").write_text(card.model_dump_json(indent=2))
    print(scorecard_table([card]))
    for r in results:
        if r.status != "pass":
            print(f"- {r.case_id} [{r.failure_category or r.status}] {r.diagnosis}")
    return 0


def cmd_check(args, settings: Settings) -> int:
    llm = make_llm(settings, args.provider)
    ok = _check_provider(llm)
    if ok and not llm.is_mock:
        vec = llm.embed(["test"])
        print(f"embeddings ({settings.embed_model}): {'ok' if vec else 'unavailable -> BM25-only retrieval'}")
    return 0 if ok else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="forgeai", description="ForgeAI: the agent that builds agents")
    parser.add_argument("--provider", choices=["ollama", "openai_compat", "mock"], default=None,
                        help="override FORGEAI_PROVIDER")
    parser.add_argument("--model", default=None, help="override FORGEAI_MODEL")
    sub = parser.add_subparsers(dest="command", required=True)

    b = sub.add_parser("build", help="run the factory on a brief and a document folder")
    b.add_argument("--brief", required=True, help="brief text or path to a text file")
    b.add_argument("--docs", required=True, help="folder with the documents")
    b.add_argument("--out", required=True, help="run folder for all artifacts")
    g = b.add_mutually_exclusive_group()
    g.add_argument("--answers", help="JSON file with requester notes used to answer the intake questions")
    g.add_argument("--interactive", action="store_true", help="answer the intake questions in the terminal")
    b.add_argument("--review", action="store_true", help="pause to review/edit requirements before generation")
    b.add_argument("--cases", type=int, default=None, help="number of eval cases (minimum 20)")
    b.add_argument("--no-llm-judge", action="store_true", help="deterministic judging only")
    b.add_argument("--target", type=float, default=None, help="target pass rate (default 0.85)")

    c = sub.add_parser("chat", help="chat with a generated agent")
    c.add_argument("agent", help="path to an agent definition JSON")
    c.add_argument("--docs", default=None, help="override the document folder")
    c.add_argument("--question", default=None, help="ask one question and exit")

    e = sub.add_parser("eval", help="re-run an eval set against an agent definition")
    e.add_argument("agent")
    e.add_argument("--evalset", required=True)
    e.add_argument("--out", required=True)
    e.add_argument("--docs", default=None)

    sub.add_parser("check", help="check that the model provider is reachable")

    args = parser.parse_args(argv)
    settings = Settings.from_env()
    if args.model:
        settings.model = args.model
    if getattr(args, "cases", None):
        settings.num_eval_cases = max(20, args.cases)
    if getattr(args, "no_llm_judge", False):
        settings.use_llm_judge = False
    if getattr(args, "target", None) is not None:
        settings.target_score = args.target
    handlers = {"build": cmd_build, "chat": cmd_chat, "eval": cmd_eval, "check": cmd_check}
    return handlers[args.command](args, settings)


if __name__ == "__main__":
    sys.exit(main())
