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
