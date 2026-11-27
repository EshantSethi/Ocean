"""Provider interface. Providers only move text; validation lives in llm.client."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class LLMError(RuntimeError):
    """The model could not be reached or did not produce usable output."""


class TransientLLMError(LLMError):
    """Timeout or connection problem: worth retrying (e.g. the local server was busy)."""


class BudgetExceeded(LLMError):
    """The per-run call budget is used up."""


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0


class Provider(Protocol):
    name: str
    is_mock: bool

    def complete(
        self,
        *,
        system: str,
        user: str,
        model: str,
        json_schema: dict | None,
        temperature: float,
        max_tokens: int,
        prompt_name: str,
        variables: dict,
    ) -> LLMResult:
        """Return the raw completion. `prompt_name`/`variables` are only used by the mock."""
        ...

    def embed(self, texts: list[str], model: str) -> list[list[float]] | None:
        """Return one vector per text, or None if embeddings are unavailable."""
        ...

    def available(self) -> tuple[bool, str]:
        """Cheap health check: (ok, human readable detail)."""
        ...
