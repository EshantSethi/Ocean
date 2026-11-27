"""Split documents into retrievable chunks.

Text documents are split on paragraph boundaries, packed up to `size` characters,
and keep the most recent heading as `section`. CSV files become one chunk per
row ("column: value; ..."), so a citation like `catalogue.csv#12` means row 12.
"""

from __future__ import annotations

import csv
import io
import re

from ..models import Chunk, ChunkingConfig, Document

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_NUMBERED_HEADING_RE = re.compile(r"^(\d+(\.\d+)*\.?|[A-Z]\.)\s+[A-Z][^.!?]{0,80}$")
MAX_CSV_ROWS = 5000


def chunk_documents(docs: list[Document], config: ChunkingConfig) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in docs:
        if doc.kind == "csv":
            chunks.extend(_chunk_csv(doc))
        else:
            chunks.extend(_chunk_text(doc, config))
    return chunks


def _is_heading(line: str) -> bool:
    if line.startswith("#"):
        return True
    if len(line) > 90 or line.endswith((".", ",", ";", ":")):
        return False
    return bool(_NUMBERED_HEADING_RE.match(line)) or (line.isupper() and len(line.split()) <= 10)


def _paragraphs(doc: Document):
    """Yield (page, section, paragraph) triples."""
    section = None
    for page_no, page in enumerate(doc.text.split("\f"), start=1):
        # PDFs often lack blank lines between paragraphs; treat headings as breaks too.
        block: list[str] = []
        for line in page.splitlines():
            line = line.strip()
            if not line:
                if block:
                    yield page_no, section, " ".join(block)
                    block = []
                continue
            if _is_heading(line):
                if block:
                    yield page_no, section, " ".join(block)
                    block = []
                section = line.lstrip("#").strip()
                continue
            block.append(line)
        if block:
            yield page_no, section, " ".join(block)


def _split_long(text: str, size: int) -> list[str]:
    if len(text) <= size:
        return [text]
    parts, current = [], ""
    for sentence in _SENTENCE_RE.split(text):
        if current and len(current) + len(sentence) + 1 > size:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    # A single sentence longer than `size` is hard-wrapped.
    return [p[i : i + size] for p in parts for i in range(0, len(p), size)]


def _tail(text: str, overlap: int) -> str:
    if overlap <= 0:
        return ""
    sentences = _SENTENCE_RE.split(text)
    tail = ""
    for sentence in reversed(sentences):
        if len(tail) + len(sentence) > overlap:
            break
        tail = f"{sentence} {tail}".strip()
    return tail


def _chunk_text(doc: Document, config: ChunkingConfig) -> list[Chunk]:
    chunks: list[Chunk] = []
    current, page, section = "", None, None

    def flush():
        nonlocal current
        if current.strip():
            chunks.append(
                Chunk(chunk_id=f"{doc.doc_id}#{len(chunks)}", doc_id=doc.doc_id, text=current.strip(),
                      page=page, section=section)
            )
        current = ""

    for page_no, para_section, para in _paragraphs(doc):
        for piece in _split_long(para, config.size):
            # Start a new chunk at section changes so a chunk never mixes two policies.
            if current and (para_section != section or len(current) + len(piece) + 1 > config.size):
                carry = _tail(current, config.overlap) if para_section == section else ""
                flush()
                current = carry
            if not current:
                page, section = page_no, para_section
            current = f"{current}\n{piece}".strip()
    flush()
    return chunks


def _chunk_csv(doc: Document) -> list[Chunk]:
    reader = csv.DictReader(io.StringIO(doc.text))
    chunks = []
    for i, row in enumerate(reader):
        if i >= MAX_CSV_ROWS:
            break
        text = "; ".join(f"{k.strip()}: {(v or '').strip()}" for k, v in row.items() if k)
        chunks.append(Chunk(chunk_id=f"{doc.doc_id}#{i + 1}", doc_id=doc.doc_id, text=text, section="row"))
    return chunks
