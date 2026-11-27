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

**Demo video (3.5 min):** https://drive.google.com/file/d/1AJ9BUpmmQWVuDK0YJvB4b4c9PQlU7rIA/view?usp=sharing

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

## Example agent definition (abridged, from `runs/hr_policy/agent_final.json`)

```json
{
  "schema_version": "1.0",
  "name": "hrpolicyassistant",
  "audience": "Shore staff at the Mumbai office of Harbourline Shipping Services Pvt. Ltd.",
  "allowed_topics": ["leave entitlements and application process", "attendance and working hours",
                     "work from home policy", "2026 holiday calendar",
                     "workplace conduct rules (gifts, dress code, harassment complaints)"],
  "disallowed_topics": ["salary structure (not covered by the provided documents)",
                        "payroll deductions (not covered by the provided documents)", "..."],
  "prompt": {"role": "...", "scope": "...",
             "grounding": "Use only the document excerpts and tool results provided with the question. ...",
             "refusal": "...", "citation": "...", "format": "..."},
  "corpus": {"path": "demos/hr_policy/docs", "fingerprint": "...", "files": ["leave_policy.pdf", "..."]},
  "chunking": {"size": 550, "overlap": 91},
  "retrieval": {"top_k": 6, "bm25_weight": 0.5, "min_score": 0.0, "use_embeddings": true},
  "tools": [{"name": "datetime", "justification": "...", "requirement": "..."}],
  "output_contract": {"fields": {"answer": "...", "citations": "...", "refused": "...", "refusal_reason": "..."},
                      "citation_format": "<doc_id>#<chunk number>", "max_words": 180},
  "known_conflicts": ["On \"leave entitlements and application process\": employee_handbook.pdf says \"... 10 days of casual leave ...\" but leave_policy.pdf says \"Employees receive 8 days of casual leave per calendar year ...\"."],
  "provenance": {"factory_version": "0.1.0", "provider": "ollama", "model": "qwen2.5:7b-instruct", "version": 1, "parent_version": 0}
}
```

## Tests

```bash
pytest                 # 115 offline tests (mock provider, no network, a few seconds)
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
- end-to-end runs (mock) on both demos and on an unseen corpus
- a check that the factory code contains no demo-specific strings
- a headless test of the Streamlit UI

## Results of the committed runs

All four runs used `qwen2.5:7b-instruct` (generation, agent and judge) and `nomic-embed-text` on a 16 GB Apple
M4, with factory commit `ddcaa39` (recorded in each `run_meta.json`). The two demos ran with requester notes and
`--target 0.95`, so the optimizer has something to do. The other two ran unattended (`build` with no answers,
default target 0.85), the way the review run will.

| Run | Brief / documents | Final pass rate | Iterations | Tools attached | Flagged unsupported |
|---|---|---|---|---|---|
| [`runs/hr_policy`](runs/hr_policy/report.md) | HR assistant, 4 PDFs | **83%** (20/24), target 95% not reached | v1 kept (better mean score); v2 broke a passing case → regression logged, reverted; iteration 3 had no untried fix | datetime | salary structure, payroll deductions |
| [`runs/ship_spares`](runs/ship_spares/report.md) | procurement assistant, CSV catalogue + 3 PDFs | **79%** (19/24), target 95% not reached | 2 prompt changes tried, both reverted (no improvement); then no untried fix | csv_lookup, calculator, datetime, weather | live market prices, INR conversion |
| [`runs/unseen_lab_safety`](runs/unseen_lab_safety/report.md) | lab-safety assistant, MD + TXT + CSV | **87%** (20/23) | none needed (target 85% reached at v0) | csv_lookup | grading criteria for lab reports |
| [`runs/blind_sports_centre`](runs/blind_sports_centre/report.md) | sports-centre front desk, MD + TXT + CSV | **85%** (17/20) | none needed | csv_lookup, calculator | personalised training and diet plans |

**Planted traps** (listed in `demos/*/synthesis/PROMPTS.md`):

- **HR:** found the 8-vs-10 casual-leave contradiction and turned it into an eval case. Flagged salary/payroll as
  unsupported. Didn't flag the missing overtime rate separately (overtime as a topic is covered).
- **Spares:** flagged live prices and INR conversion as unsupported. **Missed** the planted lead-time conflict
  (catalogue 21 days vs Nordic terms 10 days). Instead it reported a **false contradiction** between Oceanic's
  30-day and Nordic's 45-day payment terms, which are simply two suppliers with different terms.

**Every remaining failure reviewed by hand** (11 in total; the reports list each one with the automatic diagnosis):

| Run | Real agent errors | Eval-case errors (agent was right) |
|---|---|---|
| HR | reports only one of the two conflicting leave values; infers "no WFH on weekends"; invents a core-hours leave procedure | Eid date is in the holiday list |
| Spares | **invents an INR exchange rate** (two cases, once via the calculator); invents a justification procedure | catalogue does answer "parts in stock for an engine" and "lead time of an assembly" |
| Lab safety | infers a phone ban; invents a waste-classification step | the acid storage rule covers nitric acid |
| Blind | assumes normal New Year opening hours; inverts the 14-day annual refund rule; allows a late freeze request | — |

So 8 of the 11 failures are real agent errors, and 3 are eval cases that the answerability check (a 7B model)
failed to reject. The pass rates above are the automatic ones; nothing was adjusted by hand.

**What this shows about the factory:**

- **Strengths:**
  - groundability and refusal of unsupported topics work on unseen briefs
  - tool gating is right for HR, lab and spares
  - eval validation rejected 19 bad candidate cases across the runs
  - the optimizer logs and reverts its own regressions
- **Weaknesses:**
  - the optimizer's prompt rewrites by a 7B model rarely fix the failures that remain
  - the blind run attached a calculator nobody asked for (the trigger word "price" is too broad; left unfixed
    because it was found on the blind corpus)
  - the agent fabricates exchange rates when a calculator is available
  - conflict detection is unreliable on tables

**Cost:** about 15–22 s per model call on this machine, 70–150 calls per run (see each `llm_calls.jsonl`). A full
run takes about 20–40 minutes. The committed runs were replayed from the response cache on the final commit,
which is why their reports show the cached-call count. The cached responses come from the earlier live runs with
identical prompts.

**History of the test corpora:**

- `tests/fixtures/unseen_corpus` (lab safety) was used during development to find generic weaknesses (see
  `BUILD_LOG.md`), so it is not a blind test.
- `tests/fixtures/blind_corpus` (sports centre) was added once the factory was otherwise final. One earlier run
  of it was stopped before any results were read. Its first complete run (commit `a6a70e2`, 17/20) was then
  reviewed. The two code changes made after that review came from failures in the spares run, not this corpus.
  Its calculator finding was deliberately left unfixed. Replayed on the final commit, it gives the same 17/20.

## Repository layout

```
forgeai/            the factory (see docs/architecture.md)
prompts/            every prompt the factory uses, one file each
app/                Streamlit UI
demos/              two demo briefs, document sets, requester notes and synthesis prompts
runs/               committed artifacts: two demos, the lab-safety corpus, the blind sports-centre corpus
tests/              pytest suite; fixtures/unseen_corpus (lab safety) and fixtures/blind_corpus (sports centre)
scripts/            render_demo_docs.py (Markdown → PDF for the synthetic demo documents)
docs/               architecture.md, evaluation.md
BUILD_LOG.md        engineering decisions in build order
REQUIREMENTS_TRACEABILITY.md   requirement → code → tests
```

## Demo data

Both demo document sets are synthetic and fictional. The documents were written by an LLM from the prompts in `demos/*/synthesis/PROMPTS.md`, then rendered to PDF. Each set has a planted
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
- **Speed.** A full run makes 70–150 model calls. With a 7B model on a laptop this takes 20–40 minutes.
  Results are cached, so re-runs are fast. To run several builds at once, start Ollama with
  `OLLAMA_NUM_PARALLEL=3`.
- **Optimizer impact.** With a 7B model rewriting prompt sections, iterations often don't improve the score. The
  loop then reverts the change and stops, as the demo logs show.
