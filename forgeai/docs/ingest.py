"""Load a document folder into `Document` objects.

Unsupported or unreadable files are reported, not silently skipped, so an unseen
folder with a scanned PDF produces a visible warning instead of a quiet gap.
"""

from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path

from ..models import Document

SUPPORTED = {".pdf": "pdf", ".md": "md", ".markdown": "md", ".txt": "txt", ".docx": "docx", ".csv": "csv"}


def load_folder(folder: str | Path) -> tuple[list[Document], list[str]]:
    """Return (documents, skipped-file messages). Files are read in sorted order for determinism."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"document folder not found: {folder}")
    docs: list[Document] = []
    skipped: list[str] = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if path.name.startswith("."):
            continue
        kind = SUPPORTED.get(path.suffix.lower())
        doc_id = path.relative_to(folder).as_posix()
        if kind is None:
            skipped.append(f"{doc_id}: unsupported file type")
            continue
        try:
            doc = load_file(path, doc_id, kind)
        except Exception as exc:  # a single corrupt file must not stop the run
            skipped.append(f"{doc_id}: could not be read ({exc.__class__.__name__}: {exc})")
            continue
        if not doc.text.strip():
            doc.warning = "no extractable text (scanned or empty file?)"
            skipped.append(f"{doc_id}: {doc.warning}")
            continue
        docs.append(doc)
    return docs, skipped


def load_file(path: Path, doc_id: str, kind: str) -> Document:
    if kind == "pdf":
        return _load_pdf(path, doc_id)
    if kind == "docx":
        return _load_docx(path, doc_id)
    if kind == "csv":
        return _load_csv(path, doc_id)
    return Document(doc_id=doc_id, kind=kind, text=path.read_text(errors="replace"))


def _load_pdf(path: Path, doc_id: str) -> Document:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    # Pages are separated with a form feed so chunking can keep page numbers.
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    return Document(doc_id=doc_id, kind="pdf", text="\f".join(pages), pages=len(pages))


def _load_docx(path: Path, doc_id: str) -> Document:
    import docx

    d = docx.Document(str(path))
    lines: list[str] = []
    for para in d.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        # Keep headings recognisable for the section-aware chunker.
        if para.style is not None and para.style.name.lower().startswith("heading"):
            text = f"# {text}"
        lines.append(text)
    for table in d.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text.strip() for cell in row.cells))
    return Document(doc_id=doc_id, kind="docx", text="\n\n".join(lines))


def _load_csv(path: Path, doc_id: str) -> Document:
    raw = path.read_text(errors="replace")
    rows = list(csv.reader(io.StringIO(raw)))
    header = [h.strip() for h in rows[0]] if rows else []
    return Document(doc_id=doc_id, kind="csv", text=raw, columns=header, n_rows=max(0, len(rows) - 1))


def fingerprint(folder: str | Path) -> str:
    """Hash of file names and contents; lets the runner detect that documents changed."""
    h = hashlib.sha256()
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file() and not path.name.startswith("."):
            h.update(path.relative_to(folder).as_posix().encode())
            h.update(path.read_bytes())
    return h.hexdigest()[:16]
