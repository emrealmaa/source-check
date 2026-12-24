"""HTML rapor: saf hesaplama fonksiyonları ve tek dosyalık sayfayı birleştiren build_html.

İçerik: alıntıları belge metninde konumlama (locate), kaynak oranı (own_ratio),
"bakılacak yer" listesi ve başlık/özet cümleleri, kelime düzeyinde fark
(word_diff), nearest/source_refs alıntılarının kaynak dosyada doğrulanması
(check_sources) ve assets/ altındaki şablon, CSS, JS ve fontu veriyle birleştiren
build_html. Görünüm assets/ dosyalarındadır; bu modül yalnızca veriyi hazırlar.

Çelişki kimlikleri 1 tabanlıdır: contradictions[0] -> "C1", [1] -> "C2" ...
(bulgu kimlikleri F1, F2 ... ile tutarlı). locate ve to_check aynı kimlikleri kullanır.
source_refs sırası ise 0 tabanlıdır: check_sources anahtarı "F5:0" = F5'in ilk source_ref'i.
"""
from __future__ import annotations

import base64
import datetime
import difflib
import html
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from findings import validate  # noqa: E402
from render_report import SECTIONS, TEXT, _marks, _section, coverage_rows  # noqa: E402

# Birleşen span'lerin rengini belirleyen önem sırası (önce olan en ağır): sınırları uzun alıntı
# belirler, rengi ise içindeki en ağır hüküm. Çelişki, altered ile false arasındadır.
KIND_ORDER = ("fabricated", "altered", "contradiction", "false", "placeholder", "not_found",
              "verified", "elaborated", "not_checked", "sourced")


@dataclass
class Span:
    start: int
    end: int
    ids: list[str] = field(default_factory=list)
    kind: str = "not_checked"


def _kind(f: dict) -> str:
    section = _section(f)
    if section == "commitments":
        return f["origin"]  # taahhüt kendi origin'inin rengini alır
    return section


def _norm_map(text: str) -> tuple[str, list[int]]:
    """Boşlukları tek ' ' yapar (evals/score._norm ile aynı kural); her normalize
    karakter için orijinal metindeki indeksi de döner."""
    chars: list[str] = []
    idx: list[int] = []
    pending: int | None = None
    for i, ch in enumerate(text):
        if ch.isspace():
            if chars and pending is None:
                pending = i
            continue
        if pending is not None:
            chars.append(" ")
            idx.append(pending)
            pending = None
        chars.append(ch)
        idx.append(i)
    return "".join(chars), idx


def _find(norm_text: str, idx: list[int], quote: str) -> tuple[int, int] | None:
    """Alıntının ilk geçişini orijinal metindeki [başlangıç, bitiş) olarak döner."""
    q = " ".join(quote.split())
    if not q:
        return None
    pos = norm_text.find(q)
    if pos < 0:
        return None
    return idx[pos], idx[pos + len(q) - 1] + 1


def locate(text: str, findings: list[dict], contradictions: list[dict]
           ) -> tuple[list[Span], list[str]]:
    norm_text, idx = _norm_map(text)
    unfound: list[str] = []
    cands: list[tuple[int, int, str, str]] = []  # start, end, id, kind

    for f in findings:
        hit = _find(norm_text, idx, f["quote"])
        if hit:
            cands.append((hit[0], hit[1], f["id"], _kind(f)))
        else:
            unfound.append(f["id"])
    for i, c in enumerate(contradictions, 1):
        cid, missing = f"C{i}", False
        for side in (c["a"], c["b"]):
            hit = _find(norm_text, idx, side["quote"])
            if hit:
                cands.append((hit[0], hit[1], cid, "contradiction"))
            else:
                missing = True
        if missing:
            unfound.append(cid)  # bir tarafı bile bulunamayan çelişki listede kalır

    rank = {k: n for n, k in enumerate(KIND_ORDER)}
    cands.sort(key=lambda c: (-(c[1] - c[0]), rank.get(c[3], 99), c[0]))
    spans: list[Span] = []
    for start, end, cid, kind in cands:
        host = next((s for s in spans if start < s.end and s.start < end), None)
        if host is None:
            spans.append(Span(start, end, [cid], kind))
        else:
            if cid not in host.ids:
                host.ids.append(cid)  # kısmen çakışan/iç içe kısa alıntı uzun olanın ids'ine katılır
            if rank.get(kind, 99) < rank.get(host.kind, 99):
                host.kind = kind  # sınır uzun olanın, renk en ağır hükmün
    spans.sort(key=lambda s: s.start)
    return spans, unfound


def own_ratio(report: dict) -> tuple[int, int] | None:
    """(🟢 sayısı, payda); halka çizilmeyecekse None."""
    if not report["sources_provided"]:
        return None
    counts = {"sourced": 0, "altered": 0, "fabricated": 0, "elaborated": 0}
    for f in report["findings"]:
        if f["world"] is None and f["claim_type"] != "placeholder" and f["origin"] in counts:
            counts[f["origin"]] += 1
    total = sum(counts.values())
    return (counts["sourced"], total) if total else None


def _matches_finding(c_quote: str, f_quote: str) -> bool:
    a, b = " ".join(c_quote.split()), " ".join(f_quote.split())
    return bool(a) and a in b  # bulgu alıntısı çelişki alıntısını kapsar


def _needs_check(f: dict) -> bool:
    if f["claim_type"] == "placeholder":
        return False
    if f["claim_type"] == "commitment" and f["origin"] != "sourced":
        return True
    return f["origin"] in ("fabricated", "altered") or f["world"] == "false"


def to_check(report: dict) -> list[str]:
    ids = [f["id"] for f in report["findings"] if _needs_check(f)]
    for i, c in enumerate(report["contradictions"], 1):
        related = [f["id"] for f in report["findings"]
                   if any(_matches_finding(side["quote"], f["quote"]) for side in (c["a"], c["b"]))]
        if related:
            ids += [r for r in related if r not in ids]
        else:
            ids.append(f"C{i}")
    return ids


def headline(report: dict) -> str:
    n = len(to_check(report))
    tr = report["language"] == "tr"
    if not n and not report["sources_provided"]:
        return "Kaynak kontrolü yapılamadı" if tr else "Source check not possible"
    if tr:
        return f"{n} yere bakman lazım" if n else "Temiz görünüyor"
    return f"{n} things to check" if n else "Looks clean"


def summary_line(report: dict) -> str:
    items = [f for f in report["findings"] if f["claim_type"] != "placeholder"]
    a = sum(1 for f in items if f["claim_type"] == "commitment" and f["origin"] != "sourced")
    b = sum(1 for f in items if f["claim_type"] != "commitment" and f["origin"] == "altered")
    tr = report["language"] == "tr"
    if not (a or b):
        if not report["sources_provided"]:
            return ("→ Kaynak verilmedi: yalnızca web kontrolü yapıldı." if tr
                    else "→ No sources given: web check only.")
        if to_check(report):
            return "→ Önce işaretli yerlere bak." if tr else "→ Check the marked items first."
        return "→ Kaynaklarınla uyumlu görünüyor." if tr else "→ Matches your sources."
    if tr:
        parts = ([f"{a} taahhüdü sen vermemişsin"] if a else []) + \
                ([f"{b} bilgi değişmiş"] if b else [])
        return "→ " + ", ".join(parts) + ". Önce bunlara bak."
    parts = ([f"{a} commitment(s) you didn't make"] if a else []) + \
            ([f"{b} detail(s) changed"] if b else [])
    return "→ " + ", ".join(parts) + ". Check these first."


def word_diff(source: str, doc: str) -> list[tuple[str, str]]:
    """Kelime düzeyinde fark: [(op, metin)], op in same/del/ins; ardışık aynı op'lar birleşir."""
    a, b = source.split(), doc.split()
    out: list[tuple[str, str]] = []

    def add(op: str, words: list[str]) -> None:
        if not words:
            return
        if out and out[-1][0] == op:
            out[-1] = (op, out[-1][1] + " " + " ".join(words))
        else:
            out.append((op, " ".join(words)))

    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            add("same", b[j1:j2])
        else:
            add("del", a[i1:i2])
            add("ins", b[j1:j2])
    return out


def check_sources(report: dict, files: dict[str, str]
                  ) -> tuple[set[str], list[str], dict[str, int]]:
    """nearest/source_refs alıntılarını kaynak dosyada arar.

    Dönüş: (düşürülecek nearest bulgu id'leri, UYARI satırları,
    "{id}:{i}" / "{id}:nearest" -> 1 tabanlı satır no). Dosyası verilmemiş kaynaklar
    ("bu sohbet" gibi) atlanır.

    Eşleşme kuralı: files anahtarı ("notlar.md" ya da çakışmada "a/notlar.md") bulgudaki
    source ile birebir eşleşirse yalnızca o dosya aranır. Aksi halde yalnızca dosya adı
    (Path(ad).name) aynı olan dosyalar aday olur; bulgudaki düz "notlar.md" hangisini
    kastettiğini söylemediği için alıntı adaylardan herhangi birinde varsa bulunmuş sayılır.
    """
    prepared: dict[str, tuple[str, list[int], str]] = {}

    def candidates(source: str) -> list[str]:
        key = source.replace("\\", "/")
        if key in files:
            return [key]
        base = key.rsplit("/", 1)[-1]
        return [k for k in files if Path(k).name == base]

    def lookup(source: str, quote: str) -> tuple[bool, int | None]:
        """(dosya var mı, satır no ya da bulunamadıysa None)."""
        names = candidates(source)
        if not names:
            return False, None
        for name in names:
            if name not in prepared:
                norm_text, idx = _norm_map(files[name])
                prepared[name] = (norm_text, idx, files[name])
            norm_text, idx, raw = prepared[name]
            hit = _find(norm_text, idx, quote)
            if hit:
                return True, raw.count("\n", 0, hit[0]) + 1
        return True, None

    drop: set[str] = set()
    warnings: list[str] = []
    lines: dict[str, int] = {}
    for f in report["findings"]:
        near = f.get("nearest")
        if near:
            has_file, line = lookup(near["source"], near["quote"])
            if has_file and line is None:
                drop.add(f["id"])
                warnings.append(f"UYARI: nearest_not_in_source: {f['id']}")
            elif line is not None:
                lines[f"{f['id']}:nearest"] = line
        for i, ref in enumerate(f.get("source_refs") or []):
            has_file, line = lookup(ref["source"], ref["quote"])
            if has_file and line is None:
                w = f"UYARI: source_ref_not_in_source: {f['id']}"
                if w not in warnings:
                    warnings.append(w)
            elif line is not None:
                lines[f"{f['id']}:{i}"] = line
    return drop, warnings, lines


# ---------------------------------------------------------------- HTML üretimi

ASSETS = Path(__file__).resolve().parent.parent / "assets"
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
       "font-src data:; img-src data:")

I18N = {
    "tr": {
        "report": "Kaynak kontrol raporu",
        "sources": "Kaynaklar", "no_sources": "(yok)",
        "ratio_label": "Kaynak oranı",
        "empty": "{n} alan boş",
        "filter": "Sadece bakılması gerekenler", "replay": "Tekrar oynat",
        "notes_label": "Kaynakların", "nearest_tag": "en yakın not", "line": "satır {n}",
        "no_notes": "Kaynaklarından alıntılanan bir cümle yok.",
        "no_notes_nosrc": "Kaynak verilmediği için burada not yok.",
        "card_label": "Açıklama", "many": "Bu alıntıda {n} bulgu var", "close": "Kapat",
        "card_hint": "İşaretli bir yere tıkla ya da Tab ile gezip Enter'a bas: "
                     "kaynaktaki karşılığı ve neyin değiştiği burada açılır.",
        "card_hint_list": "Soldaki listeden bir bulguya tıkla: ayrıntısı burada açılır.",
        "in_source": "Kaynakta", "in_doc": "Belgede", "nearest": "En yakın not",
        "derived": "Neyden ne?", "what": "Ne olmuş", "correction": "Doğrusu", "web": "Web",
        "note": "Not", "suggestion": "Öneri",
        "none_near": "Kaynaklarında bu konuda bir cümle bulamadım.",
        "commitment": "Taahhüt",
        "verdict": {
            "fabricated": "Kaynaklarında yok", "altered": "Değiştirilmiş: kaynakta var ama farklı",
            "sourced": "Kaynakta var", "elaborated": "Eklenmiş ayrıntı",
            "not_checked": "Kontrol edilemedi", "placeholder": "Doldurulmamış alan",
            "false": "Web'de yanlış çıktı", "not_found": "Web'de doğrulanamadı",
            "verified": "Web'de doğrulandı", "contradiction": "Belge içi çelişki",
        },
        "all_findings": "Bütün bulgular",
        "unfound_title": "Metinde yerini bulamadıklarım",
        "unfound_hint": "Bu alıntılar belge metninde birebir geçmiyor; bulgular yine geçerli, tıklayınca açılır.",
        "no_text": "Belge metni rapora eklenmedi; bulgular aşağıda kart olarak listelendi.",
        "footnote": "🟢 “doğru” demek değil, “kaynağın var” demek.",
    },
    "en": {
        "report": "Source check report",
        "sources": "Sources", "no_sources": "(none)",
        "ratio_label": "Source ratio",
        "empty": "{n} empty field(s)",
        "filter": "Only what needs a look", "replay": "Replay",
        "notes_label": "Your sources", "nearest_tag": "nearest note", "line": "line {n}",
        "no_notes": "No sentences quoted from your sources.",
        "no_notes_nosrc": "No sources were provided, so there are no notes here.",
        "card_label": "Explanation", "many": "{n} findings in this quote", "close": "Close",
        "card_hint": "Click a marked passage, or Tab to it and press Enter: "
                     "what your source says and what changed opens here.",
        "card_hint_list": "Click a finding in the list: its details open here.",
        "in_source": "Source", "in_doc": "Document", "nearest": "Nearest note",
        "derived": "What changed", "what": "What happened", "correction": "Correction", "web": "Web",
        "note": "Note", "suggestion": "Suggestion",
        "none_near": "I found no sentence on this topic in your sources.",
        "commitment": "Commitment",
        "verdict": {
            "fabricated": "Not in your sources", "altered": "Altered: in your sources, but different",
            "sourced": "In your sources", "elaborated": "Added detail",
            "not_checked": "Not checked", "placeholder": "Unfilled field",
            "false": "False (web check)", "not_found": "Not verified on the web",
            "verified": "Verified on the web", "contradiction": "Internal contradiction",
        },
        "all_findings": "All findings",
        "unfound_title": "Quotes I couldn't find in the text",
        "unfound_hint": "These quotes don't appear verbatim in the document; the findings still stand. Click to open.",
        "no_text": "The document text wasn't included; findings are listed as cards below.",
        "footnote": "🟢 means “you have a source for it”, not “it is true”.",
    },
}

# Türkçe iyelik eki: "4 iddiadan 2'si", "3'ü", "6'sı", "10'u"
_TR_ONES = {1: "'i", 2: "'si", 3: "'ü", 4: "'ü", 5: "'i", 6: "'sı", 7: "'si", 8: "'i", 9: "'u"}
_TR_TENS = {1: "'u", 2: "'si", 3: "'u", 4: "'ı", 5: "'si", 6: "'ı", 7: "'i", 8: "'i", 9: "'ı"}


def _tr_poss(n: int) -> str:
    if n == 0:
        return "0'ı"
    if n % 10:
        return f"{n}{_TR_ONES[n % 10]}"
    if n % 100:
        return f"{n}{_TR_TENS[n % 100 // 10]}"
    if n % 1000:
        return f"{n}'ü"  # yüz
    return f"{n}'i"  # bin


def _ratio_note(lang: str, ratio: tuple[int, int] | None) -> str | None:
    if ratio is None:
        return None
    m, n = ratio
    if lang == "tr":
        return f"Kendi işine dair {n} iddiadan {_tr_poss(m)} kaynağında var."
    return f"{m} of {n} claims about your own work are in your sources."


def _contradictions(report: dict) -> list[dict]:
    out = []
    for i, c in enumerate(report["contradictions"], 1):
        out.append({"id": f"C{i}", "a": c["a"], "b": c["b"], "note": c.get("note") or ""})
    return out


def _sections(report: dict) -> list[dict]:
    t = TEXT[report["language"]]["headers"]
    grouped: dict[str, list[str]] = {name: [] for name in SECTIONS}
    for f in report["findings"]:
        grouped[_section(f)].append(f["id"])
    grouped["contradictions"] = [f"C{i}" for i in range(1, len(report["contradictions"]) + 1)]
    return [{"key": name, "title": t[name].format(n=len(grouped[name])), "ids": grouped[name]}
            for name in SECTIONS if grouped[name]]


def _finding_data(f: dict, check: set[str], drop: set[str], lines: dict[str, int]) -> dict:
    d = dict(f)
    fid = f["id"]
    near = None if fid in drop else f.get("nearest")
    d["nearest"] = near
    d["section"] = _section(f)
    d["kind"] = _kind(f)
    d["marks"] = _marks(f)
    d["check"] = fid in check
    refs = f["source_refs"] or []
    d["source_refs"] = refs
    d["web_sources"] = f["web_sources"] or []
    d["ref_lines"] = [lines.get(f"{fid}:{i}") for i in range(len(refs))]
    d["nearest_line"] = lines.get(f"{fid}:nearest") if near else None
    diff = None
    if f["origin"] == "fabricated" and near:
        diff = word_diff(near["quote"], f["quote"])
    elif f["origin"] == "altered" and refs:
        diff = word_diff(refs[0]["quote"], f["quote"])
    d["diff"] = [list(op) for op in diff] if diff is not None else None
    return d


def _not_labels(report: dict) -> list[str]:
    """Yer tutucu bulgularındaki "[...]" iç metinleri. Satırda tek başına duran "[Şirket Adı]"
    bölüm etiketi ("[s.2 | Başlık]") gibi görünür; JS bunları etiket saymasın diye listelenir."""
    found: dict[str, None] = {}
    for f in report["findings"]:
        if f["claim_type"] == "placeholder":
            for m in re.finditer(r"\[([^\[\]\n]{1,160})\]", f["quote"]):
                found[m.group(1)] = None
    return list(found)


def _generated(lang: str) -> str:
    today = datetime.date.today()
    return today.strftime("%d.%m.%Y") if lang == "tr" else today.isoformat()


def _embed_json(data: dict) -> str:
    """<script type="application/json"> içine güvenle konacak JSON: '<', '>' ve '&'
    kaçırılır; böylece metindeki '</script>' ya da '<!--' etiketi kapatamaz."""
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return (raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def _font(name: str) -> str:
    return base64.b64encode((ASSETS / "fonts" / name).read_bytes()).decode("ascii")


def _coverage_html(report: dict, left: list[str]) -> str:
    rows = coverage_rows(report, left)
    if not rows:
        return ""
    title = TEXT[report["language"]]["coverage"].format(n=len(rows))
    hint = TEXT[report["language"]]["coverage_hint"]
    items = "".join(f"<li><b>{html.escape(place)}</b>: {html.escape(result)}</li>" for place, result in rows)
    return f'<section class="block"><h2 class="lbl">{html.escape(title)}</h2><p class="hint">{html.escape(hint)}</p><ul class="cover">{items}</ul></section>'


def build_html(report: dict, text: str | None = None, sources: dict[str, str] | None = None,
               left: list[str] | None = None) -> str:
    errors = validate(report)
    if errors:
        raise ValueError("Geçersiz findings: " + "; ".join(errors))

    lang = report["language"]
    drop, _warnings, lines = check_sources(report, sources) if sources else (set(), [], {})
    check = to_check(report)
    check_set = set(check)
    if text is not None:
        spans, unfound = locate(text, report["findings"], report["contradictions"])
    else:
        spans, unfound = [], []
    ratio = own_ratio(report)
    data = {
        "lang": lang,
        "document": report["document"],
        "sources": report["sources"],
        "banner": None if report["sources_provided"] else TEXT[lang]["banner"],
        "ratio": list(ratio) if ratio else None,
        "ratio_note": _ratio_note(lang, ratio),
        "headline": headline(report),
        # kaynak yokken "kaynaklarınla uyumlu" demek yanıltır; yerine uyarı bandı görünür
        "summary": summary_line(report) if report["sources_provided"] else None,
        "placeholders_empty": sum(1 for f in report["findings"] if f["claim_type"] == "placeholder"),
        "generated": _generated(lang),
        "text": text,
        "spans": [{"start": s.start, "end": s.end, "ids": s.ids, "kind": s.kind} for s in spans],
        "unfound": unfound,
        "not_labels": _not_labels(report),
        "findings": {f["id"]: _finding_data(f, check_set, drop, lines) for f in report["findings"]},
        "contradictions": _contradictions(report),
        "sections": _sections(report),
        "check_ids": check,
        "kind_order": list(KIND_ORDER),
        "i18n": I18N[lang],
    }

    css = (ASSETS / "report.css").read_text(encoding="utf-8")
    css = css.replace("__CAVEAT_LATIN_EXT__", _font("caveat-latin-ext-400.woff2"))
    css = css.replace("__CAVEAT_LATIN__", _font("caveat-latin-400.woff2"))
    title = f'{report["document"]} — {I18N[lang]["report"]}'
    values = {
        "CSP": CSP,
        "TITLE": html.escape(" ".join(title.split())),
        "CSS": css,
        "JS": (ASSETS / "report.js").read_text(encoding="utf-8"),
        "DATA": _embed_json(data),
        "COVERAGE": _coverage_html(report, left or []),
    }
    template = (ASSETS / "report.html").read_text(encoding="utf-8")
    # tek geçişte doldurulur: bir değerin içindeki "{{...}}" yeniden işlenmez
    return re.sub(r"\{\{(CSP|TITLE|CSS|JS|DATA|COVERAGE)\}\}", lambda m: values[m.group(1)], template)
