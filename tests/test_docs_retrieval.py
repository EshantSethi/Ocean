import docx
import pytest
from fpdf import FPDF

from forgeai.corpus import Corpus
from forgeai.docs.chunking import chunk_documents
from forgeai.docs.ingest import fingerprint, load_folder
from forgeai.models import ChunkingConfig, RetrievalConfig
from forgeai.retrieval.bm25 import BM25
from forgeai.textutil import numbers, quote_in_text, tokenize

from .conftest import FIXTURES

MINI = FIXTURES / "mini_corpus"


def _write_pdf(path, pages):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=11)
    for lines in pages:
        pdf.add_page()
        for line in lines:
            pdf.multi_cell(0, 6, line)
            pdf.ln(2)
    pdf.output(str(path))


def test_load_folder_reads_all_supported_types(tmp_path):
    _write_pdf(tmp_path / "rules.pdf", [["2. Overtime", "Overtime is paid at 1.5 times the hourly rate."],
                                         ["3. Night shifts", "Night shifts receive a 20% premium."]])
    d = docx.Document()
    d.add_heading("Dress code", level=1)
    d.add_paragraph("Safety shoes are mandatory in the warehouse.")
    d.save(tmp_path / "dress.docx")
    (tmp_path / "notes.txt").write_text("Plain notes.")
    (tmp_path / "image.png").write_bytes(b"\x89PNG")
    (tmp_path / "scan.pdf").write_bytes(b"")  # unreadable

    docs, skipped = load_folder(tmp_path)
    kinds = {d.doc_id: d.kind for d in docs}
    assert kinds == {"dress.docx": "docx", "notes.txt": "txt", "rules.pdf": "pdf"}
    assert any("image.png" in s for s in skipped) and any("scan.pdf" in s for s in skipped)

    rules = next(d for d in docs if d.doc_id == "rules.pdf")
    assert rules.pages == 2
    chunks = chunk_documents(docs, ChunkingConfig())
    night = next(c for c in chunks if "Night shifts receive" in c.text)
    assert night.page == 2 and night.section == "3. Night shifts"
    assert any(c.section == "Dress code" for c in chunks)


def test_csv_rows_become_citable_chunks():
    docs, _ = load_folder(MINI)
    csv_doc = next(d for d in docs if d.kind == "csv")
    assert csv_doc.columns == ["city", "hotel", "nightly_rate_eur", "approved"] and csv_doc.n_rows == 3
    chunks = [c for c in chunk_documents(docs, ChunkingConfig()) if c.doc_id == "hotels.csv"]
    assert chunks[1].chunk_id == "hotels.csv#2" and "hotel: Maas Hotel" in chunks[1].text


def test_text_chunks_respect_size_and_sections():
    docs, _ = load_folder(MINI)
    chunks = chunk_documents(docs, ChunkingConfig(size=200, overlap=0))
    md = [c for c in chunks if c.doc_id == "travel_policy.md"]
    assert all(len(c.text) <= 200 for c in md)
    assert {c.section for c in md} == {"1. Booking", "2. Allowances"}
    sec = [c for c in chunks if c.doc_id == "security.txt"]
    assert {c.section for c in sec} == {"LAPTOP SECURITY", "USB STORAGE"}


def test_bm25_ranks_relevant_document_first():
    corpus = [tokenize("meal allowance per day"), tokenize("laptop password rules"), tokenize("hotel rates")]
    scores = BM25(corpus).scores(tokenize("what is the daily meal allowance"))
    assert scores.index(max(scores)) == 0


def test_corpus_search_and_inventory():
    corpus = Corpus.build(MINI, llm=None)
    assert corpus.index.mode == "bm25"
    hits = corpus.search("meal allowance international trip", RetrievalConfig(top_k=3))
    assert hits and hits[0].chunk.doc_id == "travel_policy.md"
    assert corpus.search("hotel in Rotterdam", RetrievalConfig(top_k=1))[0].chunk.chunk_id == "hotels.csv#2"
    # filtered search only returns the requested document
    assert all(h.chunk.doc_id == "security.txt"
               for h in corpus.search("password", RetrievalConfig(), {"security.txt"}))
    inv = {e["doc_id"]: e for e in corpus.inventory()}
    assert inv["hotels.csv"]["rows"] == 3 and "1. Booking" in inv["travel_policy.md"]["sections"]


def test_search_with_no_matching_terms_returns_nothing():
    corpus = Corpus.build(MINI, llm=None)
    assert corpus.search("zzzz qqqq", RetrievalConfig()) == []


def test_fingerprint_changes_with_content(tmp_path):
    (tmp_path / "a.txt").write_text("one")
    before = fingerprint(tmp_path)
    (tmp_path / "a.txt").write_text("two")
    assert fingerprint(tmp_path) != before


def test_empty_folder_raises(tmp_path):
    with pytest.raises(ValueError):
        Corpus.build(tmp_path)


@pytest.mark.parametrize(
    "quote, ok",
    [
        ("The daily meal allowance is 45 EUR", True),
        ("the  DAILY meal allowance is 45 eur", True),
        ("meal allowance is 45 EUR ... 60 EUR for international", True),
        ("The daily meal allowance is 50 EUR", False),
        ("45 EUR", False),  # too short to verify anything
    ],
)
def test_quote_verification(quote, ok):
    text = "The daily meal allowance is 45 EUR for domestic trips and 60 EUR for international trips."
    assert quote_in_text(quote, text) is ok


def test_numbers_normalised():
    assert numbers("Pay 1,200 EUR or 7.50 within 30 days, 20%") == {"1200", "7.5", "30", "20"}
