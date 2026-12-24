"""findings.json'dan sabit sıralı Markdown rapor basar.

Kullanım: python scripts/render_report.py findings.json [rapor.md]
                [--text metin.txt] [--html rapor.html] [--sources dosya ...]

Raporu ekrana basar; ikinci argüman verilirse UTF-8 dosya olarak da yazar.
(PowerShell 5.1'de ">" dosyayı UTF-16 yazıp karakterleri bozduğu için.)
--html verilirse tek dosyalık HTML rapor da yazılır (render_html.build_html);
--text belgenin çıkarılmış metni, --sources kaynak dosyaları (alıntı ve satır
kontrolü için). Kaynak kontrolü uyarıları stderr'e basılır.

Her bulgu raporda yalnızca bir kez, öncelik sırasında ilk denk geldiği
bölümde çıkar: Taahhütler > ⬜ > 🔴 > ↔ > 🟡 > ❌ > ❓ > ✅ > ➕ > ⚪ > 🟢
(↔ belge içi çelişkiler findings'ten bağımsızdır; ayrı listeden basılır, bulgular
kendi bölümünde de görünmeye devam eder. ⬜ alanları bölüm bölüm gruplanır.)
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from findings import validate  # noqa: E402

SECTIONS = ("commitments", "placeholder", "fabricated", "contradictions", "altered", "false", "not_found",
            "verified", "elaborated", "not_checked", "sourced")
SHORT_SECTIONS = ("elaborated", "not_checked", "sourced")

TEXT = {
    "tr": {
        "title": "KAYNAK KONTROL RAPORU — {document}",
        "sources": "Kaynaklar: {sources}",
        "no_sources": "(yok)",
        "banner": "⚠️ Kaynak verilmedi: uydurma kontrolü yapılamadı, sadece web doğrulaması yapıldı.",
        "footnote": 'Not: 🟢 "doğru" demek değil, "kaynağın var" demek.',
        "headers": {
            "commitments": "⚠️ TAAHHÜTLER ({n}) — göndermeden önce mutlaka bak",
            "placeholder": "⬜ DOLDURULMAMIŞ ALANLAR ({n})",
            "fabricated": "🔴 UYDURULMUŞ OLABİLİR ({n})",
            "contradictions": "↔ BELGE İÇİ ÇELİŞKİLER ({n})",
            "altered": "🟡 DEĞİŞTİRİLMİŞ ({n})",
            "false": "❌ WEB'DE YANLIŞ ÇIKTI ({n})",
            "not_found": "❓ DOĞRULANAMADI ({n})",
            "verified": "✅ DOĞRULANDI ({n})",
            "elaborated": "➕ EKLENMİŞ AYRINTILAR ({n})",
            "not_checked": "⚪ KONTROL EDİLEMEDİ ({n})",
            "sourced": "🟢 KAYNAKLI ({n})",
        },
        "source": "Kaynak",
        "web": "Web",
        "correction": "Doğrusu",
        "suggestion": "Öneri",
        "field_one": "alan",
        "field_many": "alan",
        "coverage": "🔎 BULGU ÇIKMAYAN YERLER ({n})",
        "coverage_left": "dönüp bakıldığı belirtilmedi, kendin oku",
        "coverage_hint": "Buradan bulgu ya da alıntı çıkmadı. Açıklamalar skill'in kendi notudur; "
                         "sorun olmadığını kanıtlamaz.",
    },
    "en": {
        "title": "SOURCE CHECK REPORT — {document}",
        "sources": "Sources: {sources}",
        "no_sources": "(none)",
        "banner": "⚠️ No sources provided: fabrication check skipped, web verification only.",
        "footnote": 'Note: 🟢 means "you have a source for it", not "it is true".',
        "headers": {
            "commitments": "⚠️ COMMITMENTS ({n}) — review before you send",
            "placeholder": "⬜ UNFILLED FIELDS ({n})",
            "fabricated": "🔴 POSSIBLY FABRICATED ({n})",
            "contradictions": "↔ INTERNAL CONTRADICTIONS ({n})",
            "altered": "🟡 ALTERED ({n})",
            "false": "❌ FALSE (WEB CHECK) ({n})",
            "not_found": "❓ NOT VERIFIED ({n})",
            "verified": "✅ VERIFIED ({n})",
            "elaborated": "➕ ADDED DETAILS ({n})",
            "not_checked": "⚪ NOT CHECKED ({n})",
            "sourced": "🟢 SOURCED ({n})",
        },
        "source": "Source",
        "web": "Web",
        "correction": "Correction",
        "suggestion": "Suggestion",
        "field_one": "field",
        "field_many": "fields",
        "coverage": "🔎 PLACES WITH NO FINDINGS ({n})",
        "coverage_left": "no second look recorded, read it yourself",
        "coverage_hint": "Nothing was flagged or quoted here. The remarks are the skill's own notes; "
                         "they don't prove there is no problem.",
    },
}

ORIGIN_MARK = {"fabricated": "🔴", "altered": "🟡", "sourced": "🟢", "elaborated": "➕",
               "not_checked": ""}
WORLD_MARK = {None: "", "false": "❌", "not_found": "❓", "verified": "✅"}
SHORT_QUOTE = 60


def _section(f: dict) -> str:
    if f["claim_type"] == "commitment":
        return "commitments"
    if f["claim_type"] == "placeholder":
        return "placeholder"
    if f["origin"] in ("fabricated", "altered"):
        return f["origin"]
    if f["world"] is not None:
        return f["world"]
    return f["origin"]  # elaborated, sourced ya da not_checked


def _marks(f: dict) -> str:
    if f["claim_type"] == "placeholder":
        return "⬜"
    return (ORIGIN_MARK[f["origin"]] + WORLD_MARK[f["world"]]) or "⚪"


def _flat(text: str) -> str:
    return " ".join(text.split())


# Yalnızca Markdown/HTML olarak çalışabilecek karakterler; "notlar_v2" gibi
# kelime içi ve "____" gibi boşluk çizgileri biçimlendirme yapmadığı için kalır.
_MD_SPECIAL = re.compile(r"[\\`*~<\[\]]|(?<!\w)_+(?=[^\W_])|(?<=[^\W_])_+(?!\w)|&(?=#?\w+;)")


def _md(text: str) -> str:
    """Belgeden gelen metni rapora güvenle koyar: tek satır, biçimlendirme yok."""
    return _MD_SPECIAL.sub(lambda m: "".join("\\" + c for c in m.group()), _flat(text))


def _short(text: str) -> str:
    text = _flat(text)
    return text if len(text) <= SHORT_QUOTE else text[:SHORT_QUOTE].rstrip() + "…"


def _detail_row(f: dict, t: dict) -> list[str]:
    lines = [f'- {_marks(f)} **{_md(f["location"])}** — "{_md(f["quote"])}"']
    for ref in f["source_refs"] or []:
        lines.append(f'  - {t["source"]}: {_md(ref["source"])}: "{_md(ref["quote"])}"')
    if f["web_sources"]:
        lines.append(f'  - {t["web"]}: ' + ", ".join(f["web_sources"]))
    if f["correction"]:
        lines.append(f'  - {t["correction"]}: {_md(f["correction"])}')
    if f["note"]:
        lines.append(f'  - {_md(f["note"])}')
    if f["suggestion"]:
        lines.append(f'  - {t["suggestion"]}: {_md(f["suggestion"])}')
    return lines


def _short_row(f: dict) -> list[str]:
    # ➕ yan yana duran ayrıntıları tek bulguda toplar; kısaltılırsa sondakiler kaybolur
    quote = f["quote"] if f["origin"] == "elaborated" else _short(f["quote"])
    return [f'- {_marks(f)} {_md(f["location"])} — "{_md(quote)}"']


def _contradiction_row(c: dict) -> list[str]:
    a, b = c["a"], c["b"]
    lines = [f'- ↔ **{_md(a["location"])}** — "{_md(a["quote"])}" ↔ '
             f'**{_md(b["location"])}** — "{_md(b["quote"])}"']
    if c["note"].strip():
        lines.append(f'  - {_md(c["note"])}')
    return lines


PAGE_PART = re.compile(r"^([sp])\.\s*(\d+)$", re.IGNORECASE)
EXAMPLE_MARK = re.compile(r"(?<!\w)(?:örneğin|örn|ör|e\.g|ex)(?!\w)\.?", re.IGNORECASE)


def _field_name(f: dict) -> str:
    """Placeholder bulgusunun quote'undan kısa alan adını türetir."""
    quote = _flat(f["quote"])
    name = quote.replace("[", "").replace("]", "")
    name = re.sub(r"_+|\.{2,}", " ", name)
    if (m := EXAMPLE_MARK.search(name)):
        name = name[:m.start()]
    name = name.strip(" ,:;")
    # yalnızca eşleşmemiş parantezleri at; "(TL)" gibi anlamlı kapanışa dokunma
    while name.endswith("(") or name.startswith(")") or (
            name.endswith(")") and name.count(")") > name.count("(")):
        name = name[:-1] if name.endswith(("(", ")")) else name[1:]
        name = name.strip(" ,:;")
    while name.startswith("(") and name.count("(") > name.count(")"):
        name = name[1:].strip(" ,:;")
    return name or _flat(f["note"] or "") or quote


def _group_key(location: str) -> tuple:
    """(sayfa öneki, bölüm, sayfa) — sayfa yalnızca bölümsüz konumda anahtara girer."""
    parts = [p.strip() for p in location.split(" / ")]
    m = PAGE_PART.match(parts[0])
    page, rest = (int(m.group(2)), parts[1:]) if m else (None, parts)
    prefix = m.group(1).lower() if m else None
    section = rest[0] if rest else None
    return (prefix, section, page if section is None else None), page


def _page_label(prefix: str, pages: list[int]) -> str:
    runs: list[list[int]] = []
    for p in sorted(set(pages)):
        if runs and p == runs[-1][-1] + 1:
            runs[-1].append(p)
        else:
            runs.append([p])
    return f"{prefix}." + ", ".join(
        str(r[0]) if len(r) == 1 else f"{r[0]}–{r[-1]}" for r in runs)


def _placeholder_rows(items: list[dict], t: dict) -> list[str]:
    groups: dict[tuple, dict] = {}
    for f in items:
        key, page = _group_key(f["location"])
        g = groups.setdefault(key, {"pages": [], "names": {}})
        if page is not None:
            g["pages"].append(page)
        name = _field_name(f)
        g["names"][name] = g["names"].get(name, 0) + 1

    rows = []
    for (prefix, section, _), g in groups.items():
        label = _page_label(prefix, g["pages"]) if g["pages"] else ""
        if section:
            label = f"{label} / {section}" if label else section
        total = sum(g["names"].values())
        word = t["field_one"] if total == 1 else t["field_many"]
        names = ", ".join(n if c == 1 else f"{n} ×{c}" for n, c in g["names"].items())
        rows.append(f"- ⬜ {_md(label)}: {total} {word} ({_md(names)})")
    return rows


def coverage_rows(report: dict, left: list[str]) -> list[tuple[str, str]]:
    """(yer, sonuç): dönüp bakılan yerler ve bakıldığı belirtilmeyenler ayrı ayrı görünür."""
    unseen = TEXT[report["language"]]["coverage_left"]
    return ([(name, unseen) for name in left]
            + [(r["place"], r["result"]) for r in report.get("rechecked", [])])


def render(report: dict, left: list[str] | None = None) -> str:
    errors = validate(report)
    if errors:
        raise ValueError("Geçersiz findings: " + "; ".join(errors))

    t = TEXT[report["language"]]
    grouped: dict[str, list[dict]] = {name: [] for name in SECTIONS}
    for f in report["findings"]:
        grouped[_section(f)].append(f)

    sources = ", ".join(_md(s) for s in report["sources"]) or t["no_sources"]
    out = [f'# {t["title"].format(document=_md(report["document"]))}', "",
           t["sources"].format(sources=sources), ""]
    if not report["sources_provided"]:
        out += [f'> {t["banner"]}', ""]

    grouped["contradictions"] = report["contradictions"]
    for name in SECTIONS:
        items = grouped[name]
        if not items:
            continue
        out += [f'## {t["headers"][name].format(n=len(items))}', ""]
        if name == "placeholder":
            out += _placeholder_rows(items, t)
        elif name == "contradictions":
            for c in items:
                out += _contradiction_row(c)
        else:
            for f in items:
                out += _short_row(f) if name in SHORT_SECTIONS else _detail_row(f, t)
        out.append("")

    rows = coverage_rows(report, left or [])
    if rows:
        out += [f'## {t["coverage"].format(n=len(rows))}', "", t["coverage_hint"], ""]
        out += [f"- {_md(place)}: {_md(result)}" for place, result in rows] + [""]

    out += ["---", "", t["footnote"], ""]
    return "\n".join(out)


USAGE = ("python scripts/render_report.py findings.json [rapor.md] "
         "[--text metin.txt] [--html rapor.html] [--table gecisler.md] [--sources dosya ...]")


def _read(path: str) -> str:
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()


def _read_sources(paths: list[str]) -> dict[str, str]:
    """Kaynakları extract_text ile okur (.md/.txt/.docx/.pdf); anahtar dosya adıdır.

    Aynı adlı farklı dosyalar (a/notlar.md, b/notlar.md) "klasör/ad" etiketiyle ayrılır;
    benzersiz adlar düz kalır. Aynı yol iki kez verilirse bir kez okunur.
    """
    from extract_text import UnreadableFile, extract

    resolved = list(dict.fromkeys(Path(p).resolve() for p in paths))
    counts = Counter(p.name for p in resolved)
    labels = {p: (p.name if counts[p.name] == 1 else f"{p.parent.name}/{p.name}") for p in resolved}
    label_counts = Counter(labels.values())
    # klasör adı da aynıysa (x/a/n.md, y/a/n.md) tam yola düşülür
    labels = {p: (lbl if label_counts[lbl] == 1 else p.as_posix()) for p, lbl in labels.items()}

    sources: dict[str, str] = {}
    for p in resolved:
        name = labels[p]
        try:
            sources[name] = extract(str(p)).text
        except (UnreadableFile, OSError, UnicodeDecodeError, ValueError, ImportError):
            # bozuk, bulunamayan, desteklenmeyen tür ya da eksik kütüphane: atla, devam et;
            # başka hatalar gerçek bir bug'dır, "okunamadı" arkasına saklanmaz
            print(f"UYARI: source_unreadable: {name}", file=sys.stderr)
    return sources


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="render_report.py", usage=USAGE, add_help=False)
    parser.add_argument("findings")
    parser.add_argument("markdown", nargs="?")
    parser.add_argument("--text")
    parser.add_argument("--html")
    parser.add_argument("--table")
    parser.add_argument("--sources", nargs="+", default=[])
    try:
        args = parser.parse_args(argv[1:])
    except SystemExit:
        return 2  # argparse kullanım hatasını stderr'e zaten bastı

    src = Path(args.findings).resolve()
    outs = [Path(p).resolve() for p in (args.markdown, args.html) if p]
    if src in outs:
        print("Rapor, findings dosyasının üzerine yazılamaz", file=sys.stderr)
        return 2
    # nargs="+" sondaki rapor yolunu da kaynak diye yutar; var olmayan .md "kaynak" büyük ihtimalle odur
    if args.markdown is None and args.sources and args.sources[-1].lower().endswith(".md") \
            and not Path(args.sources[-1]).exists():
        print(f"HATA: {args.sources[-1]} kaynak olarak okundu ama dosya yok; rapor yolu olabilir. "
              "--sources'u komutun en sonuna yaz (rapor.md yolundan sonra).", file=sys.stderr)
        return 2
    if not args.html:
        for flag, given in (("--text", args.text), ("--table", args.table), ("--sources", args.sources)):
            if given:
                print(f"UYARI: {flag} verildi ama --html yok; {flag} yok sayıldı.", file=sys.stderr)
    inputs = {Path(p).resolve() for p in [args.text, args.table, *args.sources] if p}
    if len(set(outs)) < len(outs) or inputs & set(outs):
        print("Rapor dosyaları birbirinin ya da girdi dosyalarının üzerine yazılamaz", file=sys.stderr)
        return 2
    with open(args.findings, encoding="utf-8-sig") as fh:
        report = json.load(fh)
    doc_text, left = None, []
    if args.html:
        try:
            doc_text = _read(args.text) if args.text else None
            table = _read(args.table) if args.table else ""
        except OSError as exc:
            print(f"Dosya okunamadı: {exc.filename}", file=sys.stderr)
            return 2
    errors = validate(report)
    if doc_text is not None and not errors:
        from gaps import is_long, untouched  # döngüsel içe aktarmayı önler

        if is_long(doc_text):
            left = [name for name, _ in untouched(report, doc_text, table, args.sources)]
    try:
        text = render(report, left)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for name in left:
        print(f"UYARI: not_rechecked: {name}", file=sys.stderr)
    # Markdown önce yazılır: HTML tarafındaki bir hata Markdown raporu kaybettirmesin
    if args.markdown:
        try:
            Path(args.markdown).write_bytes(text.encode("utf-8"))
        except OSError as exc:
            print(f"HATA: Rapor yazılamadı: {args.markdown} ({exc.strerror or exc})", file=sys.stderr)
            return 3
    print(text, end="")
    if args.html:
        from render_html import build_html, check_sources  # döngüsel içe aktarmayı önler

        sources = _read_sources(args.sources)
        if sources:
            for warning in check_sources(report, sources)[1]:
                print(warning, file=sys.stderr)
        page = build_html(report, doc_text, sources or None, left)
        try:
            Path(args.html).write_bytes(page.encode("utf-8"))
        except OSError as exc:
            print(f"HATA: HTML rapor yazılamadı: {args.html} ({exc.strerror or exc})", file=sys.stderr)
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
