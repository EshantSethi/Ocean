"""Runtime settings, read from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = PROJECT_ROOT / "prompts"


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader: KEY=VALUE lines, no interpolation. Real env vars win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


@dataclass
class Settings:
    provider: str = "ollama"
    ollama_url: str = "http://localhost:11434"
    model: str = "qwen2.5:7b-instruct"
    judge_model: str = ""
    embed_model: str = "nomic-embed-text"
    openai_base_url: str = ""
    openai_api_key: str = ""
    timeout_s: float = 180.0
    target_score: float = 0.85
    max_iterations: int = 3
    max_llm_calls: int = 1500
    use_llm_judge: bool = True
    num_eval_cases: int = 24
    cache_dir: Path = field(default_factory=lambda: PROJECT_ROOT / ".cache")

    @property
    def effective_judge_model(self) -> str:
        return self.judge_model or self.model

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv(PROJECT_ROOT / ".env")
        return cls(
            provider=_env("FORGEAI_PROVIDER", "ollama"),
            ollama_url=_env("FORGEAI_OLLAMA_URL", "http://localhost:11434"),
            model=_env("FORGEAI_MODEL", "qwen2.5:7b-instruct"),
            judge_model=_env("FORGEAI_JUDGE_MODEL", ""),
            embed_model=_env("FORGEAI_EMBED_MODEL", "nomic-embed-text"),
            openai_base_url=_env("FORGEAI_OPENAI_BASE_URL", ""),
            openai_api_key=_env("FORGEAI_OPENAI_API_KEY", ""),
            timeout_s=float(_env("FORGEAI_TIMEOUT_S", "180")),
            target_score=float(_env("FORGEAI_TARGET_SCORE", "0.85")),
            # The assignment caps the loop at three iterations; never allow more.
            max_iterations=min(3, int(_env("FORGEAI_MAX_ITERATIONS", "3"))),
            max_llm_calls=int(_env("FORGEAI_MAX_LLM_CALLS", "1500")),
            use_llm_judge=_env("FORGEAI_USE_LLM_JUDGE", "1") not in ("0", "false", "no"),
            num_eval_cases=max(20, int(_env("FORGEAI_NUM_EVAL_CASES", "24"))),
        )
