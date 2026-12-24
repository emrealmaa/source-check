"""Aynı belgenin birkaç çalıştırmasını karşılaştırır: bulma oranı, çelişki sayısı, ortaklık.

Kullanım: python evals/measure.py <expected.json> <findings.json> <findings.json> ...

expected.json içindeki `must_contradict` kayıtlarında `a` ve `b` düz metindir; kayıtta
`"regex": true` varsa düzenli ifade sayılır. Gerçek belgelerin beklenen sonuçları yerelde
(`evals/private/`) tutulur, repoya girmez.
"""
from __future__ import annotations

import json
import re
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import _pairs  # noqa: E402

SAME = 0.6  # iki alıntının kısa olanındaki kelimelerin en az bu kadarı ortaksa aynı yerdir


def found(contradictions: list[dict], known: dict) -> bool:
    """Bilinen çelişki bu çalıştırmada bulunmuş mu?"""
    if not known.get("regex"):
        return any(_pairs(c, known["a"], known["b"]) for c in contradictions)
    a, b = re.compile(known["a"]), re.compile(known["b"])
    return any((a.search(x) and b.search(y)) or (a.search(y) and b.search(x))
               for x, y in ((c["a"]["quote"], c["b"]["quote"]) for c in contradictions))


def _same_place(x: str, y: str) -> bool:
    words_x, words_y = (set(re.findall(r"\w+", t.casefold())) for t in (x, y))
    return len(words_x & words_y) >= SAME * max(1, min(len(words_x), len(words_y)))


def _same(c: dict, d: dict) -> bool:
    ca, cb, da, db = c["a"]["quote"], c["b"]["quote"], d["a"]["quote"], d["b"]["quote"]
    return (_same_place(ca, da) and _same_place(cb, db)) or (_same_place(ca, db) and _same_place(cb, da))


def agreement(first: list[dict], second: list[dict]) -> float:
    """İki çalıştırmanın ortak çelişki oranı (0-1); ikisi de boşsa 1."""
    if not first and not second:
        return 1.0
    shared = sum(any(_same(c, d) for d in second) for c in first)
    shared += sum(any(_same(d, c) for c in first) for d in second)
    return shared / (len(first) + len(second))


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print("Kullanım: python evals/measure.py <expected.json> <findings.json> ...", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    known = json.loads(Path(argv[1]).read_text(encoding="utf-8")).get("must_contradict", [])
    runs = [json.loads(Path(p).read_text(encoding="utf-8-sig"))["contradictions"] for p in argv[2:]]

    for path, run in zip(argv[2:], runs):
        hits = sum(found(run, k) for k in known)
        print(f"{path}: çelişki {len(run)}, bilinen {hits}/{len(known)}")
    for k in known:
        print(f"  {k['name']}: {sum(found(run, k) for run in runs)}/{len(runs)}")
    pairs = [agreement(x, y) for x, y in combinations(runs, 2)]
    if pairs:
        print(f"ortaklık: ortalama {sum(pairs) / len(pairs):.0%}, en düşük {min(pairs):.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
