"""Deterministic mock provider for tests and offline UI walkthroughs.

It does NOT call a model. Each prompt name maps to a small heuristic responder
(see mock_responders.py) that returns schema-valid JSON derived from the prompt
variables. Everything produced in this mode is labelled "mock" in the artifacts
and the report, so it can never be mistaken for real model output.
"""

from __future__ import annotations

import json
from typing import Callable

from .base import LLMError, LLMResult

Responder = Callable[[dict], dict | str]


class MockProvider:
    name = "mock"
    is_mock = True

    def __init__(self, responders: dict[str, Responder] | None = None):
        if responders is None:
            from .mock_responders import DEFAULT_RESPONDERS

            responders = DEFAULT_RESPONDERS
        self.responders = dict(responders)
        self.calls: list[str] = []

    def complete(self, *, system, user, model, json_schema, temperature, max_tokens, prompt_name, variables):
        self.calls.append(prompt_name)
        responder = self.responders.get(prompt_name)
        if responder is None:
            raise LLMError(f"mock provider has no responder for prompt '{prompt_name}'")
        out = responder(variables)
        text = out if isinstance(out, str) else json.dumps(out)
        return LLMResult(text=text)

    def embed(self, texts: list[str], model: str) -> list[list[float]] | None:
        return None  # retrieval runs BM25-only in mock mode

    def available(self) -> tuple[bool, str]:
        return True, "deterministic mock (no model)"
