import json
import re
from pathlib import Path

from render_html import (KIND_ORDER, build_html, check_sources, headline, locate, own_ratio,
                         summary_line, to_check, word_diff)
from test_findings import contradiction, finding, report
from test_render import TR_BANNER

ASSETS = Path(__file__).resolve().parents[1] / "assets"
EVIL = "</script><img src=x onerror=1>"
DATA_RE = re.compile(r'<script type="application/json" id="data">(.*?)</script>', re.S)


def embedded(html_text):
    """Gömülü JSON'u ayrıştırır (düzen/regex ile değil, veriyle doğrulama)."""
    return json.loads(DATA_RE.search(html_text).group(1))


def fab(fid, quote, **kw):
    return finding(id=fid, quote=quote, origin="fabricated", source_refs=[], **kw)


# ---------------------------------------------------------------- locate

def test_locate_finds_whitespace_normalized():
    text = "Giriş\nekip\n3   kişi çalışacak"
    spans, unfound = locate(text, [finding(quote="ekip 3 kişi")], [])
    assert unfound == []
    assert len(spans) == 1
    assert text[spans[0].start:spans[0].end] == "ekip\n3   kişi"
    assert spans[0].ids == ["F1"]


def test_locate_reports_unfound():
    text = "ekip 3 kişi çalışacak"
    findings = [finding(id="F1", quote="ekip 3 kişi"), finding(id="F2", quote="ekip 4 kişi")]
    spans, unfound = locate(text, findings, [])
    assert unfound == ["F2"]
    assert [s.ids for s in spans] == [["F1"]]


def test_locate_unfound_contradiction_side_keeps_it_listed():
    text = "tüm üretim yerli olacak"
    spans, unfound = locate(text, [], [contradiction()])  # b tarafı metinde yok
    assert unfound == ["C1"]
    assert [s.ids for s in spans] == [["C1"]]


def test_locate_overlapping_spans():
    text = "Bütçe 5 milyon TL ve 3 kişi ile; ekip aaa bbb ccc ddd"
    findings = [
        finding(id="F1", quote="5 milyon TL ve 3 kişi", origin="sourced"),
        fab("F2", "milyon TL"),
        finding(id="F3", quote="3 kişi", origin="altered"),
        finding(id="F4", quote="aaa bbb ccc", origin="sourced"),
        finding(id="F5", quote="ccc ddd", origin="sourced"),  # F4 ile kısmen çakışır
    ]
    spans, unfound = locate(text, findings, [])
    assert unfound == []
    assert len(spans) == 2
    outer, tail = spans
    # uzun olan sınırı belirler, en ağır hüküm (fabricated) rengi belirler
    assert text[outer.start:outer.end] == "5 milyon TL ve 3 kişi"
    assert outer.ids == ["F1", "F2", "F3"]
    assert outer.kind == "fabricated"
    assert text[tail.start:tail.end] == "aaa bbb ccc"
    assert tail.ids == ["F4", "F5"]
    assert tail.kind == "sourced"
    assert outer.end <= tail.start  # hiçbir span diğerinin ortasından kesilmez


def test_locate_merges_contradiction_by_severity():
    text = "tüm üretim yerli ve çip ithal edilecek"
    findings = [finding(id="F1", quote="tüm üretim yerli", origin="sourced")]
    spans, _ = locate(text, findings, [contradiction()])
    first = spans[0]
    assert sorted(first.ids) == ["C1", "F1"]
    assert first.kind == "contradiction"
    assert KIND_ORDER.index("contradiction") < KIND_ORDER.index("sourced")


def test_locate_first_occurrence_only():
    text = "ekip 3 kişi. Sonra yine ekip 3 kişi denildi."
    spans, unfound = locate(text, [finding(quote="ekip 3 kişi")], [])
    assert unfound == []
    assert [(s.start, s.end) for s in spans] == [(0, 11)]


# ---------------------------------------------------------------- oran, başlık

def test_own_ratio_counts_only_own_claims():
    rep = report(
        finding(id="F1", origin="sourced"),
        finding(id="F2", quote="b", origin="sourced"),
        finding(id="F3", quote="c", origin="altered"),
        fab("F4", "d"),
        finding(id="F5", quote="e", origin="not_checked", source_refs=[], world="verified",
                web_sources=["https://example.org/a"]),
        finding(id="F6", quote="f", claim_type="placeholder", origin="not_checked", source_refs=[]),
    )
    assert own_ratio(rep) == (2, 4)


def test_own_ratio_none_when_denominator_zero():
    rep = report(finding(id="F6", quote="f", claim_type="placeholder", origin="not_checked", source_refs=[]))
    assert own_ratio(rep) is None


def test_no_sources_hides_ratio():
    rep = report(finding(origin="not_checked", source_refs=[], world="not_found"),
                 sources_provided=False, sources=[])
    assert own_ratio(rep) is None
    html_text = build_html(rep, text="ekip 3 kişi")
    assert '"ratio":null' in html_text
    data = embedded(html_text)
    assert data["ratio"] is None
    assert data["banner"] == TR_BANNER
    assert data["summary"] is None
    assert all(f["nearest"] is None for f in data["findings"].values())


def test_headline_clean():
    assert headline(report(finding(origin="sourced"))) == "Temiz görünüyor"
    assert headline(report(finding(origin="sourced"), language="en")) == "Looks clean"


def test_headline_counts_unique():
    f = finding(id="F1", quote="bayilere 2 yıl garanti veririz", claim_type="commitment",
                origin="fabricated", source_refs=[])
    c = contradiction(a={"location": "s.1", "quote": "bayilere 2 yıl garanti veririz"},
                      b={"location": "s.4", "quote": "garanti verilmez"})
    rep = report(f, contradictions=[c])
    assert to_check(rep) == ["F1"]  # taahhüt ve çelişki aynı bulguyu sayar
    assert headline(rep) == "1 yere bakman lazım"
    assert headline({**rep, "language": "en"}) == "1 things to check"


def test_to_check_orphan_contradiction_counts_by_id():
    rep = report(finding(origin="sourced"), contradictions=[contradiction()])
    assert to_check(rep) == ["C1"]


def test_summary_line_tr_en():
    rep = report(
        finding(id="F1", quote="a", claim_type="commitment", origin="fabricated", source_refs=[]),
        finding(id="F2", quote="b", origin="altered"),
    )
    assert summary_line(rep) == "→ 1 taahhüdü sen vermemişsin, 1 bilgi değişmiş. Önce bunlara bak."
    assert summary_line({**rep, "language": "en"}) == \
        "→ 1 commitment(s) you didn't make, 1 detail(s) changed. Check these first."
    clean = report(finding(origin="sourced"))
    assert summary_line(clean) == "→ Kaynaklarınla uyumlu görünüyor."
    assert summary_line({**clean, "language": "en"}) == "→ Matches your sources."


def test_summary_line_not_reassuring_when_something_to_check():
    rep = report(finding(origin="sourced", world="false", correction="x"))
    assert to_check(rep)
    assert "uyumlu" not in summary_line(rep)
    assert summary_line(rep) == "→ Önce işaretli yerlere bak."
    assert summary_line({**rep, "language": "en"}) == "→ Check the marked items first."


def test_summary_line_without_sources():
    rep = report(finding(origin="not_checked", source_refs=[]), sources_provided=False, sources=[])
    assert summary_line(rep) == "→ Kaynak verilmedi: yalnızca web kontrolü yapıldı."
    assert summary_line({**rep, "language": "en"}) == "→ No sources given: web check only."


def test_headline_without_sources_not_clean():
    rep = report(finding(origin="not_checked", source_refs=[]), sources_provided=False, sources=[])
    assert headline(rep) == "Kaynak kontrolü yapılamadı"
    assert headline({**rep, "language": "en"}) == "Source check not possible"


# ---------------------------------------------------------------- word_diff

def test_word_diff_marks_both_sides():
    assert word_diff("ekip 3 kişi çalışır", "ekip 30 kişi çalışır") == [
        ("same", "ekip"), ("del", "3"), ("ins", "30"), ("same", "kişi çalışır")]
    assert word_diff("a b", "a b") == [("same", "a b")]


# ---------------------------------------------------------------- check_sources

def nearest_report(near_quote="3 kişiyiz", source="notlarim.txt"):
    return report(fab("F3", "ekip 30 kişi",
                      nearest={"source": source, "quote": near_quote, "change": "3 → 30"}))


def test_check_sources_drops_missing_nearest():
    drop, warnings, lines = check_sources(nearest_report("hiç geçmeyen cümle"),
                                          {"notlarim.txt": "ilk satır\nekip 3 kişiyiz\n"})
    assert drop == {"F3"}
    assert warnings == ["UYARI: nearest_not_in_source: F3"]
    assert "F3:nearest" not in lines


def test_check_sources_line_numbers():
    files = {"C:/klasor/notlarim.txt": "bir\niki\nekip   3\nkişiyiz burada\n"}
    rep = report(
        finding(id="F1", quote="x", source_refs=[{"source": "notlarim.txt", "quote": "ekip 3 kişiyiz"}]),
        fab("F3", "y", nearest={"source": "notlarim.txt", "quote": "iki", "change": "c"}),
    )
    drop, warnings, lines = check_sources(rep, files)
    assert drop == set() and warnings == []
    assert lines == {"F1:0": 3, "F3:nearest": 2}  # source_ref 0 tabanlı anahtar, satır 1 tabanlı


def test_check_sources_warns_once_per_finding_for_missing_ref():
    refs = [{"source": "notlarim.txt", "quote": "yok bir"}, {"source": "notlarim.txt", "quote": "yok iki"}]
    drop, warnings, _ = check_sources(report(finding(source_refs=refs)), {"notlarim.txt": "baska"})
    assert drop == set()
    assert warnings == ["UYARI: source_ref_not_in_source: F1"]


def test_check_sources_skips_chat_source():
    rep = report(
        finding(id="F1", source_refs=[{"source": "bu sohbet", "quote": "3 kişiyiz"}]),
        fab("F3", "q", nearest={"source": "bu sohbet", "quote": "olmayan", "change": "c"}),
    )
    assert check_sources(rep, {"notlarim.txt": "başka şey"}) == (set(), [], {})


# ---------------------------------------------------------------- build_html

def test_html_escapes_document_text():
    doc = f'Biz "ekip" & {EVIL} 3 kişi'
    src = f'not: "3 kişiyiz" & {EVIL}'
    rep = report(
        fab("F1", EVIL, nearest={"source": "notlarim.txt", "quote": EVIL, "change": f"<b>{EVIL}</b>"}),
        document="<script>x</script>.docx",
    )
    html_text = build_html(rep, text=doc, sources={"notlarim.txt": src})
    assert "</script><img" not in html_text
    template = (ASSETS / "report.html").read_text(encoding="utf-8")
    assert html_text.count("<script") == template.count("<script")
    assert "<script>x</script>" not in html_text
    data = embedded(html_text)
    assert data["text"] == doc
    assert data["findings"]["F1"]["quote"] == EVIL
    assert data["findings"]["F1"]["nearest"]["quote"] == EVIL


def test_html_no_external_urls():
    url = "https://example.org/kaynak"
    rep = report(finding(id="F1", quote="yanlış D", origin="not_checked", source_refs=[],
                         world="false", web_sources=[url], correction="doğrusu"))
    html_text = build_html(rep, text="yanlış D")
    found = set(re.findall(r"https?://[^\s\"'<>)\\]+", html_text))
    assert found <= {url}
    assert url in html_text
    assert "src=" not in html_text.replace("src=x", "")  # dış kaynak yüklemesi yok


def test_html_has_csp():
    html_text = build_html(report(), text="ekip 3 kişi")
    csp = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
           "font-src data:; img-src data:")
    assert f'http-equiv="Content-Security-Policy" content="{csp}"' in html_text


def test_build_html_without_text():
    rep = report(finding(), fab("F2", "uydurma"), contradictions=[contradiction()])
    data = embedded(build_html(rep))
    assert data["text"] is None
    assert data["spans"] == [] and data["unfound"] == []
    assert set(data["findings"]) == {"F1", "F2"}
    assert [c["id"] for c in data["contradictions"]] == ["C1"]
    assert data["headline"] == "2 yere bakman lazım"


def test_build_html_rejects_invalid_report():
    import pytest
    with pytest.raises(ValueError):
        build_html(report(finding(origin="sourced", source_refs=[])))


def test_narrow_layout_notes_do_not_overflow_side():
    # Dar ekranda .side yüksekliği auto; .notes flex-basis 0 kalırsa kartlar panelden taşar (#15).
    css = (Path(__file__).resolve().parent.parent / "assets" / "report.css").read_text(encoding="utf-8")
    narrow = css[css.index("@media (max-width:899px)"):]
    narrow = narrow[: narrow.index("\n}\n")]
    assert ".notes{flex:none" in narrow.replace(" ", "")


# ---------------------------------------------------------------- aynı adlı kaynaklar (#10)

def _ref(source, quote):
    return finding(source_refs=[{"source": source, "quote": quote}])


def test_check_sources_plain_name_matches_any_disambiguated_file():
    files = {"a/notlar.md": "birinci dosya\nekip 3 kişi", "b/notlar.md": "ikinci dosya"}
    # bulgudaki düz "notlar.md" hangisi olduğunu söylemez: alıntı herhangi birinde varsa bulunmuş sayılır
    _, warnings, lines = check_sources(report(_ref("notlar.md", "ekip 3 kişi")), files)
    assert warnings == [] and lines == {"F1:0": 2}
    _, warnings, _ = check_sources(report(_ref("notlar.md", "hiçbirinde yok")), files)
    assert warnings == ["UYARI: source_ref_not_in_source: F1"]


def test_check_sources_qualified_name_matches_only_that_file():
    files = {"a/notlar.md": "birinci dosya", "b/notlar.md": "ekip 3 kişi"}
    _, warnings, _ = check_sources(report(_ref("a/notlar.md", "ekip 3 kişi")), files)
    assert warnings == ["UYARI: source_ref_not_in_source: F1"]
    _, warnings, lines = check_sources(report(_ref("b/notlar.md", "ekip 3 kişi")), files)
    assert warnings == [] and lines == {"F1:0": 1}


def test_check_sources_unqualified_files_unchanged():
    _, warnings, lines = check_sources(report(_ref("C:\\x\\notlarim.txt", "3 kişiyiz")),
                                       {"notlarim.txt": "biz 3 kişiyiz"})
    assert warnings == [] and lines == {"F1:0": 1}


def test_print_css_decoration_shorthand_does_not_reset_thickness():
    css = (ASSETS / "report.css").read_text(encoding="utf-8")
    block = css[css.index("@media print"):]
    # "text-decoration:" kısaltması kalınlığı sıfırlar; .c'deki 1.5px ezilir, kesikli/dalgalı çizgi incelir
    assert not re.search(r"\.c\.k-[^{]*\{[^}]*text-decoration:", block)
    for kind, style in (("false", "wavy"), ("not_found", "dashed"), ("contradiction", "double")):
        rule = re.search(r"\.c\.k-%s[^{]*\{([^}]*)\}" % kind, block).group(1)
        assert f"text-decoration-style:{style}" in rule


# ---------------------------------------------------------------- yer tutucu etiket sanılmasın (#10)

def test_lone_placeholder_line_is_not_a_section_label():
    ph = finding(id="F1", quote="[Şirket Adı]", claim_type="placeholder", origin="not_checked", source_refs=[])
    data = embedded(build_html(report(ph), "[s.1 | Giriş]\n[Şirket Adı]\nmetin"))
    # JS yalnızca satır başı-sonu [..] olanları bölüm etiketi sayar; yer tutucu metni hariç tutulur
    assert data["not_labels"] == ["Şirket Adı"]


def test_not_labels_empty_without_placeholders():
    assert embedded(build_html(report(finding()), "metin"))["not_labels"] == []


def test_js_skips_labels_listed_in_not_labels():
    js = (ASSETS / "report.js").read_text(encoding="utf-8")
    assert "D.not_labels" in js
