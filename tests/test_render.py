import json
import subprocess
import sys
from pathlib import Path

import pytest

from render_report import render
from test_findings import contradiction, finding, report

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "render_report.py"

TR_HEADERS = [
    "⚠️ TAAHHÜTLER",
    "⬜ DOLDURULMAMIŞ ALANLAR",
    "🔴 UYDURULMUŞ OLABİLİR",
    "↔ BELGE İÇİ ÇELİŞKİLER",
    "🟡 DEĞİŞTİRİLMİŞ",
    "❌ WEB'DE YANLIŞ ÇIKTI",
    "❓ DOĞRULANAMADI",
    "✅ DOĞRULANDI",
    "➕ EKLENMİŞ AYRINTILAR",
    "⚪ KONTROL EDİLEMEDİ",
    "🟢 KAYNAKLI",
]
EN_HEADERS = [
    "⚠️ COMMITMENTS",
    "⬜ UNFILLED FIELDS",
    "🔴 POSSIBLY FABRICATED",
    "↔ INTERNAL CONTRADICTIONS",
    "🟡 ALTERED",
    "❌ FALSE (WEB CHECK)",
    "❓ NOT VERIFIED",
    "✅ VERIFIED",
    "➕ ADDED DETAILS",
    "⚪ NOT CHECKED",
    "🟢 SOURCED",
]
TR_FOOTNOTE = 'Not: 🟢 "doğru" demek değil, "kaynağın var" demek.'
EN_FOOTNOTE = 'Note: 🟢 means "you have a source for it", not "it is true".'
TR_BANNER = "⚠️ Kaynak verilmedi: uydurma kontrolü yapılamadı, sadece web doğrulaması yapıldı."
EN_BANNER = "⚠️ No sources provided: fabrication check skipped, web verification only."
LINK = ["https://example.org/kaynak"]


def one_of_each():
    """Kaynak verilmiş raporda her bölüme düşen birer bulgu (⚪ yalnızca kaynaksız raporda olur)."""
    return [
        finding(id="F1", quote="taahhüt A", claim_type="commitment", origin="fabricated", source_refs=[]),
        finding(id="F9", quote="boş alan P", claim_type="placeholder", origin="not_checked", source_refs=[]),
        finding(id="F2", quote="uydurma B", origin="fabricated", source_refs=[]),
        finding(id="F3", quote="değişik C", origin="altered"),
        finding(id="F4", quote="yanlış D", origin="not_checked", source_refs=[],
                world="false", web_sources=LINK, correction="doğrusu D2"),
        finding(id="F5", quote="bulunamadı E", origin="not_checked", source_refs=[], world="not_found"),
        finding(id="F6", quote="doğru F", origin="not_checked", source_refs=[],
                world="verified", web_sources=LINK),
        finding(id="F10", quote="eklenmiş X", origin="elaborated", source_refs=[]),
        finding(id="F8", quote="kaynaklı H", origin="sourced"),
    ]


def test_commitments_first():
    out = render(report(*one_of_each()))
    assert out.index("⚠️ TAAHHÜTLER") < out.index("🔴 UYDURULMUŞ OLABİLİR")


def test_section_order():
    out = render(report(*one_of_each(), contradictions=[contradiction()]))
    headers = [h for h in TR_HEADERS if not h.startswith("⚪")]
    positions = [out.index(h) for h in headers]
    assert positions == sorted(positions)
    assert out.index(TR_HEADERS[-1]) < out.index(TR_FOOTNOTE)


def test_empty_sections_not_printed():
    out = render(report(finding(origin="sourced")))
    for header in TR_HEADERS[:-1]:
        assert header not in out
    assert "🟢 KAYNAKLI (1)" in out


def test_footnote_always_present_tr():
    assert TR_FOOTNOTE in render(report(finding(origin="fabricated", source_refs=[])))
    assert TR_FOOTNOTE in render(report(findings=[]))


def test_footnote_always_present_en():
    assert EN_FOOTNOTE in render(report(findings=[], language="en"))


def test_no_sources_banner():
    f = finding(origin="not_checked", source_refs=[], world="verified", web_sources=LINK)
    out = render(report(f, sources_provided=False, sources=[]))
    assert TR_BANNER in out
    assert out.index(TR_BANNER) < out.index("✅ DOĞRULANDI")


def test_no_banner_when_sources_given():
    assert TR_BANNER not in render(report())


def test_no_sources_banner_en():
    out = render(report(findings=[], sources_provided=False, sources=[], language="en"))
    assert EN_BANNER in out


def test_language_en_labels():
    out = render(report(*one_of_each(), language="en", contradictions=[contradiction()]))
    for header in EN_HEADERS:
        assert (header in out) != header.startswith("⚪")
    unchecked = finding(origin="not_checked", source_refs=[])
    assert "⚪ NOT CHECKED (1)" in render(
        report(unchecked, language="en", sources_provided=False, sources=[]))
    for header in TR_HEADERS:
        assert header not in out
    assert "Not:" not in out
    assert "KAYNAK KONTROL RAPORU" not in out


def test_invalid_report_raises():
    with pytest.raises(ValueError):
        render(report(finding(origin="not_checked", source_refs=[], world="verified", web_sources=[])))


def test_counts_in_headers():
    fabricated = [finding(id=f"F{i}", origin="fabricated", source_refs=[]) for i in range(4)]
    assert "🔴 UYDURULMUŞ OLABİLİR (4)" in render(report(*fabricated))


def test_title_and_sources_listed():
    out = render(report())
    assert "KAYNAK KONTROL RAPORU — form.docx" in out
    assert "bu sohbet, notlarim.txt" in out


def test_each_finding_appears_once():
    out = render(report(*one_of_each()))
    for f in one_of_each():
        assert out.count(f["quote"]) == 1, f["quote"]


def test_commitment_counted_only_in_commitments():
    out = render(report(*one_of_each()))
    assert "⚠️ TAAHHÜTLER (1)" in out
    assert "🔴 UYDURULMUŞ OLABİLİR (1)" in out


def test_sourced_commitment_goes_to_commitments():
    f = finding(quote="kaynaklı taahhüt", claim_type="commitment", origin="sourced")
    out = render(report(f))
    assert "⚠️ TAAHHÜTLER (1)" in out
    assert "🟢 KAYNAKLI" not in out


def test_world_finding_shows_only_web_mark():
    f = finding(quote="raf kapasitesi", origin="not_checked", source_refs=[],
                world="verified", web_sources=LINK)
    out = render(report(f))
    assert "- ✅ " in out
    assert "🔴✅" not in out and "⚪✅" not in out


def test_unfilled_and_added_sections_tr():
    ph = finding(id="F1", quote="[Kullanıcı Sayısı]", claim_type="placeholder",
                 origin="not_checked", source_refs=[])
    el = finding(id="F2", quote="ek özellik", origin="elaborated", source_refs=[])
    out = render(report(ph, el))
    assert "⬜ DOLDURULMAMIŞ ALANLAR (1)" in out
    assert "➕ EKLENMİŞ AYRINTILAR (1)" in out
    assert "- ⬜ " in out and "- ➕ " in out


def test_unfilled_and_added_sections_en():
    ph = finding(id="F1", claim_type="placeholder", origin="not_checked", source_refs=[])
    el = finding(id="F2", origin="elaborated", source_refs=[])
    out = render(report(ph, el, language="en"))
    assert "⬜ UNFILLED FIELDS (1)" in out
    assert "➕ ADDED DETAILS (1)" in out


def test_unfilled_and_added_rows_are_single_line():
    quote = "[Hedef Kapasite,\n örn. <200 adet] ve çok uzun bir açıklama " * 3
    ph = finding(id="F1", quote=quote, claim_type="placeholder", origin="not_checked",
                 source_refs=[], note="NOTMETNİ")
    el = finding(id="F2", quote=quote, origin="elaborated", source_refs=[], note="NOTMETNİ")
    out = render(report(ph, el))
    body = out[out.index("⬜ DOLDURULMAMIŞ"):out.index(TR_FOOTNOTE)]
    rows = [line for line in body.splitlines() if line.startswith("- ")]
    assert len(rows) == 2
    assert "NOTMETNİ" not in body
    assert len(rows[0]) < 120


def test_placeholder_not_in_commitments_or_red():
    ph = finding(claim_type="placeholder", origin="not_checked", source_refs=[])
    out = render(report(ph))
    assert "TAAHHÜTLER" not in out and "🔴" not in out


def test_fabricated_commitment_goes_to_commitments_only():
    f = finding(claim_type="commitment", origin="fabricated", source_refs=[])
    out = render(report(f))
    assert "⚠️ TAAHHÜTLER (1)" in out
    assert "UYDURULMUŞ OLABİLİR" not in out


def test_detail_row_shows_location_refs_links_correction_suggestion():
    f = finding(id="F1", location="s.4 / Ekip", quote="ekip 4 kişi", origin="altered",
                source_refs=[{"source": "notlarim.txt", "quote": "3 kişiyiz"},
                             {"source": "bu sohbet", "quote": "dört kişiyiz"}],
                note="sayı farklı", suggestion="3 olarak düzelt")
    f2 = finding(id="F2", quote="nüfus 90 milyon", origin="not_checked", source_refs=[],
                 world="false", web_sources=LINK, correction="85 milyon")
    out = render(report(f, f2))
    for text in ["s.4 / Ekip", "notlarim.txt", "3 kişiyiz", "dört kişiyiz", "sayı farklı",
                 "3 olarak düzelt", LINK[0], "85 milyon"]:
        assert text in out, text


def test_green_rows_are_short():
    long_quote = "Ekibimiz 2019'dan beri gömülü sistemler üzerinde çalışan üç mühendisten oluşmaktadır ve bu alanda deneyimlidir."
    f = finding(location="s.2 / Ekip", quote=long_quote, origin="sourced", note="NOTMETNİ")
    out = render(report(f))
    green = out[out.index("🟢 KAYNAKLI"):out.index(TR_FOOTNOTE)]
    rows = [line for line in green.splitlines() if line.startswith("- ")]
    assert len(rows) == 1
    assert "s.2 / Ekip" in rows[0]
    assert long_quote[:60].rstrip() in rows[0]
    assert long_quote not in rows[0]
    assert "NOTMETNİ" not in green


def test_not_checked_without_world_goes_to_not_checked_section():
    f = finding(quote="ekip 4 kişi", origin="not_checked", source_refs=[])
    out = render(report(f, sources_provided=False, sources=[]))
    assert "⚪ KONTROL EDİLEMEDİ (1)" in out
    assert "ekip 4 kişi" in out


def test_cli_writes_markdown(tmp_path):
    path = tmp_path / "findings.json"
    path.write_text(json.dumps(report(), ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True)
    assert proc.returncode == 0
    assert "🟢 KAYNAKLI (1)" in proc.stdout.decode("utf-8")


def test_cli_invalid_exits_nonzero(tmp_path):
    path = tmp_path / "findings.json"
    path.write_text(json.dumps(report(language="de")), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True)
    assert proc.returncode == 1


# belge içi çelişkiler bölümü
def test_contradictions_section_tr_row_and_note():
    out = render(report(contradictions=[contradiction()]))
    assert "↔ BELGE İÇİ ÇELİŞKİLER (1)" in out
    assert ('- ↔ **s.2 / Özet** — "tüm üretim yerli" ↔ **s.5 / Tedarik** — "çip ithal edilecek"'
            in out)
    assert "  - yerli üretim iddiası ithalatla çelişiyor" in out


def test_contradictions_section_en_header():
    out = render(report(contradictions=[contradiction()], language="en"))
    assert "↔ INTERNAL CONTRADICTIONS (1)" in out
    assert "BELGE İÇİ" not in out


def test_contradictions_empty_not_printed():
    out = render(report())
    assert "ÇELİŞKİLER" not in out and "↔" not in out


def test_contradiction_empty_note_has_no_note_line():
    out = render(report(contradictions=[contradiction(note="")]))
    body = out[out.index("↔ BELGE"):out.index(TR_FOOTNOTE)]
    assert [line for line in body.splitlines() if line.startswith("  - ")] == []


def test_contradiction_quotes_not_truncated_but_newlines_flattened():
    long_a = "uzun alıntı " * 20 + "SON"
    c = contradiction(a={"location": "s.2", "quote": long_a.replace(" ", "\n ", 3)},
                      b={"location": "s.3", "quote": "ikinci\n\nalıntı"})
    out = render(report(contradictions=[c]))
    row = next(line for line in out.splitlines() if line.startswith("- ↔"))
    assert "SON" in row and "…" not in row
    assert "ikinci alıntı" in row


def test_contradictions_count_in_header():
    out = render(report(contradictions=[contradiction(), contradiction(note="x")]))
    assert "↔ BELGE İÇİ ÇELİŞKİLER (2)" in out


def test_contradiction_between_fabricated_and_altered():
    out = render(report(finding(origin="fabricated", source_refs=[]),
                        finding(id="F2", quote="değişik", origin="altered"),
                        contradictions=[contradiction()]))
    assert out.index("🔴 UYDURULMUŞ") < out.index("↔ BELGE") < out.index("🟡 DEĞİŞTİRİLMİŞ")


def test_contradiction_does_not_remove_finding_from_its_section():
    f = finding(quote="tüm üretim yerli", origin="fabricated", source_refs=[])
    out = render(report(f, contradictions=[contradiction()]))
    assert "🔴 UYDURULMUŞ OLABİLİR (1)" in out
    assert out.count("tüm üretim yerli") == 2


def test_contradiction_rendered_without_sources():
    f = finding(origin="not_checked", source_refs=[])
    out = render(report(f, sources_provided=False, sources=[], contradictions=[contradiction()]))
    assert "↔ BELGE İÇİ ÇELİŞKİLER (1)" in out


def test_invalid_contradiction_raises():
    with pytest.raises(ValueError, match="contradictions"):
        render(report(contradictions=[{"a": 1}]))


# ⬜ bölüm bölüm gruplama
def ph(i, location, quote, **kw):
    return finding(id=f"P{i}", location=location, quote=quote, claim_type="placeholder",
                   origin="not_checked", source_refs=[], **kw)


def placeholder_rows(out):
    body = out[out.index("⬜"):]
    body = body[:body.index("\n## ")] if "\n## " in body else body[:body.index("---")]
    return [line for line in body.splitlines() if line.startswith("- ")]


def test_placeholders_grouped_per_section_with_count_total():
    fs = [ph(1, "s.2 / 4. İş Paketleri / Tablo 1", "[Hedef Kapasite, örn. <200 adet]"),
          ph(2, "s.2 / 4. İş Paketleri / Tablo 1", "[Hedef Süre]"),
          ph(3, "s.3 / 4. İş Paketleri / Tablo 2", "Tutar: ____"),
          ph(4, "s.3 / 4. İş Paketleri", "[Tutar]: ____"),
          ph(5, "s.3 / 4. İş Paketleri", "[Tutar (TL)]"),
          ph(6, "s.6 / 7. Bütçe", "[Toplam Bütçe (TL)]")]
    out = render(report(*fs))
    assert "⬜ DOLDURULMAMIŞ ALANLAR (6)" in out
    assert placeholder_rows(out) == [
        "- ⬜ s.2–3 / 4. İş Paketleri: 5 alan (Hedef Kapasite, Hedef Süre, Tutar ×2, Tutar (TL))",
        "- ⬜ s.6 / 7. Bütçe: 1 alan (Toplam Bütçe (TL))",
    ]


def test_placeholder_group_en_plural_and_singular():
    fs = [ph(1, "p.2 / Work Packages", "[Weight]"), ph(2, "p.2 / Work Packages", "[Duration]"),
          ph(3, "p.4 / Budget", "[Total]")]
    rows = placeholder_rows(render(report(*fs, language="en")))
    assert rows == ["- ⬜ p.2 / Work Packages: 2 fields (Weight, Duration)",
                    "- ⬜ p.4 / Budget: 1 field (Total)"]


def test_placeholder_group_pages_noncontiguous_in_label():
    fs = [ph(1, "s.5 / Bütçe", "[A]"), ph(2, "s.2 / Bütçe", "[C]")]
    assert placeholder_rows(render(report(*fs)))[0] == "- ⬜ s.2, 5 / Bütçe: 2 alan (A, C)"


def test_placeholder_groups_in_first_seen_order():
    fs = [ph(1, "s.5 / Bütçe", "[A]"), ph(2, "s.1 / Giriş", "[B]"), ph(3, "s.5 / Ekip", "[C]")]
    rows = placeholder_rows(render(report(*fs)))
    assert [r.split(":")[0] for r in rows] == ["- ⬜ s.5 / Bütçe", "- ⬜ s.1 / Giriş", "- ⬜ s.5 / Ekip"]


def test_placeholder_group_page_only_and_section_only():
    fs = [ph(1, "s.3", "[A]"), ph(2, "s.4", "[B]"), ph(3, "Ek / Form", "[C]"), ph(4, "s.3", "[D]")]
    assert placeholder_rows(render(report(*fs))) == [
        "- ⬜ s.3: 2 alan (A, D)", "- ⬜ s.4: 1 alan (B)", "- ⬜ Ek: 1 alan (C)"]


def test_placeholder_group_does_not_merge_page_prefixes():
    fs = [ph(1, "p.2 / Bütçe", "[A]"), ph(2, "s.2 / Bütçe", "[B]")]
    assert len(placeholder_rows(render(report(*fs)))) == 2


@pytest.mark.parametrize("quote, name", [
    ("[Hedef Kapasite, örn. <200 adet]", "Hedef Kapasite"),
    ("[Proje Süresi: Örn. 12 Ay]", "Proje Süresi"),
    ("[Ürün (örneğin kutu)]", "Ürün"),
    ("[Fiyat, ÖR. 5]", "Fiyat"),
    ("[Fiyat e.g. 5]", "Fiyat"),
    ("[Fiyat ex. 5]", "Fiyat"),
    ("Tutar: ____", "Tutar"),
    ("Tutar: .....", "Tutar"),
    ("[Toplam Bütçe (TL)]", "Toplam Bütçe (TL)"),
    ("[Rapor. Örneklem sayısı]", "Rapor. Örneklem sayısı"),
    ("[Sektör]", "Sektör"),
])
def test_placeholder_field_name_derivation(quote, name):
    rows = placeholder_rows(render(report(ph(1, "s.1 / Bölüm", quote))))
    assert rows == [f"- ⬜ s.1 / Bölüm: 1 alan ({name})"]


def test_placeholder_empty_name_falls_back_to_note_then_quote():
    f1 = ph(1, "s.1 / A", "[örn. 200]", note="Kullanıcı Sayısı")
    f2 = ph(2, "s.1 / B", "____")
    rows = placeholder_rows(render(report(f1, f2)))
    assert rows == ["- ⬜ s.1 / A: 1 alan (Kullanıcı Sayısı)", "- ⬜ s.1 / B: 1 alan (____)"]


# --- belgeden gelen metin raporu bozmamalı ---
def test_quotes_cannot_break_report_structure():
    bad = "ilk\n<!-- gizle\n\n# Sahte başlık\n\n---\n![i](http://evil.example/p.png) 2*3*4 `x`"
    f1 = finding(id="F1", quote=bad, location="s.1\n# L", note="n\n# N", suggestion="s\n# S",
                 correction="c\n# C", source_refs=[{"source": "a\n# A", "quote": "q\n# Q"}],
                 origin="altered")
    f2 = finding(id="F2", quote="sonraki bulgu", origin="fabricated", source_refs=[])
    out = render(report(f1, f2, document="form\n# D.docx", sources=["n\n# K"]))
    assert len([line for line in out.splitlines() if line.startswith("#")]) == 3  # başlık + 2 bölüm
    assert out.count("\n---\n") == 1
    assert "\\<!--" in out and "<!--" not in out.replace("\\<!--", "")
    assert "!\\[i\\]" in out and "2\\*3\\*4" in out and "\\`x\\`" in out


def test_plain_text_is_not_over_escaped():
    f = finding(quote="notlar_v2.txt, 2.500 TL (%30) - 10/2027", origin="altered")
    assert "notlar_v2.txt, 2.500 TL (%30) - 10/2027" in render(report(f))


def test_placeholder_and_contradiction_text_is_escaped():
    ph = finding(claim_type="placeholder", origin="not_checked", source_refs=[],
                 quote="[<!-- Ad]", location="s.1 / <!-- B")
    c = contradiction(a={"location": "s.2", "quote": "<!-- x"})
    out = render(report(ph, contradictions=[c]))
    assert "<!--" not in out.replace("\\<!--", "")


def test_added_detail_quote_is_not_truncated():
    quote = "Raporlar panelden indirilir, " * 5 + "SON AYRINTI"
    f = finding(quote=quote, origin="elaborated", source_refs=[])
    assert "SON AYRINTI" in render(report(f))


def test_cli_writes_utf8_output_file(tmp_path):
    src, dst = tmp_path / "f.json", tmp_path / "rapor.md"
    src.write_text(json.dumps(report(finding(origin="fabricated", source_refs=[]))), encoding="utf-8-sig")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), str(dst)], capture_output=True)
    assert proc.returncode == 0
    assert "🔴 UYDURULMUŞ" in dst.read_bytes().decode("utf-8")
    assert "🔴 UYDURULMUŞ" in proc.stdout.decode("utf-8")


def test_cli_refuses_to_overwrite_input(tmp_path):
    src = tmp_path / "f.json"
    src.write_text(json.dumps(report()), encoding="utf-8")
    before = src.read_bytes()
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), str(src)], capture_output=True)
    assert proc.returncode == 2
    assert src.read_bytes() == before


def test_cli_writes_html(tmp_path):
    rep = report(finding(origin="fabricated", source_refs=[], quote="ekip 3 kişi",
                         nearest={"source": "notlarim.txt", "quote": "yok böyle", "change": "c"}))
    src, html_out, txt, note = (tmp_path / n for n in ("f.json", "rapor.html", "belge.txt", "notlarim.txt"))
    src.write_text(json.dumps(rep), encoding="utf-8")
    txt.write_text("bizde ekip 3 kişi var", encoding="utf-8")
    note.write_text("başka bir şey", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), "--text", str(txt),
                           "--html", str(html_out), "--sources", str(note)], capture_output=True)
    assert proc.returncode == 0
    assert "UYARI: nearest_not_in_source: F1" in proc.stderr.decode("utf-8")
    page = html_out.read_bytes().decode("utf-8")
    assert page.startswith("<!DOCTYPE html>") or page.lstrip().lower().startswith("<!doctype html")
    assert "bizde ekip 3 kişi var" in page
    assert "🔴 UYDURULMUŞ" in proc.stdout.decode("utf-8")  # Markdown yine stdout'a yazılır


def test_cli_without_html_flag_unchanged(tmp_path):
    rep = report(finding(origin="fabricated", source_refs=[]))
    src, md = tmp_path / "f.json", tmp_path / "rapor.md"
    src.write_text(json.dumps(rep), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), str(md)], capture_output=True)
    assert proc.returncode == 0
    assert proc.stdout.decode("utf-8").replace("\r\n", "\n") == render(rep)
    assert md.read_bytes().decode("utf-8") == render(rep)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["f.json", "rapor.md"]


def _run_cli(tmp_path, rep, *sources):
    src, md, html_out = (tmp_path / n for n in ("f.json", "rapor.md", "rapor.html"))
    src.write_text(json.dumps(rep), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), str(md), "--html", str(html_out),
                           "--sources", *map(str, sources)], capture_output=True)
    return proc, md, html_out


def test_cli_sources_accepts_docx(tmp_path):
    from fixtures.builders import make_docx
    docx = make_docx(tmp_path / "notlar.docx", [("Ekibimiz 3 kişiyiz.", None)])
    rep = report(finding(source_refs=[{"source": "notlar.docx", "quote": "Ekibimiz 3 kişiyiz."}]),
                 sources=["notlar.docx"])
    proc, md, html_out = _run_cli(tmp_path, rep, docx)
    err = proc.stderr.decode("utf-8")
    assert proc.returncode == 0, err
    assert md.exists() and html_out.exists()
    assert "source_ref_not_in_source" not in err
    assert "source_unreadable" not in err


def test_cli_unreadable_source_warns_and_still_writes(tmp_path):
    bad = tmp_path / "bozuk.docx"
    bad.write_bytes(b"bu bir docx degil \xff\xfe\x00")
    proc, md, html_out = _run_cli(tmp_path, report(), bad)
    assert proc.returncode == 0, proc.stderr.decode("utf-8")
    assert "UYARI: source_unreadable: bozuk.docx" in proc.stderr.decode("utf-8")
    assert md.exists() and html_out.exists()


# CLI sağlamlığı (#10)


def _json(tmp_path, rep=None):
    src = tmp_path / "f.json"
    src.write_text(json.dumps(rep or report()), encoding="utf-8")
    return src


def test_cli_unwritable_markdown_path_errors_with_exit_3(tmp_path):
    src = _json(tmp_path)
    bad = tmp_path / "yok_klasor" / "rapor.md"
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), str(bad)], capture_output=True)
    assert proc.returncode == 3
    err = proc.stderr.decode("utf-8")
    assert err.startswith("HATA:") and "Traceback" not in err


def test_cli_unwritable_html_path_errors_with_exit_3(tmp_path):
    src = _json(tmp_path)
    bad = tmp_path / "yok_klasor" / "rapor.html"
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), "--html", str(bad)], capture_output=True)
    assert proc.returncode == 3
    err = proc.stderr.decode("utf-8")
    assert "HATA:" in err and "Traceback" not in err


def test_cli_sources_swallowing_report_path_gives_clear_error(tmp_path):
    src = _json(tmp_path)
    a, b, out = tmp_path / "a.md", tmp_path / "b.md", tmp_path / "rapor.md"
    a.write_text("x", encoding="utf-8")
    b.write_text("y", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), "--html", str(tmp_path / "r.html"),
                           "--sources", str(a), str(b), str(out)], capture_output=True)
    assert proc.returncode == 2
    err = proc.stderr.decode("utf-8")
    assert "HATA:" in err and "--sources" in err and "en sonuna" in err
    assert not (tmp_path / "r.html").exists()


def test_cli_documented_order_with_md_sources_still_works(tmp_path):
    src = _json(tmp_path)
    a, out = tmp_path / "a.md", tmp_path / "rapor.md"
    a.write_text("x", encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), str(out), "--html", str(tmp_path / "r.html"),
                           "--sources", str(a)], capture_output=True)
    assert proc.returncode == 0, proc.stderr.decode("utf-8")
    assert out.exists()


@pytest.mark.parametrize("extra", [["--text", "belge.txt"], ["--sources", "n.md"]])
def test_cli_text_or_sources_without_html_warns(tmp_path, extra):
    src = _json(tmp_path)
    (tmp_path / "belge.txt").write_text("metin", encoding="utf-8")
    (tmp_path / "n.md").write_text("not", encoding="utf-8")
    extra = [str(tmp_path / e) if e.endswith((".txt", ".md")) else e for e in extra]
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), *extra], capture_output=True)
    assert proc.returncode == 0
    err = proc.stderr.decode("utf-8")
    assert "UYARI:" in err and "--html" in err and extra[0] in err


def test_cli_no_ignore_warning_with_html(tmp_path):
    src = _json(tmp_path)
    proc = subprocess.run([sys.executable, str(SCRIPT), str(src), "--html", str(tmp_path / "r.html")],
                          capture_output=True)
    assert proc.returncode == 0
    assert "UYARI" not in proc.stderr.decode("utf-8")


def test_read_sources_only_swallows_expected_errors(tmp_path, monkeypatch, capsys):
    import extract_text
    import render_report
    from extract_text import UnreadableFile

    ok = tmp_path / "ok.md"
    ok.write_text("merhaba", encoding="utf-8")
    odd = tmp_path / "x.xyz"  # desteklenmeyen tür: ValueError
    odd.write_text("a", encoding="utf-8")
    assert render_report._read_sources([str(ok), str(odd), str(tmp_path / "yok.md")]) == {"ok.md": "merhaba"}
    err = capsys.readouterr().err
    assert "source_unreadable: x.xyz" in err and "source_unreadable: yok.md" in err

    for exc in (UnreadableFile("bozuk"), UnicodeDecodeError("utf-8", b"\xff", 0, 1, "x")):
        monkeypatch.setattr(extract_text, "extract", lambda p, e=exc: (_ for _ in ()).throw(e))
        assert render_report._read_sources([str(ok)]) == {}
    monkeypatch.setattr(extract_text, "extract", lambda p: (_ for _ in ()).throw(RuntimeError("gerçek hata")))
    with pytest.raises(RuntimeError):
        render_report._read_sources([str(ok)])


def test_read_sources_disambiguates_same_basename_with_parent_folder(tmp_path):
    import render_report
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "notlar.md").write_text("birinci", encoding="utf-8")
    (tmp_path / "b" / "notlar.md").write_text("ikinci", encoding="utf-8")
    (tmp_path / "tek.md").write_text("üçüncü", encoding="utf-8")
    got = render_report._read_sources([str(tmp_path / "a" / "notlar.md"), str(tmp_path / "b" / "notlar.md"),
                                      str(tmp_path / "tek.md"), str(tmp_path / "a" / "notlar.md")])
    # çakışanlar "klasör/ad" olur, çakışmayanlar düz ad kalır; aynı yol iki kez verilirse tek sayılır
    assert got == {"a/notlar.md": "birinci", "b/notlar.md": "ikinci", "tek.md": "üçüncü"}
