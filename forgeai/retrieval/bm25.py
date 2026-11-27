"""Okapi BM25 over pre-tokenised documents (small corpora, so plain Python is enough)."""

from __future__ import annotations

import math
from collections import Counter


class BM25:
    def __init__(self, corpus: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.doc_freqs = [Counter(doc) for doc in corpus]
        self.doc_lens = [len(doc) for doc in corpus]
        self.avg_len = (sum(self.doc_lens) / len(corpus)) if corpus else 0.0
        df: Counter = Counter()
        for doc in corpus:
            df.update(set(doc))
        n = len(corpus)
        # The "+1" variant keeps idf positive for terms present in most documents.
        self.idf = {term: math.log(1 + (n - f + 0.5) / (f + 0.5)) for term, f in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for freqs, length in zip(self.doc_freqs, self.doc_lens):
            score = 0.0
            norm = self.k1 * (1 - self.b + self.b * length / (self.avg_len or 1))
            for term in query:
                tf = freqs.get(term)
                if tf:
                    score += self.idf[term] * tf * (self.k1 + 1) / (tf + norm)
            out.append(score)
        return out
