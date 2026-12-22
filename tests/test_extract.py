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


# --- sessiz içerik kaybı olmamalı ---
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _save(doc, path):
    doc.save(path)
    return str(path)


def _add_xml(doc, xml):
    from docx.oxml import parse_xml

    doc.element.body.insert(len(doc.element.body) - 1, parse_xml(xml))


def _run(path, *extra):
    return subprocess.run([sys.executable, str(SCRIPT), str(path), *extra], capture_output=True)


def test_docx_block_content_control(tmp_path):
    doc = Document()
    _add_xml(doc, f"<w:sdt {W}><w:sdtContent><w:p><w:r><w:t>2027 sonuna kadar 12 okul</w:t></w:r></w:p>"
                  "</w:sdtContent></w:sdt>")
    assert "2027 sonuna kadar 12 okul" in extract(_save(doc, tmp_path / "s.docx")).text


def test_docx_inline_control_and_tracked_changes(tmp_path):
    doc = Document()
    _add_xml(doc, f"<w:p {W}><w:r><w:t xml:space='preserve'>Ekip </w:t></w:r>"
                  "<w:sdt><w:sdtContent><w:r><w:t>4 kişi</w:t></w:r></w:sdtContent></w:sdt>"
                  "<w:ins w:id='1' w:author='a'><w:r><w:t xml:space='preserve'> ve 2 stajyer</w:t></w:r></w:ins>"
                  "<w:del w:id='2' w:author='a'><w:r><w:delText>SİLİNEN</w:delText></w:r></w:del></w:p>")
    text = extract(_save(doc, tmp_path / "i.docx")).text
    assert "Ekip 4 kişi ve 2 stajyer" in text
    assert "SİLİNEN" not in text


def test_docx_textbox_read_once(tmp_path):
    doc = Document()
    box = "<w:txbxContent><w:p><w:r><w:t>kutuda 30 bayi</w:t></w:r></w:p></w:txbxContent>"
    _add_xml(doc, f"<w:p {W} xmlns:mc='http://schemas.openxmlformats.org/markup-compatibility/2006'>"
                  f"<w:r><w:t>ana metin</w:t></w:r><w:r><mc:AlternateContent><mc:Choice Requires='wps'>{box}</mc:Choice>"
                  f"<mc:Fallback>{box}</mc:Fallback></mc:AlternateContent></w:r></w:p>")
    text = extract(_save(doc, tmp_path / "k.docx")).text
    assert "ana metin" in text
    assert text.count("kutuda 30 bayi") == 1


def test_docx_header_and_footer_are_labelled_blocks(tmp_path):
    doc = Document()
    doc.add_paragraph("gövde")
    doc.sections[0].header.paragraphs[0].text = "ABC Programı"
    doc.sections[0].footer.paragraphs[0].text = "geri ödemesiz hibe"
    blocks = {b.heading: b.text for b in extract(_save(doc, tmp_path / "u.docx")).blocks}
    assert blocks["Üstbilgi"] == "ABC Programı"
    assert blocks["Altbilgi"] == "geri ödemesiz hibe"


def test_docx_footnotes(tmp_path):
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.opc.packuri import PackURI
    from docx.opc.part import Part

    doc = Document()
    doc.add_paragraph("gövde")
    xml = (f"<w:footnotes {W}><w:footnote w:type='separator' w:id='-1'><w:p><w:r><w:t>AYRAÇ</w:t></w:r></w:p></w:footnote>"
           "<w:footnote w:id='1'><w:p><w:r><w:t>pazar 5 milyar TL</w:t></w:r></w:p></w:footnote></w:footnotes>")
    part = Part(PackURI("/word/footnotes.xml"),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml",
                xml.encode("utf-8"), doc.part.package)
    doc.part.relate_to(part, RT.FOOTNOTES)
    blocks = {b.heading: b.text for b in extract(_save(doc, tmp_path / "d.docx")).blocks}
    assert blocks["Dipnotlar"] == "pazar 5 milyar TL"


def test_docx_equal_cells_and_empty_cells_kept(tmp_path):
    doc = Document()
    table = doc.add_table(rows=1, cols=4)
    for cell, value in zip(table.rows[0].cells, ["Eğitim", "12", "", "12"]):
        cell.text = value
    assert "Eğitim | 12 |  | 12" in extract(_save(doc, tmp_path / "e.docx")).text


def test_docx_merged_cell_not_repeated(tmp_path):
    doc = Document()
    table = doc.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "birleşik"
    table.cell(0, 2).text = "son"
    assert "birleşik | son" in extract(_save(doc, tmp_path / "m.docx")).text


def test_docx_nested_table(tmp_path):
    doc = Document()
    inner = doc.add_table(rows=1, cols=1).cell(0, 0).add_table(rows=1, cols=2)
    inner.cell(0, 0).text, inner.cell(0, 1).text = "iç", "77 adet"
    assert "iç | 77 adet" in extract(_save(doc, tmp_path / "n.docx")).text


def test_pdf_partly_scanned_warns_with_pages(tmp_path):
    f = make_pdf(tmp_path / "y.pdf", ["bir", None, "uc", None])
    assert extract(str(f)).warning == "pages_without_text: 2, 4"
    proc = _run(f)
    assert proc.returncode == 0
    assert b"pages_without_text: 2, 4" in proc.stderr


@pytest.mark.parametrize("name", ["bos.txt", "bos.docx"])
def test_empty_document_warns_and_exits_1(tmp_path, name):
    f = tmp_path / name
    if name.endswith("docx"):
        Document().save(f)
    else:
        f.write_text(" \n", encoding="utf-8")
    proc = _run(f)
    assert proc.returncode == 1
    assert b"empty_document" in proc.stderr


def test_txt_utf16_and_cp1254(tmp_path):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_bytes("ışık ğ ş İ".encode("utf-16"))
    b.write_bytes("ışık ğ ş İ".encode("cp1254"))
    assert extract(str(a)).text == "ışık ğ ş İ"
    assert extract(str(a)).warning is None
    result = extract(str(b))
    assert result.text == "ışık ğ ş İ"
    assert result.warning == "encoding_guessed: cp1254"


def test_unreadable_files_exit_3_without_traceback(tmp_path):
    from pypdf import PdfReader, PdfWriter

    broken = [tmp_path / "x.pdf", tmp_path / "x.docx", tmp_path / "yok.txt"]
    broken[0].write_bytes(b"pdf degil")
    broken[1].write_bytes(b"docx degil")
    locked = tmp_path / "kilitli.pdf"
    writer = PdfWriter()
    writer.append(PdfReader(str(make_pdf(tmp_path / "acik.pdf", ["gizli"]))))
    writer.encrypt("parola", algorithm="RC4-128")
    writer.write(str(locked))
    for f in [*broken, locked]:
        proc = _run(f)
        assert proc.returncode == 3, f
        assert "HATA" in proc.stderr.decode("utf-8") and b"Traceback" not in proc.stderr


def test_out_writes_utf8_file(tmp_path):
    src, dst = tmp_path / "belge.txt", tmp_path / "metin.txt"
    src.write_text("İş planı: ışık, ğ, ş\nekip 3 kişi", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), "--out", str(dst)], capture_output=True)
    assert proc.returncode == 0
    data = dst.read_bytes()
    assert not data.startswith(b"\xef\xbb\xbf")
    assert data.decode("utf-8") == proc.stdout.decode("utf-8").replace("\r\n", "\n")
    assert "İş planı: ışık, ğ, ş" in data.decode("utf-8")


def test_out_same_as_input_exits_2(tmp_path):
    src = tmp_path / "belge.txt"
    src.write_text("ekip 3 kişi", encoding="utf-8")
    before = src.read_bytes()
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), "--out", str(src)], capture_output=True)
    assert proc.returncode == 2
    assert src.read_bytes() == before
