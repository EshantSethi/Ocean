"""Ollama provider (local models over its REST API)."""

from __future__ import annotations

import time

import httpx

from .base import LLMError, LLMResult, TransientLLMError


class OllamaProvider:
    name = "ollama"
    is_mock = False

    def __init__(self, base_url: str, timeout_s: float = 180.0, num_ctx: int = 8192):
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        # Ollama's default context (2048) silently truncates our longer prompts.
        self.num_ctx = num_ctx
        self._embed_ok: bool | None = None

    def complete(self, *, system, user, model, json_schema, temperature, max_tokens, prompt_name, variables):
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": self.num_ctx},
        }
        if json_schema is not None:
            payload["format"] = json_schema
        start = time.monotonic()
        try:
            resp = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_s)
            if resp.status_code >= 400 and json_schema is not None:
                # Older Ollama builds reject schema objects; plain JSON mode still helps.
                payload["format"] = "json"
                resp = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout_s)
            resp.raise_for_status()
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise TransientLLMError(f"Ollama request failed ({model}): {exc!r}") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed ({model}): {exc}") from exc
        data = resp.json()
        return LLMResult(
            text=data.get("message", {}).get("content", ""),
            prompt_tokens=data.get("prompt_eval_count", 0) or 0,
            completion_tokens=data.get("eval_count", 0) or 0,
            latency_s=time.monotonic() - start,
        )

    def embed(self, texts: list[str], model: str) -> list[list[float]] | None:
        if self._embed_ok is False or not texts:
            return None
        try:
            vectors: list[list[float]] = []
            for i in range(0, len(texts), 32):
                resp = httpx.post(
                    f"{self.base_url}/api/embed",
                    json={"model": model, "input": texts[i : i + 32]},
                    timeout=self.timeout_s,
                )
                resp.raise_for_status()
                vectors.extend(resp.json()["embeddings"])
            self._embed_ok = True
            return vectors
        except (httpx.HTTPError, KeyError):
            # Missing embedding model is not fatal: retrieval falls back to BM25.
            self._embed_ok = False
            return None

    def available(self) -> tuple[bool, str]:
        try:
            resp = httpx.get(f"{self.base_url}/api/tags", timeout=5)
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            return True, "models: " + ", ".join(models)
        except httpx.HTTPError as exc:
            return False, f"Ollama not reachable at {self.base_url}: {exc}"
