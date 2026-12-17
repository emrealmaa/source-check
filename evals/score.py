"""Skill'in bir vakadaki findings.json çıktısını expected.json ile puanlar.

Kullanım: python evals/score.py <vaka-klasörü> <findings.json>
Geçerse 0, geçmezse (ya da findings geçersizse) 1 ile çıkar.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from findings import validate  # noqa: E402


@dataclass
class ScoreResult:
    recall: float
    false_red: list[str]
    passed: bool
    missed: list[str] = field(default_factory=list)
    sources_provided_ok: bool = True


def _norm(text: str) -> str:
    return " ".join(text.split())


def _matches(finding: dict, quote_contains: str, origin: str) -> bool:
    return finding["origin"] == origin and _norm(quote_contains) in _norm(finding["quote"])


def score(findings: dict, expected: dict) -> ScoreResult:
    items = findings["findings"]
    must_flag = expected.get("must_flag", [])

    missed = [
        m["quote_contains"]
        for m in must_flag
        if not any(_matches(f, m["quote_contains"], m["origin"]) for f in items)
    ]
    recall = 1.0 if not must_flag else (len(must_flag) - len(missed)) / len(must_flag)

    false_red = [
        text
        for text in expected.get("must_not_be_red", [])
        if any(_matches(f, text, "fabricated") for f in items)
    ]

    sources_ok = True
    if "expect_sources_provided" in expected:
        sources_ok = findings["sources_provided"] == expected["expect_sources_provided"]

    passed = recall >= expected.get("min_recall", 1.0) and not false_red and sources_ok
    return ScoreResult(recall=recall, false_red=false_red, passed=passed,
                       missed=missed, sources_provided_ok=sources_ok)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("Kullanım: python evals/score.py <vaka-klasörü> <findings.json>", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    expected = json.loads((Path(argv[1]) / "expected.json").read_text(encoding="utf-8"))
    findings = json.loads(Path(argv[2]).read_text(encoding="utf-8-sig"))

    errors = validate(findings)
    if errors:
        print("findings geçersiz:")
        for e in errors:
            print(f"  {e}")
        return 1

    result = score(findings, expected)
    print(f"recall: {result.recall:.2f}")
    print(f"missed: {result.missed}")
    print(f"false_red: {result.false_red}")
    print(f"sources_provided_ok: {result.sources_provided_ok}")
    print(f"passed: {result.passed}")
    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
