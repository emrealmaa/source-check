"""Testlerde kullanılan küçük .docx ve .pdf dosyalarını kodla üretir."""
from __future__ import annotations

from pathlib import Path

from docx import Document

# Türkçe harfler için WinAnsi üzerine glif adlarıyla eşleme (128'den başlar).
_TR_GLYPHS = ["gbreve", "Gbreve", "scedilla", "Scedilla", "dotlessi", "Idotaccent"]
_TR_CHARS = "ğĞşŞıİ"


def make_docx(path: Path, paragraphs: list[tuple[str, str | None]]) -> Path:
    """paragraphs: (metin, stil adı ya da None)."""
    doc = Document()
    for text, style in paragraphs:
        doc.add_paragraph(text, style=style)
    doc.save(path)
    return path


def _encode(text: str) -> bytes:
    out = bytearray()
    for ch in text:
        if ch in _TR_CHARS:
            out.append(128 + _TR_CHARS.index(ch))
        elif ch in "()\\":
            out += b"\\" + ch.encode("latin-1")
        else:
            out += ch.encode("cp1252")
    return bytes(out)


def make_pdf(path: Path, pages: list[str | None]) -> Path:
    """Her sayfa için tek satır metin. None verilen sayfa metinsiz olur."""
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")  # sonra doldurulur
    pages_obj = add(b"")
    diffs = b" ".join(b"/" + g.encode() for g in _TR_GLYPHS)
    font = add(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding "
        b"<< /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [128 "
        + diffs
        + b"] >> >>"
    )
    kids = []
    for text in pages:
        stream = b"" if text is None else b"BT /F1 12 Tf 72 720 Td (" + _encode(text) + b") Tj ET"
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page = add(
            b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>"
            % (pages_obj, font, content)
        )
        kids.append(page)
    objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages_obj
    objects[pages_obj - 1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (
        b" ".join(b"%d 0 R" % k for k in kids),
        len(kids),
    )

    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for off in offsets:
        data += b"%010d 00000 n \n" % off
    data += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        catalog,
        xref,
    )
    path.write_bytes(bytes(data))
    return path
