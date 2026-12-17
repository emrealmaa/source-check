"""findings.json şemasını ve tasarımdaki anti-hedef kurallarını denetler.

Kullanım: python scripts/findings.py findings.json
Hata yoksa 0, varsa hataları basıp 1 ile çıkar.
"""
from __future__ import annotations

import json
import sys

LANGUAGES = {"tr", "en"}
CLAIM_TYPES = {"commitment", "number", "date", "entity", "statistic", "regulation", "other",
               "placeholder"}
ORIGINS = {"fabricated", "altered", "sourced", "elaborated", "not_checked"}
WORLDS = {None, "verified", "false", "not_found"}

REPORT_FIELDS = ("document", "language", "sources_provided", "sources", "findings", "contradictions")
FINDING_FIELDS = (
    "id", "location", "quote", "claim_type", "origin", "source_refs",
    "world", "web_sources", "correction", "note", "suggestion",
)


def _validate_finding(f: dict, sources_provided: bool) -> list[str]:
    fid = f.get("id", "?")
    missing = [k for k in FINDING_FIELDS if k not in f]
    if missing:
        return [f"{fid}: eksik alan(lar): {', '.join(missing)}"]

    errors: list[str] = []
    origin, world = f["origin"], f["world"]
    refs, links = f["source_refs"] or [], f["web_sources"] or []

    if f["claim_type"] not in CLAIM_TYPES:
        errors.append(f"{fid}: geçersiz claim_type: {f['claim_type']!r}")
    if origin not in ORIGINS:
        errors.append(f"{fid}: geçersiz origin: {origin!r}")
    if world not in WORLDS:
        errors.append(f"{fid}: geçersiz world: {world!r}")

    if origin in ("sourced", "altered") and not refs:
        errors.append(f"{fid}: origin={origin} ama source_refs boş")
    if origin == "fabricated" and refs:
        errors.append(f"{fid}: origin=fabricated ama source_refs dolu")
    if not sources_provided and origin != "not_checked":
        errors.append(f"{fid}: kaynak verilmedi, origin yalnızca not_checked olabilir (şu an {origin!r})")

    if origin == "elaborated":
        if refs:
            errors.append(f"{fid}: origin=elaborated ama source_refs dolu; kaynak varsa sourced/altered kullan")
        if f["claim_type"] == "commitment":
            errors.append(f"{fid}: claim_type=commitment origin=elaborated olamaz; kaynaksız taahhüt origin=fabricated olmalı")

    if f["claim_type"] == "placeholder":
        if origin != "not_checked":
            errors.append(f"{fid}: claim_type=placeholder ama origin={origin!r}; origin=not_checked olmalı")
        if world is not None:
            errors.append(f"{fid}: claim_type=placeholder ama world dolu; world null olmalı")
        if refs:
            errors.append(f"{fid}: claim_type=placeholder ama source_refs dolu; boş olmalı")

    if world is not None:
        if origin != "not_checked":
            errors.append(f"{fid}: world dolu ama origin={origin!r}; dünya bilgisinde origin=not_checked olmalı (kaynak kontrolü yapılmaz)")
        if refs:
            errors.append(f"{fid}: world dolu ama source_refs dolu; source_refs boş olmalı")
        if f["claim_type"] == "commitment":
            errors.append(f"{fid}: claim_type=commitment ama world dolu; taahhüdün world değeri null olmalı")

    if world == "verified" and not links:
        errors.append(f"{fid}: world=verified ama web_sources boş (linksiz ✅ yasak)")
    if world == "false":
        if not links:
            errors.append(f"{fid}: world=false ama web_sources boş")
        if not f["correction"]:
            errors.append(f"{fid}: world=false ama correction boş")
    return errors


def _validate_contradiction(i: int, c: object) -> list[str]:
    name = f"contradictions[{i}]"
    if not isinstance(c, dict):
        return [f'{name}: JSON nesnesi olmalı ({{"a": ..., "b": ..., "note": ...}})']

    errors: list[str] = []
    sides: dict[str, tuple] = {}
    for key in ("a", "b"):
        side = c.get(key)
        if not isinstance(side, dict):
            errors.append(f'{name}.{key}: nesne olmalı ({{"location": ..., "quote": ...}})')
            continue
        for field in ("location", "quote"):
            value = side.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{name}.{key}.{field}: boş olmayan metin olmalı")
        sides[key] = (side.get("location"), side.get("quote"))
    if "note" not in c:
        errors.append(f"{name}: eksik alan: note (boş metin olabilir)")
    elif not isinstance(c["note"], str):
        errors.append(f"{name}.note: metin olmalı (boş metin olabilir)")
    if len(sides) == 2 and sides["a"] == sides["b"]:
        errors.append(f"{name}: a ve b aynı (location ve quote aynı); çelişen iki farklı yeri alıntıla")
    return errors


def validate(report: dict) -> list[str]:
    """Hata mesajlarının listesini döner; boş liste geçerli demektir."""
    if not isinstance(report, dict):
        return ["rapor bir JSON nesnesi olmalı"]
    missing = [k for k in REPORT_FIELDS if k not in report]
    if missing:
        return [f"rapor: eksik alan(lar): {', '.join(missing)}"]

    errors: list[str] = []
    if report["language"] not in LANGUAGES:
        errors.append(f"language 'tr' ya da 'en' olmalı (şu an {report['language']!r})")
    if not isinstance(report["sources_provided"], bool):
        errors.append("sources_provided true/false olmalı")
    if not isinstance(report["contradictions"], list):
        errors.append("contradictions bir liste olmalı (çelişki yoksa boş liste [])")
    else:
        for i, c in enumerate(report["contradictions"]):
            errors.extend(_validate_contradiction(i, c))
    if not isinstance(report["findings"], list):
        return errors + ["findings bir liste olmalı"]

    for f in report["findings"]:
        if not isinstance(f, dict):
            errors.append("her bulgu bir JSON nesnesi olmalı")
            continue
        errors.extend(_validate_finding(f, report["sources_provided"] is True))
    return errors


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Kullanım: python scripts/findings.py findings.json", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    with open(argv[1], encoding="utf-8") as fh:
        report = json.load(fh)
    errors = validate(report)
    for e in errors:
        print(e)
    if not errors:
        print("OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
