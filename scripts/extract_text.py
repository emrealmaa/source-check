"""Belgeden düz metni, bölüm başlıklarını ve sayfa numaralarını çıkarır.

Kullanım: python scripts/extract_text.py <dosya> [--out <metin.txt>]
--out verilirse aynı metin UTF-8 (BOM'suz) dosyaya da yazılır.
Desteklenen biçimler: .md, .txt, .docx, .pdf

Çıkış kodları: 0 tamam, 1 belgede metin yok, 2 yanlış kullanım ya da tür,
3 dosya okunamadı. Uyarılar stderr'e "UYARI: ..." olarak basılır.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path


class UnreadableFile(Exception):
    """Dosya yok, bozuk ya da parolalı."""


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


def _read_text(path: Path) -> tuple[str, str | None]:
    """Metni ve varsa uyarıyı döner. Not Defteri'nin UTF-16 ve cp1254 dosyalarını da okur."""
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), None
    try:
        return data.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        return data.decode("cp1254"), "encoding_guessed: cp1254"


def _extract_markdown(path: Path) -> ExtractResult:
    raw, warning = _read_text(path)
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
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
    if not raw.strip():
        return ExtractResult(text="", blocks=[], warning="empty_document")
    return ExtractResult(text=raw, blocks=blocks, warning=warning)


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
# Fallback metin kutusunun ikinci kopyasıdır; moveFrom taşınan metnin eski yeridir.
_SKIP = {_MC_FALLBACK, _W + "moveFrom", _W + "del"}


def _paragraph_text(para) -> str:
    """İçerik denetimleri ve izlenen eklemeler dahil metin; metin kutuları hariç."""
    parts: list[str] = []

    def walk(element) -> None:
        for child in element:
            if child.tag in _SKIP or child.tag == _W + "txbxContent":
                continue
            if child.tag == _W + "t":
                parts.append(child.text or "")
            elif child.tag == _W + "tab" and element.tag == _W + "r":
                parts.append("\t")
            elif child.tag in (_W + "br", _W + "cr"):
                parts.append("\n")
            elif child.tag == _W + "noBreakHyphen":
                parts.append("-")
            else:
                walk(child)

    walk(para)
    return "".join(parts)


def _textboxes(para):
    for child in para:
        if child.tag in _SKIP:
            continue
        if child.tag == _W + "txbxContent":
            yield child
        else:
            yield from _textboxes(child)


def _children(element, tag: str):
    """İstenen etiketli çocuklar; w:sdt gibi sarmalayıcıların içine de bakar."""
    for child in element:
        if child.tag == tag:
            yield child
        elif child.tag in (_W + "sdt", _W + "sdtContent", _W + "customXml", _W + "ins"):
            yield from _children(child, tag)


def _docx_items(container):
    """Paragrafları ve tabloları belge sırasıyla verir: (metin, w:p öğesi ya da None)."""
    for child in container:
        if child.tag in _SKIP:
            continue
        if child.tag == _W + "p":
            yield _paragraph_text(child), child
            for box in _textboxes(child):
                yield from _docx_items(box)
        elif child.tag == _W + "tbl":
            for row in _children(child, _W + "tr"):
                cells = ["\n".join(text for text, _ in _docx_items(cell))
                         for cell in _children(row, _W + "tc")]
                yield " | ".join(cells), None
        else:
            yield from _docx_items(child)


_DOCX_PARTS = (("header", "Üstbilgi"), ("footer", "Altbilgi"),
               ("footnotes", "Dipnotlar"), ("endnotes", "Sonnotlar"))


def _docx_extra_blocks(doc) -> list[Block]:
    """Gövde dışındaki metin: üstbilgi, altbilgi, dipnotlar ve sonnotlar."""
    from docx.oxml import parse_xml

    blocks: list[Block] = []
    for kind, label in _DOCX_PARTS:
        for rel in doc.part.rels.values():
            if rel.is_external or rel.reltype.rsplit("/", 1)[-1] != kind:
                continue
            root = parse_xml(rel.target_part.blob)
            if kind in ("footnotes", "endnotes"):
                # w:type taşıyanlar Word'ün ayraçlarıdır, içerik değildir
                containers = [n for n in root if n.get(_W + "type") in (None, "normal")]
            else:
                containers = [root]
            lines = [text for c in containers for text, _ in _docx_items(c) if text.strip()]
            block = Block(page=None, heading=label, text="\n".join(lines).strip())
            if block.text and block not in blocks:
                blocks.append(block)
    return blocks


def _extract_docx(path: Path) -> ExtractResult:
    from docx import Document
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    blocks: list[Block] = []
    heading: str | None = None
    lines: list[str] = []
    all_lines: list[str] = []

    def flush() -> None:
        if heading is not None or any(line.strip() for line in lines):
            blocks.append(Block(page=None, heading=heading, text="\n".join(lines).strip()))

    for text, para in _docx_items(doc.element.body):
        all_lines.append(text)
        style = (Paragraph(para, doc).style.name or "") if para is not None else ""
        if style.startswith("Heading") and text.strip():
            flush()
            heading, lines = text.strip(), []
        else:
            lines.append(text)
    flush()
    extra = _docx_extra_blocks(doc)
    blocks += extra
    all_lines += [b.text for b in extra]
    if not "".join(all_lines).strip():
        return ExtractResult(text="", blocks=[], warning="empty_document")
    return ExtractResult(text="\n".join(all_lines), blocks=blocks)


def _extract_pdf(path: Path) -> ExtractResult:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    if reader.is_encrypted and not reader.decrypt(""):
        raise UnreadableFile("PDF parola korumalı")
    empty_pages: list[str] = []
    blocks: list[Block] = []
    for number, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            blocks.append(Block(page=number, heading=None, text=text))
        else:
            empty_pages.append(str(number))
    if not blocks:
        return ExtractResult(text="", blocks=[], warning="no_text_layer")
    warning = f"pages_without_text: {', '.join(empty_pages)}" if empty_pages else None
    return ExtractResult(text="\n\n".join(b.text for b in blocks), blocks=blocks, warning=warning)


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
    try:
        return extractor(p)
    except (UnreadableFile, ImportError):
        raise
    except Exception as exc:  # docx ve pypdf bozuk dosyada çok farklı hatalar fırlatıyor
        raise UnreadableFile(f"{type(exc).__name__}: {exc}") from exc


def _marker(block: Block) -> str:
    parts = []
    if block.page is not None:
        parts.append(f"s.{block.page}")
    if block.heading:
        parts.append(block.heading)
    return f"[{' | '.join(parts)}]" if parts else ""


def main(argv: list[str]) -> int:
    usage = "Kullanım: python scripts/extract_text.py <dosya> [--out <metin.txt>]"
    args = argv[1:]
    out_path = None
    if len(args) == 3 and args[1] == "--out":
        out_path = args[2]
        args = args[:1]
    if len(args) != 1:
        print(usage, file=sys.stderr)
        return 2
    if out_path is not None and Path(out_path).resolve() == Path(args[0]).resolve():
        print("Çıktı dosyası girdi dosyasının üzerine yazılamaz", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        result = extract(args[0])
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except UnreadableFile as exc:
        print(f"HATA: dosya okunamadı: {exc}", file=sys.stderr)
        return 3
    except ImportError as exc:
        print(f"HATA: gerekli paket kurulu değil: {exc.name}", file=sys.stderr)
        return 3
    if result.warning:
        print(f"UYARI: {result.warning}", file=sys.stderr)
    parts: list[str] = []
    for block in result.blocks:
        marker = _marker(block)
        if marker:
            parts.append(marker + "\n")
        if block.text:
            parts.append(block.text + "\n")
        parts.append("\n")
    text = "".join(parts)
    if out_path is not None:
        Path(out_path).write_bytes(text.encode("utf-8"))
    print(text, end="")
    return 0 if result.blocks else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
