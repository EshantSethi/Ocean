"""Any OpenAI-compatible chat endpoint (LM Studio, vLLM, llama.cpp server, Groq, ...)."""

from __future__ import annotations

import time

import httpx

from .base import LLMError, LLMResult, TransientLLMError


class OpenAICompatProvider:
    name = "openai_compat"
    is_mock = False

    def __init__(self, base_url: str, api_key: str = "", timeout_s: float = 180.0):
        if not base_url:
            raise LLMError("FORGEAI_OPENAI_BASE_URL is not set")
        self.base_url = base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.timeout_s = timeout_s

    def complete(self, *, system, user, model, json_schema, temperature, max_tokens, prompt_name, variables):
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_schema is not None:
            payload["response_format"] = {"type": "json_object"}
        start = time.monotonic()
        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions", json=payload, headers=self.headers, timeout=self.timeout_s
            )
            resp.raise_for_status()
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise TransientLLMError(f"OpenAI-compatible request failed ({model}): {exc!r}") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"OpenAI-compatible request failed ({model}): {exc}") from exc
        data = resp.json()
        usage = data.get("usage") or {}
        return LLMResult(
            text=data["choices"][0]["message"]["content"] or "",
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            latency_s=time.monotonic() - start,
        )

    def embed(self, texts: list[str], model: str) -> list[list[float]] | None:
        try:
            resp = httpx.post(
                f"{self.base_url}/embeddings",
                json={"model": model, "input": texts},
                headers=self.headers,
                timeout=self.timeout_s,
            )
            resp.raise_for_status()
            return [item["embedding"] for item in resp.json()["data"]]
        except (httpx.HTTPError, KeyError):
            return None

    def available(self) -> tuple[bool, str]:
        try:
            resp = httpx.get(f"{self.base_url}/models", headers=self.headers, timeout=10)
            resp.raise_for_status()
            return True, "reachable"
        except httpx.HTTPError as exc:
            return False, f"endpoint not reachable: {exc}"
