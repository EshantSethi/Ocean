"""Render the synthesized Markdown demo documents to PDF.

Usage: python scripts/render_demo_docs.py
Reads demos/*/synthesis/*.md (except PROMPTS.md) and writes demos/*/docs/<name>.pdf.
Only '# ' headings, '- ' bullets and paragraphs are supported, which is all the demo docs use.
"""

from __future__ import annotations

from pathlib import Path

from fpdf import FPDF

ROOT = Path(__file__).resolve().parent.parent


def render(md_path: Path, pdf_path: Path) -> None:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(20, 18, 20)
    pdf.add_page()
    first_heading = True
    for raw in md_path.read_text().splitlines():
        line = raw.strip().encode("latin-1", "replace").decode("latin-1")
        if not line:
            pdf.ln(2)
            continue
        if line.startswith("# "):
            text = line[2:]
            pdf.set_font("Helvetica", "B", 16 if first_heading else 12)
            pdf.ln(3)
            pdf.multi_cell(0, 8 if first_heading else 7, text, new_x="LMARGIN", new_y="NEXT")
            first_heading = False
        elif line.startswith("- "):
            pdf.set_font("Helvetica", "", 10.5)
            pdf.multi_cell(0, 5.5, "  -  " + line[2:], new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.set_font("Helvetica", "", 10.5)
            pdf.multi_cell(0, 5.5, line, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)
    pdf.output(str(pdf_path))


def main() -> None:
    for md_path in sorted(ROOT.glob("demos/*/synthesis/*.md")):
        if md_path.name == "PROMPTS.md":
            continue
        out = md_path.parent.parent / "docs" / f"{md_path.stem}.pdf"
        render(md_path, out)
        print(f"wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
