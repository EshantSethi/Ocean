# Build log

Engineering decisions and completed milestones, newest at the bottom.

## 2026-11-27 — M0: project setup

- Python 3.12 venv via `uv`. The system Python is 3.14, which is too new for dependable wheels for numpy/streamlit.
- Dependencies kept to seven: pydantic, httpx, pypdf, python-docx, numpy, streamlit, plus pytest/fpdf2 for dev.
  No LangChain/LlamaIndex or vector DB: the corpora are small and every retrieval/LLM step should be readable and defensible.
- `Safari.pdf` (the assignment) is git-ignored because it asks not to be shared.
- Target local model: `qwen2.5:7b-instruct` on Ollama (16 GB M4), `nomic-embed-text` for embeddings.
