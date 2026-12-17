"""Belgeden düz metni, bölüm başlıklarını ve sayfa numaralarını çıkarır.

Kullanım: python scripts/extract_text.py <dosya>
Desteklenen biçimler: .md, .txt, .docx, .pdf
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Block:
    page: int | None
    heading: str | None
    text: str


@dataclass
class ExtractResult:
    text: str
    blocks: list[Block] = field(default_factory=list)
    warning: str | None = None


_MD_HEADING = re.compile(r"^#{1,6}\s+(.*\S)\s*$")


def _extract_markdown(path: Path) -> ExtractResult:
    raw = path.read_text(encoding="utf-8-sig")
    blocks: list[Block] = []
    heading: str | None = None
    lines: list[str] = []

    def flush() -> None:
        if heading is not None or any(line.strip() for line in lines):
            blocks.append(Block(page=None, heading=heading, text="\n".join(lines).strip()))

    for line in raw.splitlines():
        match = _MD_HEADING.match(line)
        if match:
            flush()
            heading, lines = match.group(1), []
        else:
            lines.append(line)
    flush()
    return ExtractResult(text=raw, blocks=blocks)


def _docx_body_items(doc):
    """Gövdedeki paragrafları ve tabloları belge sırasıyla verir: (metin, stil adı)."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            yield para.text, (para.style.name if para.style is not None else "")
        elif tag == "tbl":
            for row in Table(child, doc).rows:
                cells: list[str] = []
                for cell in row.cells:
                    if cell.text not in cells:  # birleşik hücreler tekrar etmesin
                        cells.append(cell.text)
                yield " | ".join(cells), ""


def _extract_docx(path: Path) -> ExtractResult:
    from docx import Document

    doc = Document(str(path))
    blocks: list[Block] = []
    heading: str | None = None
    lines: list[str] = []
    all_lines: list[str] = []

    def flush() -> None:
        if heading is not None or any(line.strip() for line in lines):
            blocks.append(Block(page=None, heading=heading, text="\n".join(lines).strip()))

    for text, style in _docx_body_items(doc):
        all_lines.append(text)
        if style.startswith("Heading") and text.strip():
            flush()
            heading, lines = text.strip(), []
        else:
            lines.append(text)
    flush()
    return ExtractResult(text="\n".join(all_lines), blocks=blocks)


def _extract_pdf(path: Path) -> ExtractResult:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    blocks: list[Block] = []
    for number, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            blocks.append(Block(page=number, heading=None, text=text))
    if not blocks:
        return ExtractResult(text="", blocks=[], warning="no_text_layer")
    return ExtractResult(text="\n\n".join(b.text for b in blocks), blocks=blocks)


_EXTRACTORS = {
    ".md": _extract_markdown,
    ".txt": _extract_markdown,
    ".docx": _extract_docx,
    ".pdf": _extract_pdf,
}


def extract(path: str) -> ExtractResult:
    p = Path(path)
    extractor = _EXTRACTORS.get(p.suffix.lower())
    if extractor is None:
        raise ValueError(f"Desteklenmeyen dosya türü: {p.suffix or '(uzantı yok)'}")
    return extractor(p)


def _marker(block: Block) -> str:
    parts = []
    if block.page is not None:
        parts.append(f"s.{block.page}")
    if block.heading:
        parts.append(block.heading)
    return f"[{' | '.join(parts)}]" if parts else ""


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Kullanım: python scripts/extract_text.py <dosya>", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = extract(argv[1])
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if result.warning:
        print(f"UYARI: {result.warning}", file=sys.stderr)
    for block in result.blocks:
        marker = _marker(block)
        if marker:
            print(marker)
        if block.text:
            print(block.text)
        print()
    return 1 if result.warning == "no_text_layer" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
