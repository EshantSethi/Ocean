"""A loaded, chunked and indexed document folder."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .docs.chunking import chunk_documents
from .docs.ingest import fingerprint, load_folder
from .models import Chunk, ChunkingConfig, Document, RetrievalConfig
from .retrieval.index import HybridIndex, Hit


@dataclass
class Corpus:
    folder: Path
    docs: list[Document]
    skipped: list[str]
    chunks: list[Chunk]
    index: HybridIndex
    fingerprint: str
    chunking: ChunkingConfig = field(default_factory=ChunkingConfig)

    @classmethod
    def build(cls, folder: str | Path, chunking: ChunkingConfig | None = None, llm=None,
              use_embeddings: bool = True) -> "Corpus":
        folder = Path(folder).resolve()
        chunking = chunking or ChunkingConfig()
        docs, skipped = load_folder(folder)
        if not docs:
            raise ValueError(f"no readable documents in {folder}: {skipped or 'folder is empty'}")
        chunks = chunk_documents(docs, chunking)
        index = HybridIndex(chunks, llm, use_embeddings=use_embeddings)
        return cls(folder, docs, skipped, chunks, index, fingerprint(folder), chunking)

    def rechunk(self, chunking: ChunkingConfig, llm=None, use_embeddings: bool = True) -> "Corpus":
        chunks = chunk_documents(self.docs, chunking)
        return Corpus(self.folder, self.docs, self.skipped, chunks,
                      HybridIndex(chunks, llm, use_embeddings=use_embeddings), self.fingerprint, chunking)

    def chunk(self, chunk_id: str) -> Chunk | None:
        return self.index.by_id.get(chunk_id)

    def search(self, query: str, config: RetrievalConfig, doc_filter: set[str] | None = None) -> list[Hit]:
        return self.index.search(query, config, doc_filter)

    @property
    def doc_ids(self) -> list[str]:
        return [d.doc_id for d in self.docs]

    @property
    def csv_docs(self) -> list[Document]:
        return [d for d in self.docs if d.kind == "csv"]

    def inventory(self, preview_chars: int = 400) -> list[dict]:
        """Compact per-document summary for prompts: never the full text."""
        out = []
        for doc in self.docs:
            sections = []
            for c in self.chunks:
                if c.doc_id == doc.doc_id and c.section and c.section not in sections and c.section != "row":
                    sections.append(c.section)
            entry = {"doc_id": doc.doc_id, "type": doc.kind, "characters": len(doc.text)}
            if doc.kind == "csv":
                entry |= {"columns": doc.columns, "rows": doc.n_rows,
                          "sample_rows": doc.text.splitlines()[1:4]}
            else:
                entry |= {"pages": doc.pages, "sections": sections[:25],
                          "opening_text": " ".join(doc.text[:preview_chars].split())}
            out.append(entry)
        return out
