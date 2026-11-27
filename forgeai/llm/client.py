"""The single entry point the pipeline uses to talk to a model.

Responsibilities: load prompt templates from prompts/, call the provider,
extract and validate JSON against a pydantic schema (one repair retry),
cache results, enforce the call budget and log every call.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..config import PROMPTS_DIR, Settings
import time

from .base import BudgetExceeded, LLMError, Provider, TransientLLMError
from .cache import DiskCache

T = TypeVar("T", bound=BaseModel)

TRANSIENT_RETRIES = 2
RETRY_BACKOFF_S = 5.0
_SECTION_RE = re.compile(r"^---(system|user)---\s*$", re.MULTILINE)
_VAR_RE = re.compile(r"\{\{(\w+)\}\}")


@dataclass
class Prompt:
    name: str
    system: str
    user: str
    sha256: str


def load_prompt(name: str, prompts_dir: Path = PROMPTS_DIR) -> Prompt:
    path = prompts_dir / f"{name}.md"
    raw = path.read_text()
    parts = _SECTION_RE.split(raw)
    # split() yields [preamble, "system", body, "user", body]
    sections = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    if "system" not in sections or "user" not in sections:
        raise ValueError(f"prompt {name} must contain ---system--- and ---user--- sections")
    return Prompt(name, sections["system"], sections["user"], hashlib.sha256(raw.encode()).hexdigest())


def render(template: str, variables: dict) -> str:
    def sub(match: re.Match) -> str:
        key = match.group(1)
        if key not in variables:
            raise KeyError(f"prompt variable '{key}' was not provided")
        value = variables[key]
        if isinstance(value, str):
            return value
        if isinstance(value, BaseModel):
            return value.model_dump_json(indent=1)
        return json.dumps(value, indent=1, ensure_ascii=False, default=str)

    return _VAR_RE.sub(sub, template)


def extract_json(text: str) -> dict:
    """Parse the first JSON object in a completion, tolerating code fences and chatter."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        value = json.loads(text[start : end + 1])
    if not isinstance(value, dict):
        raise json.JSONDecodeError("expected a JSON object", text, 0)
    return value


@dataclass
class CallRecord:
    prompt: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    cached: bool
    ok: bool
    error: str = ""


class LLM:
    def __init__(self, provider: Provider, settings: Settings, use_cache: bool = True):
        self.provider = provider
        self.settings = settings
        self.cache = DiskCache(settings.cache_dir) if use_cache and not provider.is_mock else None
        self.calls: list[CallRecord] = []
        self.prompt_hashes: dict[str, str] = {}
        self.log_path: Path | None = None
        self.prompts_dir: Path = PROMPTS_DIR

    @property
    def is_mock(self) -> bool:
        return self.provider.is_mock

    @property
    def model_name(self) -> str:
        return "none (mock)" if self.is_mock else self.settings.model

    def label(self, model: str | None = None) -> str:
        return f"{self.provider.name}:{model or self.settings.model}"

    # ------------------------------------------------------------------ public API

    def json(
        self,
        prompt_name: str,
        schema: type[T],
        *,
        model: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1500,
        **variables,
    ) -> T:
        """Run a prompt and return a validated instance of `schema`.

        Raises LLMError if the output is still invalid after one repair attempt.
        """
        prompt = load_prompt(prompt_name, self.prompts_dir)
        self.prompt_hashes[prompt_name] = prompt.sha256
        system, user = render(prompt.system, variables), render(prompt.user, variables)
        json_schema = schema.model_json_schema()
        model = model or self.settings.model

        text = self._complete(prompt_name, system, user, model, json_schema, temperature, max_tokens, variables)
        try:
            return schema.model_validate(extract_json(text))
        except (json.JSONDecodeError, ValidationError) as first_error:
            error = _short_error(first_error)

        repair_user = (
            f"{user}\n\nYour previous reply was not valid: {error}\n"
            f"Previous reply:\n{text[:1500]}\n\n"
            "Reply again with ONLY a JSON object that matches the required fields."
        )
        text = self._complete(
            prompt_name + ":repair", system, repair_user, model, json_schema, temperature, max_tokens, variables,
            responder_name=prompt_name,
        )
        try:
            return schema.model_validate(extract_json(text))
        except (json.JSONDecodeError, ValidationError) as exc:
            self.calls[-1].ok = False
            self.calls[-1].error = _short_error(exc)
            raise LLMError(f"{prompt_name}: invalid output after repair: {_short_error(exc)}") from exc

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        return self.provider.embed(texts, self.settings.embed_model)

    def stats(self) -> dict:
        live = [c for c in self.calls if not c.cached]
        return {
            "provider": self.provider.name,
            "model": self.model_name,
            "calls": len(self.calls),
            "cached_calls": len(self.calls) - len(live),
            "failed_calls": sum(1 for c in self.calls if not c.ok),
            "prompt_tokens": sum(c.prompt_tokens for c in live),
            "completion_tokens": sum(c.completion_tokens for c in live),
            "latency_s": round(sum(c.latency_s for c in live), 1),
        }

    # ------------------------------------------------------------------ internals

    def _complete(
        self, prompt_name, system, user, model, json_schema, temperature, max_tokens, variables, responder_name=None
    ) -> str:
        if len(self.calls) >= self.settings.max_llm_calls:
            raise BudgetExceeded(f"LLM call budget of {self.settings.max_llm_calls} exhausted")

        key = None
        if self.cache is not None:
            key = DiskCache.key(
                provider=self.provider.name, model=model, system=system, user=user,
                schema=json_schema, temperature=temperature, max_tokens=max_tokens,
            )
            hit = self.cache.get(key)
            if hit is not None:
                self._record(CallRecord(prompt_name, model, 0, 0, 0.0, cached=True, ok=True))
                return hit["text"]

        try:
            result = None
            for attempt in range(TRANSIENT_RETRIES + 1):
                try:
                    result = self.provider.complete(
                        system=system, user=user, model=model, json_schema=json_schema, temperature=temperature,
                        max_tokens=max_tokens, prompt_name=responder_name or prompt_name, variables=variables,
                    )
                    break
                except TransientLLMError:
                    # A busy or restarting local server is not a model failure: wait and try again.
                    if attempt == TRANSIENT_RETRIES:
                        raise
                    time.sleep(RETRY_BACKOFF_S * (attempt + 1))
        except LLMError as exc:
            self._record(CallRecord(prompt_name, model, 0, 0, 0.0, cached=False, ok=False, error=str(exc)))
            raise
        self._record(
            CallRecord(prompt_name, model, result.prompt_tokens, result.completion_tokens,
                       round(result.latency_s, 2), cached=False, ok=True)
        )
        if key is not None:
            self.cache.put(key, {"text": result.text})
        return result.text

    def _record(self, record: CallRecord) -> None:
        self.calls.append(record)
        if self.log_path is not None:
            with self.log_path.open("a") as fh:
                fh.write(json.dumps(asdict(record)) + "\n")


def _short_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5])
    return str(exc)[:300]


def make_llm(settings: Settings, provider_name: str | None = None) -> LLM:
    from .mock import MockProvider
    from .ollama import OllamaProvider
    from .openai_compat import OpenAICompatProvider

    name = provider_name or settings.provider
    if name == "ollama":
        provider = OllamaProvider(settings.ollama_url, settings.timeout_s)
    elif name == "openai_compat":
        provider = OpenAICompatProvider(settings.openai_base_url, settings.openai_api_key, settings.timeout_s)
    elif name == "mock":
        provider = MockProvider()
    else:
        raise ValueError(f"unknown provider '{name}' (expected ollama | openai_compat | mock)")
    return LLM(provider, settings)
