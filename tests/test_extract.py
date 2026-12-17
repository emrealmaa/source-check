import subprocess
import sys
from pathlib import Path

import pytest
from docx import Document

from extract_text import extract
from fixtures.builders import make_docx, make_pdf

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "extract_text.py"


def test_md_keeps_headings(tmp_path):
    f = tmp_path / "belge.md"
    f.write_text("# Giriş\nmetin\n## 4.2 Hedefler\nX", encoding="utf-8")
    result = extract(str(f))
    assert result.blocks[0].heading == "Giriş"
    assert result.blocks[1].heading == "4.2 Hedefler"
    assert result.blocks[1].text == "X"
    assert result.warning is None


def test_txt_without_headings_is_one_block(tmp_path):
    f = tmp_path / "not.txt"
    f.write_text("ekip 3 kişi\nbütçe 1 milyon", encoding="utf-8")
    result = extract(str(f))
    assert len(result.blocks) == 1
    assert result.blocks[0].heading is None
    assert "bütçe 1 milyon" in result.text


def test_docx_turkish_chars(tmp_path):
    f = make_docx(tmp_path / "tr.docx", [("İş planı: ışık, ğ, ş", None)])
    result = extract(str(f))
    assert "İş planı: ışık, ğ, ş" in result.text


def test_docx_heading_style(tmp_path):
    f = make_docx(
        tmp_path / "h.docx",
        [("Giriş metni", None), ("4.2 Hedefler", "Heading 2"), ("10 görüşme", None)],
    )
    result = extract(str(f))
    headings = [b.heading for b in result.blocks]
    assert "4.2 Hedefler" in headings
    block = next(b for b in result.blocks if b.heading == "4.2 Hedefler")
    assert "10 görüşme" in block.text


def test_docx_table_text_is_extracted(tmp_path):
    doc = Document()
    doc.add_paragraph("Önce")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Kilometre taşı"
    table.cell(0, 1).text = "50 adet ilk parti"
    doc.add_paragraph("Sonra")
    f = tmp_path / "t.docx"
    doc.save(f)
    text = extract(str(f)).text
    assert "50 adet ilk parti" in text
    assert text.index("Önce") < text.index("50 adet ilk parti") < text.index("Sonra")


def test_pdf_page_numbers(tmp_path):
    f = make_pdf(tmp_path / "iki.pdf", ["birinci sayfa", "ikinci sayfa"])
    result = extract(str(f))
    assert {b.page for b in result.blocks} == {1, 2}


def test_pdf_turkish_chars(tmp_path):
    f = make_pdf(tmp_path / "tr.pdf", ["İş planı: ışık, ğ, ş"])
    assert "İş planı: ışık, ğ, ş" in extract(str(f)).text


def test_pdf_no_text_layer(tmp_path):
    f = make_pdf(tmp_path / "bos.pdf", [None, None])
    result = extract(str(f))
    assert result.text == ""
    assert result.warning == "no_text_layer"


def test_unsupported_extension(tmp_path):
    f = tmp_path / "tablo.xlsx"
    f.write_bytes(b"x")
    with pytest.raises(ValueError):
        extract(str(f))


def test_cli_prints_markers(tmp_path):
    f = make_pdf(tmp_path / "iki.pdf", ["birinci", "ikinci"])
    md = tmp_path / "b.md"
    md.write_text("## 4.2 Hedefler\nX", encoding="utf-8")
    out_pdf = subprocess.run(
        [sys.executable, str(SCRIPT), str(f)], capture_output=True, check=True
    ).stdout.decode("utf-8")
    out_md = subprocess.run(
        [sys.executable, str(SCRIPT), str(md)], capture_output=True, check=True
    ).stdout.decode("utf-8")
    assert "[s.2]" in out_pdf and "ikinci" in out_pdf
    assert "[4.2 Hedefler]" in out_md


def test_cli_no_text_layer_exits_nonzero(tmp_path):
    f = make_pdf(tmp_path / "bos.pdf", [None])
    proc = subprocess.run([sys.executable, str(SCRIPT), str(f)], capture_output=True)
    assert proc.returncode == 1
    assert b"no_text_layer" in proc.stderr
