"""HTML rapor için saf hesaplama fonksiyonları (HTML üretimi sonraki görevde).

İçerik: alıntıları belge metninde konumlama (locate), kaynak oranı (own_ratio),
"bakılacak yer" listesi ve başlık/özet cümleleri, kelime düzeyinde fark
(word_diff) ve nearest/source_refs alıntılarının kaynak dosyada doğrulanması
(check_sources).

Çelişki kimlikleri 1 tabanlıdır: contradictions[0] -> "C1", [1] -> "C2" ...
(bulgu kimlikleri F1, F2 ... ile tutarlı). locate ve to_check aynı kimlikleri kullanır.
source_refs sırası ise 0 tabanlıdır: check_sources anahtarı "F5:0" = F5'in ilk source_ref'i.
"""
from __future__ import annotations

import difflib
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_report import _section  # noqa: E402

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
    if report["language"] == "tr":
        return f"{n} yere bakman lazım" if n else "Temiz görünüyor"
    return f"{n} things to check" if n else "Looks clean"


def summary_line(report: dict) -> str:
    items = [f for f in report["findings"] if f["claim_type"] != "placeholder"]
    a = sum(1 for f in items if f["claim_type"] == "commitment" and f["origin"] != "sourced")
    b = sum(1 for f in items if f["claim_type"] != "commitment" and f["origin"] == "altered")
    tr = report["language"] == "tr"
    if not (a or b):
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
    ("bu sohbet" gibi) atlanır; dosya adı Path(ad).name ile eşleşir.
    """
    by_name = {Path(name).name: text for name, text in files.items()}
    prepared: dict[str, tuple[str, list[int], str]] = {}

    def lookup(source: str, quote: str) -> tuple[bool, int | None]:
        """(dosya var mı, satır no ya da bulunamadıysa None)."""
        name = Path(source).name
        if name not in by_name:
            return False, None
        if name not in prepared:
            norm_text, idx = _norm_map(by_name[name])
            prepared[name] = (norm_text, idx, by_name[name])
        norm_text, idx, raw = prepared[name]
        hit = _find(norm_text, idx, quote)
        return True, (raw.count("\n", 0, hit[0]) + 1 if hit else None)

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
