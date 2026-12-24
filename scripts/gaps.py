"""Kontrolün belgede ve kaynaklarda hangi yerlere hiç dokunmadığını listeler.

Kullanım: python scripts/gaps.py findings.json --text belge.text.txt [--table belge.gecisler.md]
          [--sources dosya ...]

"Dokunulmadı": o parçadan hiçbir bulgu, çelişki ya da geçiş tablosu satırı alıntı yapmıyor demektir.
Bu, parçanın okunmadığını kanıtlamaz; yalnızca dönüp bakılması gereken yeri gösterir.
Çıkış kodu: 0 her yere dokunulmuş ya da hepsi `rechecked` içinde, 1 bakılacak yer var, 2 yanlış kullanım.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

LONG_WORDS = 1500  # daha kısa belgede dönüp bakma adımı istenmez
CHUNK_WORDS = 250  # başlıksız ya da uzun bölümler bu boyda parçalara ayrılır
MIN_WORDS = 15     # yalnızca başlık ya da kısa etiket olan parçalar listelenmez
MIN_QUOTE = 8      # tablodaki daha kısa alıntılar her yerde eşleşebilir
MARKER = re.compile(r"^\[(.+)\]$")
QUOTED = re.compile(r'"([^"\n]+)"|“([^”\n]+)”|«([^»\n]+)»')


@dataclass
class Part:
    label: str | None  # [s.N | Başlık] işaretinin içi
    first: int         # 1 tabanlı satır numaraları, ikisi de dahil
    last: int
    words: int

    @property
    def name(self) -> str:
        lines = f"satır {self.first}" if self.first == self.last else f"satır {self.first}–{self.last}"
        return f"{self.label} ({lines})" if self.label else lines


def parts(text: str) -> list[Part]:
    out: list[Part] = []
    label: str | None = None
    current: Part | None = None
    for number, line in enumerate(text.split("\n"), 1):
        marker = MARKER.match(line.strip())
        if marker:
            label, current = marker.group(1), None
            continue
        words = len(line.split())
        if not words:
            continue
        if current is None or current.words + words > CHUNK_WORDS:
            current = Part(label, number, number, 0)
            out.append(current)
        current.last = number
        current.words += words
    return out


def table_quotes(table: str) -> list[str]:
    quotes = []
    for match in QUOTED.finditer(table):
        whole = next(g for g in match.groups() if g is not None)
        quotes += [q.strip() for q in re.split(r"…|\.\.\.", whole)]
    return [q for q in quotes if len(q) >= MIN_QUOTE]


def untouched_parts(report: dict, text: str, table: str = "") -> list[Part]:
    from render_html import _find, _norm_map

    quotes = [f["quote"] for f in report["findings"]]
    quotes += [c[side]["quote"] for c in report["contradictions"] for side in ("a", "b")]
    quotes += table_quotes(table)
    norm_text, idx = _norm_map(text)
    touched: set[int] = set()
    for quote in quotes:
        hit = _find(norm_text, idx, quote)
        if hit:
            touched.update(range(text.count("\n", 0, hit[0]) + 1, text.count("\n", 0, hit[1]) + 2))
    return [p for p in parts(text)
            if p.words >= MIN_WORDS and touched.isdisjoint(range(p.first, p.last + 1))]


def _base(name: str) -> str:
    return name.replace("\\", "/").rsplit("/", 1)[-1]


def unused_sources(report: dict, names: list[str]) -> list[str]:
    used = {_base(ref["source"]) for f in report["findings"] for ref in f.get("source_refs") or []}
    used |= {_base(f["nearest"]["source"]) for f in report["findings"] if f.get("nearest")}
    return [n for n in names if _base(n) not in used]


def is_long(text: str) -> bool:
    return len(text.split()) >= LONG_WORDS


def untouched(report: dict, text: str, table: str, sources: list[str]) -> list[tuple[str, str]]:
    """`rechecked` içinde olmayan dokunulmamış yerler: (ad, açıklama)."""
    seen = {r["place"].strip() for r in report.get("rechecked", [])}
    places = [(p.name, f"{p.words} kelime") for p in untouched_parts(report, text, table)]
    places += [(_base(n), "kaynak") for n in unused_sources(report, sources)]
    return [(name, kind) for name, kind in places if name not in seen]


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="gaps.py", add_help=False)
    parser.add_argument("findings")
    parser.add_argument("--text", required=True)
    parser.add_argument("--table")
    parser.add_argument("--sources", nargs="+", default=[])
    try:
        args = parser.parse_args(argv[1:])
        read = [Path(p).read_text(encoding="utf-8-sig") if p else "" for p in (args.findings, args.text, args.table)]
    except SystemExit:
        return 2
    except OSError as exc:
        print(f"Dosya okunamadı: {exc.filename}", file=sys.stderr)
        return 2
    report = json.loads(read[0])
    left = untouched(report, read[1], read[2], args.sources)
    for name, kind in left:
        print(f"{name} — {kind}")
    if not left:
        print("OK")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
