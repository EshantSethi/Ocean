# Architecture

ForgeAI is one Python package (`forgeai/`), a folder of prompt files (`prompts/`), a CLI and a Streamlit UI.
Every stage reads and writes plain JSON in a run folder, so each step can be inspected or re-run on its own.

```mermaid
flowchart TD
    A[brief + document folder] --> B[ingest & chunk<br/>docs/ingest.py, docs/chunking.py]
    B --> C[hybrid index<br/>BM25 + embeddings]
    B --> D[intake interviewer<br/>≤ 5 questions → requirements]
    D --> E[groundability guard<br/>retrieve → verdict → verify quotes<br/>→ contradictions]
    E -->|unsupported topics → must-refuse| F{human checkpoint<br/>optional}
    F --> G[agent generator<br/>prompt sections, retrieval params,<br/>gated tool selection]
    E --> H[eval generator<br/>≥ 20 validated cases, frozen]
    G --> I[generic runner<br/>runs the agent on every case]
    H --> I
    I --> J[judge<br/>deterministic checks + per-fact LLM judge]
    J --> K[diagnose<br/>retrieval miss / prompt defect /<br/>hallucination / wrong refusal]
    K --> L[optimizer<br/>≤ 2 targeted changes]
    L -->|new version, ≤ 3 iterations,<br/>kept only if better| I
    J --> M[report.md, scorecards,<br/>iteration log, agent_final.json]
    M --> N[chat runner: CLI or UI]
```

## Modules

| Area | Module | Responsibility |
|---|---|---|
| Config | `config.py` | Settings from environment / `.env` |
| Data models | `models.py` | Every artifact as a pydantic model (requirements, findings, agent definition, eval cases, results, iterations) |
| LLM access | `llm/client.py` | Prompt loading, JSON validation + one repair retry, cache, call budget, call log |
| Providers | `llm/ollama.py`, `llm/openai_compat.py`, `llm/mock.py` | Transport only. The mock is a labelled heuristic test mode |
| Documents | `docs/ingest.py`, `docs/chunking.py`, `corpus.py` | PDF/DOCX/MD/TXT/CSV loading, section-aware chunking, CSV row chunks |
| Retrieval | `retrieval/bm25.py`, `retrieval/index.py` | BM25 + optional embeddings, blended with `bm25_weight` |
| Intake | `intake.py` | Draft requirements, ≤ 5 questions, answers or assumptions |
| Groundability | `groundability.py` | Topic support with verified quotes, contradictions between documents |
| Generation | `generator.py` | Agent definition, retrieval heuristics, tool gating |
| Tools | `tools/*.py` | csv_lookup, calculator, weather (Open-Meteo), datetime |
| Runner | `runner.py` | Loads any definition, retrieval + JSON tool loop, citation contract |
| Evals | `evalgen.py` | Category quotas, generation from chunks, validation, rejected-candidate log |
| Judge | `judge.py` | Per-case scoring, scorecard |
| Optimization | `diagnose.py`, `optimizer.py` | Failure categories, targeted fixes, overfitting guard |
| Orchestration | `pipeline.py` | Stage methods, iteration loop, artifacts |
| Reporting | `report.py` | Markdown report from artifacts only |
| Interfaces | `cli.py`, `app/streamlit_app.py` | `build`, `chat`, `eval`, `check`; web UI |

## Where the model is trusted, and where it is checked

| Model output | Check in code |
|---|---|
| Requirements draft | Schema validation; at most 5 questions; finalize step cannot drop must-answer topics |
| "Topic is supported" | Quote must occur in the cited chunk, which must be one of the retrieved chunks; otherwise downgraded |
| "Documents contradict" | Both quotes verified, different documents, statements about the same thing |
| Tool proposals | Registry membership, CSV present, requirement terms or CSV-backed evidence |
| Eval cases | Quote in chunk, key facts backed by chunk (numbers exact), refusal cases re-checked, duplicates removed |
| Agent answers | Citations must be ids the agent was shown; numbers must appear in retrieved text or tool output |
| LLM judge verdict | Must quote the answer verbatim; quote must contain the fact's numbers |
| Prompt rewrites | No new numbers, no restated test questions, factory baseline rule kept |
