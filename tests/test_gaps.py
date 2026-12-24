import json
import subprocess
import sys
from pathlib import Path

from gaps import parts, table_quotes, untouched, unused_sources
from findings import validate
from render_html import build_html
from render_report import render

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
FILLER = " ".join(["kelime"] * 20)


def finding(quote, fid="F1", **kw):
    return {"id": fid, "location": "x", "quote": quote, "claim_type": "other", "origin": "sourced",
            "source_refs": [{"source": "notlar.txt", "quote": "q"}], "world": None, "web_sources": [],
            "correction": None, "note": "", "suggestion": "", **kw}


def report(findings=(), contradictions=(), **kw):
    return {"document": "d.md", "language": "tr", "sources_provided": True, "sources": ["notlar.txt"],
            "findings": list(findings), "contradictions": list(contradictions), **kw}


TEXT = f"[1. Ekip]\nEkip dört kişidir. {FILLER}\n\n[2. Bütçe]\nToplam 480 TL. {FILLER}\n\n[3. Boş]\nkısa\n"


def test_parts_follow_markers_and_split_long_sections():
    assert [(p.label, p.first) for p in parts(TEXT)] == [("1. Ekip", 2), ("2. Bütçe", 5), ("3. Boş", 8)]
    long = "\n".join([" ".join(["a"] * 100)] * 6)
    assert [(p.first, p.last) for p in parts(long)] == [(1, 2), (3, 4), (5, 6)]


def test_untouched_uses_findings_contradictions_and_table():
    names = lambda *a, **k: [n for n, _ in untouched(report(*a, **k), TEXT, k.pop("table", ""), [])]  # noqa: E731
    assert names() == ["1. Ekip (satır 2)", "2. Bütçe (satır 5)"]  # çok kısa bölüm listelenmez
    assert names([finding("Ekip dört kişidir.")]) == ["2. Bütçe (satır 5)"]
    side = {"location": "x", "quote": "Toplam 480 TL."}
    assert names([], [{"a": side, "b": side, "note": ""}]) == ["1. Ekip (satır 2)"]
    left = untouched(report(), TEXT, '| Ekip | s.1: "Ekip dört kişidir" | evet |', [])
    assert [n for n, _ in left] == ["2. Bütçe (satır 5)"]


def test_rechecked_places_are_not_listed_again():
    done = [{"place": "2. Bütçe (satır 5)", "result": "Yalnızca genel anlatım."}]
    assert [n for n, _ in untouched(report(rechecked=done), TEXT, "", [])] == ["1. Ekip (satır 2)"]


def test_table_quotes_split_ellipsis_and_drop_short():
    assert table_quotes('"Ay 0–3: ilk sürüm … yazılır ve denenir"; “kısa”; «uzunca bir ifade»') == [
        "Ay 0–3: ilk sürüm", "yazılır ve denenir", "uzunca bir ifade"]


def test_unused_sources():
    near = finding("x", "F2", origin="fabricated", source_refs=[],
                   nearest={"source": "b.md", "quote": "q", "change": "c"})
    assert unused_sources(report([finding("y"), near]), ["k/notlar.txt", "k/b.md", "k/c.pdf"]) == ["k/c.pdf"]


def test_validate_rechecked():
    assert validate(report([finding("x")], rechecked=[{"place": "satır 1", "result": "boş"}])) == []
    for bad in ("x", [{}], [{"place": "satır 1", "result": " "}]):
        assert any("rechecked" in e for e in validate(report([finding("x")], rechecked=bad)))


def test_reports_separate_checked_from_unseen_and_escape():
    r = report([finding("x")], rechecked=[{"place": "satır 1", "result": "<b>tablo</b> başlığı"}])
    md = render(r, ["satır 9"])
    assert "BULGU ÇIKMAYAN YERLER (2)" in md
    assert "satır 9: dönüp bakıldığı belirtilmedi" in md
    assert "sorun olmadığını kanıtlamaz" in md
    page = build_html(r, "x", None, ["satır 9"])
    assert "<b>satır 1</b>: &lt;b&gt;tablo&lt;/b&gt; başlığı" in page and "satır 9" in page
    assert "BULGU ÇIKMAYAN" not in render(report([finding("x")]))


def test_cli_and_render_warn_only_for_long_documents(tmp_path):
    (tmp_path / "f.json").write_text(json.dumps(report([finding("Ekip dört kişidir.")])), encoding="utf-8")
    long = TEXT + "\n[4. Uzun]\n" + "\n".join([" ".join(["söz"] * 200)] * 8)
    (tmp_path / "kisa.txt").write_text(TEXT, encoding="utf-8")
    (tmp_path / "uzun.txt").write_text(long, encoding="utf-8")

    def run(script, *args):
        return subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / script), "f.json", *args],
                              cwd=tmp_path, capture_output=True, encoding="utf-8")

    listed = run("gaps.py", "--text", "kisa.txt")
    assert listed.returncode == 1
    assert "2. Bütçe (satır 5)" in listed.stdout
    assert "not_rechecked" not in run("render_report.py", "r.md", "--text", "kisa.txt", "--html", "r.html").stderr
    out = run("render_report.py", "r.md", "--text", "uzun.txt", "--html", "r.html")
    assert out.returncode == 0 and "UYARI: not_rechecked: 2. Bütçe (satır 5)" in out.stderr
    assert run("gaps.py", "--text", "yok.txt").returncode == 2
