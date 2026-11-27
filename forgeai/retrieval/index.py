"""Hybrid retrieval: BM25 keyword scores blended with embedding cosine similarity.

Both scores are min-max normalised per query before blending, so `bm25_weight`
is an interpretable knob the optimizer can turn. Without embeddings the index
degrades to BM25 only and says so via `self.mode`.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..models import Chunk, RetrievalConfig
from ..textutil import tokenize
from .bm25 import BM25


@dataclass
class Hit:
    chunk: Chunk
    score: float
    keyword: float
    semantic: float | None


def _index_text(chunk: Chunk) -> str:
    # File name and section headings carry useful keywords ("leave_policy.pdf", "Sick leave").
    name = chunk.doc_id.rsplit(".", 1)[0].replace("_", " ").replace("-", " ")
    return f"{name} {chunk.section or ''} {chunk.text}"


def _minmax(values: np.ndarray) -> np.ndarray:
    lo, hi = float(values.min()), float(values.max())
    if hi - lo < 1e-9:
        return np.zeros_like(values) if hi <= 0 else np.ones_like(values)
    return (values - lo) / (hi - lo)


class EmbeddingCache:
    """Embeddings keyed by (model, text) hash so re-indexing the same corpus is free."""

    def __init__(self, directory: Path | None):
        self.path = directory / "embeddings.json" if directory else None
        self.data: dict[str, list[float]] = {}
        if self.path and self.path.exists():
            try:
                self.data = json.loads(self.path.read_text())
            except json.JSONDecodeError:
                self.data = {}

    @staticmethod
    def key(model: str, text: str) -> str:
        return hashlib.sha256(f"{model}\n{text}".encode()).hexdigest()[:24]

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data))


class HybridIndex:
    def __init__(self, chunks: list[Chunk], llm=None, use_embeddings: bool = True):
        self.chunks = chunks
        self.by_id = {c.chunk_id: c for c in chunks}
        self.bm25 = BM25([tokenize(_index_text(c)) for c in chunks])
        self.llm = llm
        self.vectors: np.ndarray | None = None
        self._emb_cache = None
        if use_embeddings and llm is not None and chunks:
            self.vectors = self._embed([_index_text(c) for c in chunks])
        self.mode = "hybrid" if self.vectors is not None else "bm25"

    def _embed(self, texts: list[str]) -> np.ndarray | None:
        model = self.llm.settings.embed_model
        if self._emb_cache is None:
            self._emb_cache = EmbeddingCache(None if self.llm.is_mock else self.llm.settings.cache_dir)
        cache = self._emb_cache
        missing = [t for t in texts if EmbeddingCache.key(model, t) not in cache.data]
        if missing:
            vectors = self.llm.embed(missing)
            if vectors is None or len(vectors) != len(missing):
                return None
            for text, vec in zip(missing, vectors):
                cache.data[EmbeddingCache.key(model, text)] = vec
            if len(missing) > 1:  # don't rewrite the cache file for every single query
                cache.save()
        matrix = np.array([cache.data[EmbeddingCache.key(model, t)] for t in texts], dtype=float)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.where(norms == 0, 1, norms)

    def search(self, query: str, config: RetrievalConfig, doc_filter: set[str] | None = None) -> list[Hit]:
        if not self.chunks:
            return []
        keyword = np.array(self.bm25.scores(tokenize(query)), dtype=float)
        kw_norm = _minmax(keyword)
        semantic = None
        weight = config.bm25_weight
        if self.vectors is not None and config.use_embeddings:
            qvec = self._embed([query])
            if qvec is not None:
                semantic = self.vectors @ qvec[0]
        if semantic is None:
            combined = kw_norm
        else:
            combined = weight * kw_norm + (1 - weight) * _minmax(semantic)
        # In BM25-only mode a chunk without a single matching term is never relevant.
        order = np.argsort(-combined)
        hits: list[Hit] = []
        for i in order:
            chunk = self.chunks[i]
            if doc_filter and chunk.doc_id not in doc_filter:
                continue
            if combined[i] < config.min_score or (keyword[i] <= 0 and semantic is None):
                continue
            hits.append(Hit(chunk, float(combined[i]), float(keyword[i]),
                            None if semantic is None else float(semantic[i])))
            if len(hits) >= config.top_k:
                break
        return hits
