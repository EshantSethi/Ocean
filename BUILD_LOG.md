# Build log

Engineering decisions and completed milestones, newest at the bottom.

## 2026-11-27 — M0: project setup

- Python 3.12 venv via `uv`. The system Python is 3.14, which is too new for dependable wheels for numpy/streamlit.
- Dependencies kept to seven: pydantic, httpx, pypdf, python-docx, numpy, streamlit, plus pytest/fpdf2 for dev.
  No LangChain/LlamaIndex or vector DB: the corpora are small and every retrieval/LLM step should be readable and defensible.
- `Safari.pdf` (the assignment) is git-ignored because it asks not to be shared.
- Target local model: `qwen2.5:7b-instruct` on Ollama (16 GB M4), `nomic-embed-text` for embeddings.

## 2026-11-27 — M1–M3: foundations, documents, tools

- LLM access goes through one client (`forgeai/llm/client.py`): prompt files with `---system---`/`---user---`
  sections, pydantic validation, one repair retry, disk cache, per-run call budget, call log.
- The mock provider is heuristic and labelled everywhere (`provider: mock`, model `none (mock)`, report banner).
- Retrieval is in-house BM25 plus optional Ollama embeddings, min-max normalised and blended by `bm25_weight`
  so the optimizer has an interpretable knob. CSV rows are chunks, so `file.csv#12` is a citable row.
- Tools validate input with pydantic and return errors as results. The calculator walks a whitelisted AST.

## 2026-11-27 — M4: demo corpora

- Documents synthesized in-session from committed prompts (`demos/*/synthesis/PROMPTS.md`), rendered to PDF.
- Planted on purpose: one contradiction and one unsupported brief request per demo, plus one missing-evidence gap.

## 2026-11-27 — M5–M7: intake, groundability, generator, runner, evals, judge

- Intake answers come from the terminal, from "requester notes" (matched to questions by word overlap), or are
  recorded as explicit assumptions (unattended mode). Matching notes by order would mismatch Q/A pairs.
- Groundability: a "supported" verdict needs a quote that verifies against the cited chunk, else it is downgraded.
- Tool gating: tools attach only when requirement text triggers them or (for CSV lookup) when a required topic was
  verified against CSV rows. Keyword-only gating missed "hotel list" during testing.
- Eval cases are validated against their source chunk; refusal cases are re-checked with the groundability guard;
  conflict facts must contain the conflicting numbers.
- Judge: deterministic first; LLM judge only for unmatched facts, one fact at a time, verified quote required.

## 2026-11-27 — M8: diagnosis, optimizer, report, pipeline, CLI

- Failure classification is a deterministic decision tree (documented in `diagnose.py`), so each category has a
  stated reason. The causes in the iteration log are these diagnoses, not model prose.
- Each iteration applies at most two changes (top two failure categories), never the same fix twice.
- A candidate version is kept only if it strictly improves pass rate (then mean score); otherwise it is reverted.
  Any case that newly fails is flagged as a regression, even when the overall score improves.
- Prompt rewrites are rejected if they introduce new numbers or restate a test question (overfitting guard).
- Bug found by tests: lists of models were being serialised as strings in the run artifacts. Fixed.

## 2026-11-27 — Real-model smoke tests (qwen2.5:7b-instruct) and fixes

Measured about 15–22 s per model call on an M4 / 16 GB machine; zero JSON-validation failures in 46 calls.
Problems found on real output and fixed before the demo runs:
- Intake asked about document facts and used invented facts as default assumptions ("apply 14 days in
  advance"; the policy says 7). The prompt now restricts questions to requester decisions, and code drops any
  question whose assumption states a number.
- The generated prompt told the agent to "use the most recent document" on conflicts. Stating both values with
  both sources is now a factory baseline rule.
- Capabilities (weather, totals, date estimates) were judged against the documents and pushed to must-refuse
  while the matching tool was attached. Topics served by a registered tool are now recorded as tool
  capabilities. Matching is strict, so "convert to INR" is not treated as a calculator job.
- The 7B agent never called tools even when told to in the system prompt. A per-turn decision step in the user
  message, plus one example tool call, fixed it: calculator and datetime are now used where needed, and no tool
  is used for plain document questions.

## 2026-11-27 — Findings from the first full real-model runs

- Judge bug: numbered-list markers ("1.", "2.") were counted as unsupported numbers. Fixed.
- Eval-case defects found by reading every failure by hand:
  - questions generated from a CSV row did not name the row, so several rows answered them. The prompt now
    requires the identifier.
  - refusal cases that the documents partly answer slipped through. Only fully unsupported cases are now
    accepted.
  - the groundability model missed rules stated for a whole group ("acids …" covers nitric acid). The prompt now
    says group rules cover their members, using a neutral example so it is not tuned to any corpus.
  - the model merged both conflicting values into one key fact, losing the planted HR conflict case. Conflict
    facts are now derived from the verified quotes when the model's facts fail validation.
- Hedged answers ("X is not specified. However, …") were misjudged in both directions. Now: short pure
  not-covered answers are refusals; anything that continues goes to a quote-verified LLM check.
- All three demos reached the 85% default target on v0, so no iterations would have been committed. Decision
  (with the requester): demo runs use `--target 0.95` so the loop is exercised and logged. The default for
  unseen briefs stays 0.85.
- The lab-safety test corpus informed the fixes above, so it is no longer a blind test. A fresh corpus
  (`tests/fixtures/blind_corpus`) was added and run exactly once with the final code.

## 2026-11-27 — Final runs and the last fixes

- The optimizer now escalates a failing pattern to the next prompt section (e.g. refusal → scope) instead of
  stopping after one attempt. Still one change per attempt, and a change is never repeated.
- Should-refuse eval candidates get a direct answerability check ("quote the excerpt that answers this"). Only a
  verified quote removes a candidate.
- Model-server timeouts are retried (a busy local server is not a model failure). The default timeout is 300 s.
  The git commit is recorded in `run_meta.json`.
- The spares run lost its calculator and weather tools because intake listed them as topics but not as
  capabilities. Topics whose own wording names a tool capability now keep the tool, but only when the documents
  don't support them.
- Judge: refusal phrases only count in the answer's opening sentence. A correct warranty answer quoting "does
  not cover labour" had been scored as a refusal.
- Final runs (commit ddcaa39): HR 83%, spares 79% (both with target 95%, not reached), lab safety 87%, blind
  sports centre 85%. Every remaining failure was reviewed by hand: 8 real agent errors, 3 eval-case errors
  (README "Results").
- Left unfixed on purpose and documented: calculator over-attachment on the blind corpus ("price" trigger), false
  supplier-terms contradiction and missed lead-time conflict in spares, INR exchange-rate fabrication by the
  agent.
