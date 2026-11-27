"""Small text helpers shared by retrieval, groundability, eval generation and judging."""

from __future__ import annotations

import re
import unicodedata

STOPWORDS = frozenset(
    """a an and are as at be been but by can could do does did for from had has have how i if in into is it its
    may me might must my no not of on or our shall should so such than that the their them then there these they
    this to under up was we were what when where which while who whom why will with would you your yours about
    any all also per more most other some""".split()
)

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-/.][a-z0-9]+)*")
_NUMBER_RE = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?%?")


def normalize(text: str) -> str:
    """Lowercase, unify unicode quotes/dashes, collapse whitespace."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", text).strip().lower()


def _loose(text: str) -> str:
    """normalize() plus punctuation removal: used for tolerant quote matching."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s%]", " ", normalize(text))).strip()


def tokenize(text: str, keep_stopwords: bool = False) -> list[str]:
    tokens = _TOKEN_RE.findall(normalize(text))
    return tokens if keep_stopwords else [t for t in tokens if t not in STOPWORDS]


def content_words(text: str) -> set[str]:
    return {t for t in tokenize(text) if len(t) > 2 or t.isdigit()}


def quote_in_text(quote: str, text: str, min_len: int = 12) -> bool:
    """True if `quote` really occurs in `text`, tolerating case, whitespace and punctuation.

    Quotes with "..." are checked piecewise (every piece must occur, in order).
    Very short quotes are rejected: they verify nothing.
    """
    pieces = [p for p in re.split(r"\.\.\.|…", quote) if p.strip()]
    if not pieces or len(_loose(quote)) < min_len:
        return False
    haystack = _loose(text)
    pos = 0
    for piece in pieces:
        needle = _loose(piece)
        if not needle:
            continue
        idx = haystack.find(needle, pos)
        if idx == -1:
            return False
        pos = idx + len(needle)
    return True


def numbers(text: str) -> set[str]:
    """Numbers as normalised strings: '1,200' -> '1200', '7.50' -> '7.5'."""
    out = set()
    for raw in _NUMBER_RE.findall(text):
        value = raw.replace(",", "").rstrip("%").lstrip("+")
        try:
            num = float(value)
        except ValueError:
            continue
        out.add(str(int(num)) if num == int(num) else str(num))
    return out


def overlap_ratio(needle: str, haystack: str) -> float:
    """Share of the needle's content words that occur in the haystack."""
    words = content_words(needle)
    if not words:
        return 0.0
    hay = content_words(haystack)
    return len(words & hay) / len(words)
