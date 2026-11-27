# ForgeAI — the agent that builds agents

ForgeAI takes a one-paragraph brief and a folder of documents, and produces a working, tested question-answering
agent:

- requirements and an assessment of what the documents can support
- a declarative agent definition: system prompt, retrieval settings and tools
- an automatically generated eval set
- up to three rounds of targeted self-improvement
- a report that says what still fails and why

It is built for a local open-source model (Ollama). Every model output that can be checked is checked in code,
because a small model will sometimes invent quotes, facts or test cases.

Built for the OceanAI Jr. GenAI Engineer assignment.

## What it does

```
forgeai build --brief brief.txt --docs my_docs/ --out runs/my_agent
```

1. **Intake.** Reads the brief and a compact inventory of the documents. Asks at most 5 clarifying questions,
   then writes `requirements.json` with scope, audience, tone, must-answer and must-refuse topics. The questions
   can be answered in the terminal or from a notes file. Unanswered questions are recorded as explicit
   assumptions, so a run can be fully unattended.
2. **Groundability guard.** Checks every must-answer topic against the documents. A topic only counts as
   supported if the model quotes a passage that is really there. Unsupported topics (for example "payroll
   deductions" when no document covers payroll) are flagged and become must-refuse topics before any agent is
   generated. Contradictions between documents are found and passed to the agent.
3. **Agent generator.** Writes the system prompt in named sections and picks chunking and retrieval parameters
   from corpus statistics. It selects tools from the registry, and a tool is attached only if a requirement
   needs it: the HR demo gets no weather tool.
4. **Eval generator.** Builds at least 20 cases from the documents: answerable, multi-document, ambiguous,
   conflicting-evidence, missing-evidence and out-of-scope. Each case is validated against its source before it
   is accepted.
5. **Judge.** Runs deterministic checks first (facts, citations, refusals, retrieval, invented numbers). A local
   LLM judge is used only for facts the deterministic checks could not confirm, and it must quote the answer.
6. **Critic–optimizer loop.** Classifies each failure as retrieval miss, prompt defect, hallucination or wrong
   refusal. It applies at most two targeted changes, re-runs the evals, and keeps the change only if the score
   improves. It runs at most 3 iterations, and regressions are logged.
7. **Report.** `report.md` is rendered from the result files: the final definition, per-iteration scorecards,
   remaining failures with their diagnosis, and known limitations.
8. **Runner.** `forgeai chat runs/my_agent/agent_final.json` loads any generated definition. It needs no code
   per agent.

## Install

Requires Python 3.11–3.13; Python 3.12 is recommended.

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate   # or: python3.12 -m venv .venv
uv pip install -r requirements.txt                          # or: pip install -r requirements.txt
pip install -e . --no-deps                                  # installs the `forgeai` command

# Local model (free, no API key)
brew install ollama            # macOS; see ollama.com for Linux/Windows
ollama serve &                 # or: brew services start ollama
ollama pull qwen2.5:7b-instruct
ollama pull nomic-embed-text   # optional; without it retrieval is BM25-only

forgeai check                  # verifies the model and embeddings are reachable
```

## Configuration

Copy `.env.example` to `.env`. The main settings:

| Variable | Default | Meaning |
|---|---|---|
| `FORGEAI_PROVIDER` | `ollama` | `ollama`, `openai_compat` (LM Studio, vLLM, Groq, ...) or `mock` |
| `FORGEAI_MODEL` | `qwen2.5:7b-instruct` | generation, agent and judge model |
| `FORGEAI_JUDGE_MODEL` | same as model | a different judge model reduces self-preference |
| `FORGEAI_EMBED_MODEL` | `nomic-embed-text` | embeddings for hybrid retrieval |
| `FORGEAI_TARGET_SCORE` | `0.85` | the loop stops early when the pass rate reaches this |
| `FORGEAI_MAX_ITERATIONS` | `3` | can be lowered, never raised above 3 |
| `FORGEAI_MAX_LLM_CALLS` | `1500` | per-run budget; cases not run are reported as not run |
| `FORGEAI_NUM_EVAL_CASES` | `24` | minimum 20 |

**Mock mode** (`--provider mock`) runs the whole pipeline with simple keyword heuristics instead of a model. It
is for tests and UI walkthroughs. Every artifact it produces is labelled `mock`, and its report starts with a
"MOCK RUN — NOT MODEL OUTPUT" banner.

## Usage

```bash
# Run the factory unattended (questions fall back to recorded assumptions)
forgeai build --brief "I need an assistant that..." --docs path/to/docs --out runs/new_agent

# Answer the intake questions in the terminal and review the requirements before generation
forgeai build --brief brief.txt --docs docs/ --out runs/new_agent --interactive --review

# Answer the intake questions from requester notes (used for the committed demos)
forgeai build --brief demos/hr_policy/brief.txt --docs demos/hr_policy/docs \
  --answers demos/hr_policy/answers.json --out runs/hr_policy

# Chat with any generated agent
forgeai chat runs/hr_policy/agent_final.json
forgeai chat runs/ship_spares/agent_final.json --question "Is NEP-CU-2102 in stock?"

# Re-run a saved eval set against an agent, e.g. after the documents changed
forgeai eval runs/hr_policy/agent_final.json --evalset runs/hr_policy/evalset.json --out runs/hr_policy/recheck

# Web UI: build, inspect runs, chat
streamlit run app/streamlit_app.py
```

`python -m forgeai ...` works as well as `forgeai ...`.

## What a run produces

| File | Content |
|---|---|
| `requirements.json` / `.md` | requirements, questions and answers or assumptions, unsupported topics |
| `groundability.json` | per-topic support with verified quotes, contradictions |
| `agent_v0.json` … `agent_final.json` | every agent version; `agent_final.json` is the one kept |
| `generation_notes.json` | why each tool was attached or rejected, retrieval choices |
| `evalset.json` | generated cases, prompt hashes, rejected candidates with reasons |
| `results_iterN.json` | per-case answers, metrics, failure category and diagnosis |
| `scorecards.json`, `iteration_log.json` / `.md` | per-iteration scores, changes, fixed/broken cases |
| `report.md` | the final report |
| `run_meta.json`, `llm_calls.jsonl` | model, timings, token counts, every model call |

## Example agent definition (abridged)

```json
{
  "schema_version": "1.0",
  "name": "hr-policy-assistant",
  "audience": "Shore staff at the Mumbai office",
  "allowed_topics": ["casual leave entitlement", "work from home rules", "..."],
  "disallowed_topics": ["salary structure and payroll deductions (not covered by the provided documents)"],
  "prompt": {"role": "...", "scope": "...", "grounding": "Use only the document excerpts ...",
             "refusal": "...", "citation": "...", "format": "..."},
  "corpus": {"path": "demos/hr_policy/docs", "fingerprint": "…", "files": ["leave_policy.pdf", "..."]},
  "chunking": {"size": 550, "overlap": 91},
  "retrieval": {"top_k": 6, "bm25_weight": 0.5, "min_score": 0.0, "use_embeddings": true},
  "tools": [{"name": "datetime", "justification": "...", "requirement": "..."}],
  "output_contract": {"fields": {"answer": "...", "citations": "...", "refused": "...", "refusal_reason": "..."},
                      "citation_format": "<doc_id>#<chunk number>", "max_words": 180},
  "known_conflicts": ["On \"casual leave\": leave_policy.pdf says \"... 8 days ...\" but employee_handbook.pdf says \"... 10 days ...\""],
  "provenance": {"factory_version": "0.1.0", "provider": "ollama", "model": "qwen2.5:7b-instruct", "version": 1}
}
```

See `runs/*/agent_final.json` for complete definitions.

## Tests

```bash
pytest                 # 100+ offline tests (mock provider, no network, a few seconds)
pytest -m ollama       # integration tests against a running Ollama server
```

The tests cover:

- ingestion of every supported format; retrieval
- quote verification; the groundability downgrade when a model invents a quote
- the cap of 5 intake questions; tool gating (HR → no weather; no CSV → no csv_lookup)
- tool safety (for example, the calculator rejects code)
- the definition round-trip; runner refusals and citation filtering; the tool-step limit
- eval-case validation (fabricated quotes are dropped; refusal cases the documents answer are dropped)
- judge metrics and LLM-judge quote verification
- every branch of the failure decision tree; the optimizer overfitting guard
- the hard cap of 3 iterations; a deliberately harmful prompt change that must be detected as a regression and
  reverted
- end-to-end runs on both demos and on an unseen corpus
- a check that the factory code contains no demo-specific strings
- a headless test of the Streamlit UI

## Repository layout

```
forgeai/            the factory (see docs/architecture.md)
prompts/            every prompt the factory uses, one file each
app/                Streamlit UI
demos/              two demo briefs, document sets, requester notes and synthesis prompts
runs/               committed artifacts of the demo runs
tests/              pytest suite; tests/fixtures/unseen_corpus is a third domain used only in tests
scripts/            render_demo_docs.py (Markdown → PDF for the synthetic demo documents)
docs/               architecture.md, evaluation.md
BUILD_LOG.md        engineering decisions in build order
REQUIREMENTS_TRACEABILITY.md   requirement → code → tests
```

## Demo data

Both demo document sets are synthetic and fictional. The documents were written by an LLM (Claude, during
development) from the prompts in `demos/*/synthesis/PROMPTS.md`, then rendered to PDF. Each set has a planted
contradiction, an unsupported request in the brief and a missing-evidence gap, so there is something real for
the factory to find. The factory is not told about them. They are listed in the synthesis prompt files so
reviewers can check what ForgeAI found and what it missed.

## Known limitations

- **No held-out eval set.** Eval cases come from the same model family that builds the agent, and the optimizer
  improves against the same set, so post-optimization scores are optimistic. The report says so in every run.
- **Numeric-only hallucination check.** Unsupported claims are detected for numbers only. Wrong non-numeric
  statements show up only as missing key facts.
- **Small-model limits.** Intake topics, eval questions and prompt rewrites are only as good as the local model.
  The checks reject bad output but cannot create good output.
- **Not supported.** Scanned PDFs (no OCR), images and spreadsheets other than CSV are reported as skipped.
- **Speed.** A full run makes a few hundred model calls. On a laptop with a 7B model this takes tens of
  minutes. Results are cached, so re-runs are fast.
