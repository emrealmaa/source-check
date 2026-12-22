import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from findings import validate

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "findings.py"


def finding(**overrides):
    base = {
        "id": "F1",
        "location": "s.7 / 4.2 Hedefler",
        "quote": "ekip 3 kişi",
        "claim_type": "number",
        "origin": "sourced",
        "source_refs": [{"source": "notlarim.txt", "quote": "3 kişiyiz"}],
        "world": None,
        "web_sources": [],
        "correction": None,
        "note": "",
        "suggestion": "",
    }
    base.update(overrides)
    return base


def report(*findings, **overrides):
    base = {
        "document": "form.docx",
        "language": "tr",
        "sources_provided": True,
        "sources": ["bu sohbet", "notlarim.txt"],
        "findings": list(findings) or [finding()],
        "contradictions": [],
    }
    base.update(overrides)
    return base


def test_valid_report_has_no_errors():
    assert validate(report()) == []


# sourced / altered → source_refs zorunlu
def test_sourced_without_refs_is_error():
    assert validate(report(finding(origin="sourced", source_refs=[])))


def test_altered_without_refs_is_error():
    assert validate(report(finding(origin="altered", source_refs=[])))


def test_altered_with_ref_ok():
    assert validate(report(finding(origin="altered"))) == []


def test_altered_multiple_sources_ok():
    refs = [
        {"source": "notlarim.txt", "quote": "3 kişiyiz"},
        {"source": "bu sohbet", "quote": "4 kişilik ekip"},
    ]
    assert validate(report(finding(origin="altered", source_refs=refs))) == []


# fabricated → source_refs boş olmalı
def test_fabricated_with_refs_is_error():
    assert validate(report(finding(origin="fabricated")))


def test_fabricated_without_refs_ok():
    assert validate(report(finding(origin="fabricated", source_refs=[]))) == []


# verified → link zorunlu
def test_verified_without_web_sources_is_error():
    assert validate(report(finding(origin="not_checked", source_refs=[], world="verified", web_sources=[])))


def test_verified_with_link_ok():
    f = finding(origin="not_checked", source_refs=[], world="verified", web_sources=["https://www.tuik.gov.tr/x"])
    assert validate(report(f)) == []


# false → link ve doğrusu zorunlu
def test_false_without_web_sources_is_error():
    assert validate(report(finding(origin="not_checked", source_refs=[], world="false", web_sources=[], correction="doğrusu 5")))


def test_false_without_correction_is_error():
    assert validate(report(finding(origin="not_checked", source_refs=[], world="false", web_sources=["https://a.org"], correction=None)))


def test_false_with_link_and_correction_ok():
    f = finding(origin="not_checked", source_refs=[], world="false", web_sources=["https://a.org"], correction="doğrusu 5")
    assert validate(report(f)) == []


# kaynak yoksa sadece not_checked
def test_no_sources_with_fabricated_is_error():
    f = finding(origin="fabricated", source_refs=[])
    assert validate(report(f, sources_provided=False, sources=[]))


def test_no_sources_with_not_checked_ok():
    f = finding(origin="not_checked", source_refs=[])
    assert validate(report(f, sources_provided=False, sources=[])) == []


# dil
def test_language_must_be_tr_or_en():
    assert validate(report(language="de"))


def test_language_en_ok():
    assert validate(report(language="en")) == []


# değer kümeleri
def test_unknown_origin_is_error():
    assert validate(report(finding(origin="maybe")))


def test_unknown_world_is_error():
    assert validate(report(finding(origin="not_checked", source_refs=[], world="true")))


def test_unknown_claim_type_is_error():
    assert validate(report(finding(claim_type="opinion")))


def test_missing_finding_field_is_error():
    f = finding()
    del f["quote"]
    assert validate(report(f))


def test_error_message_names_finding_id():
    errors = validate(report(finding(id="F9", origin="fabricated")))
    assert any("F9" in e for e in errors)


def test_validate_does_not_mutate_input():
    r = report()
    before = copy.deepcopy(r)
    validate(r)
    assert r == before


def test_cli_exit_codes(tmp_path):
    good = tmp_path / "good.json"
    bad = tmp_path / "bad.json"
    good.write_text(json.dumps(report(), ensure_ascii=False), encoding="utf-8")
    bad.write_text(json.dumps(report(language="de")), encoding="utf-8")
    assert subprocess.run([sys.executable, str(SCRIPT), str(good)], capture_output=True).returncode == 0
    proc = subprocess.run([sys.executable, str(SCRIPT), str(bad)], capture_output=True)
    assert proc.returncode == 1
    assert b"language" in proc.stdout + proc.stderr


# placeholder → origin not_checked, world None, source_refs boş
def placeholder(**overrides):
    base = dict(claim_type="placeholder", origin="not_checked", source_refs=[], world=None)
    base.update(overrides)
    return finding(**base)


def test_placeholder_ok():
    assert validate(report(placeholder())) == []


def test_placeholder_with_sourced_origin_is_error():
    errors = validate(report(placeholder(id="F3", origin="sourced",
                                         source_refs=[{"source": "n.txt", "quote": "x"}])))
    assert any("F3" in e and "origin" in e for e in errors)


def test_placeholder_with_world_is_error():
    errors = validate(report(placeholder(id="F3", world="not_found")))
    assert any("F3" in e and "world" in e for e in errors)


def test_placeholder_with_refs_is_error():
    errors = validate(report(placeholder(id="F3", source_refs=[{"source": "n.txt", "quote": "x"}])))
    assert any("F3" in e and "source_refs" in e for e in errors)


def test_placeholder_ok_without_sources():
    assert validate(report(placeholder(), sources_provided=False, sources=[])) == []


# elaborated → source_refs boş, commitment olamaz
def elaborated(**overrides):
    base = dict(origin="elaborated", source_refs=[])
    base.update(overrides)
    return finding(**base)


def test_elaborated_ok():
    assert validate(report(elaborated())) == []


def test_elaborated_with_refs_is_error():
    errors = validate(report(elaborated(id="F4", source_refs=[{"source": "n.txt", "quote": "x"}])))
    assert any("F4" in e and "source_refs" in e for e in errors)


def test_elaborated_commitment_is_error():
    errors = validate(report(elaborated(id="F4", claim_type="commitment")))
    assert any("F4" in e and "commitment" in e and "fabricated" in e for e in errors)


def test_fabricated_commitment_ok():
    f = finding(claim_type="commitment", origin="fabricated", source_refs=[])
    assert validate(report(f)) == []


def test_elaborated_without_sources_is_error():
    errors = validate(report(elaborated(id="F4"), sources_provided=False, sources=[]))
    assert any("F4" in e and "origin" in e for e in errors)


# world dolu → origin not_checked, source_refs boş
def test_world_with_sourced_origin_is_error():
    f = finding(origin="sourced", world="verified", web_sources=["https://a.org"])
    errors = validate(report(f))
    assert any("F1" in e and "world" in e and "not_checked" in e for e in errors)


def test_world_with_fabricated_origin_is_error():
    f = finding(origin="fabricated", source_refs=[], world="not_found")
    assert validate(report(f))


def test_world_with_altered_origin_is_error():
    f = finding(origin="altered", world="not_found")
    assert validate(report(f))


def test_world_with_elaborated_origin_is_error():
    f = finding(origin="elaborated", source_refs=[], world="not_found")
    assert validate(report(f))


def test_world_with_refs_is_error():
    f = finding(origin="not_checked", world="not_found")
    errors = validate(report(f))
    assert any("F1" in e and "source_refs" in e for e in errors)


def test_world_not_found_with_not_checked_ok():
    f = finding(origin="not_checked", source_refs=[], world="not_found")
    assert validate(report(f)) == []


# commitment → world None
def test_commitment_with_world_is_error():
    f = finding(claim_type="commitment", origin="not_checked", source_refs=[], world="not_found")
    errors = validate(report(f))
    assert any("F1" in e and "commitment" in e and "world" in e for e in errors)


def test_commitment_without_world_ok():
    f = finding(claim_type="commitment", origin="sourced")
    assert validate(report(f)) == []


# belge içi çelişkiler → rapor düzeyinde zorunlu liste
def contradiction(**overrides):
    base = {
        "a": {"location": "s.2 / Özet", "quote": "tüm üretim yerli"},
        "b": {"location": "s.5 / Tedarik", "quote": "çip ithal edilecek"},
        "note": "yerli üretim iddiası ithalatla çelişiyor",
    }
    base.update(overrides)
    return base


def test_contradictions_missing_is_error():
    r = report()
    del r["contradictions"]
    errors = validate(r)
    assert errors and any("contradictions" in e for e in errors)


def test_contradictions_must_be_list():
    errors = validate(report(contradictions={"a": 1}))
    assert errors and any("contradictions" in e and "liste" in e for e in errors)


def test_contradictions_empty_list_ok():
    assert validate(report(contradictions=[])) == []


def test_contradiction_valid_ok():
    assert validate(report(contradictions=[contradiction()])) == []


def test_contradiction_empty_note_ok():
    assert validate(report(contradictions=[contradiction(note="")])) == []


def test_contradiction_ok_without_sources():
    r = report(finding(origin="not_checked", source_refs=[]), sources_provided=False,
               sources=[], contradictions=[contradiction()])
    assert validate(r) == []


def test_contradiction_item_must_be_object():
    errors = validate(report(contradictions=["çelişki"]))
    assert errors and any("contradictions[0]" in e for e in errors)


def test_contradiction_side_must_be_object():
    errors = validate(report(contradictions=[contradiction(a="s.2 tüm üretim yerli")]))
    assert errors and any("contradictions[0]" in e and "a" in e for e in errors)


def test_contradiction_missing_note_is_error():
    c = contradiction()
    del c["note"]
    errors = validate(report(contradictions=[c]))
    assert errors and any("contradictions[0]" in e and "note" in e for e in errors)


def test_contradiction_missing_quote_is_error():
    c = contradiction(b={"location": "s.5 / Tedarik"})
    errors = validate(report(contradictions=[contradiction(), c]))
    assert errors and any("contradictions[1]" in e and "b" in e and "quote" in e for e in errors)


def test_contradiction_empty_location_is_error():
    c = contradiction(a={"location": "  ", "quote": "tüm üretim yerli"})
    errors = validate(report(contradictions=[c]))
    assert errors and any("contradictions[0]" in e and "a" in e and "location" in e for e in errors)


def test_contradiction_non_string_quote_is_error():
    c = contradiction(a={"location": "s.2", "quote": 5})
    errors = validate(report(contradictions=[c]))
    assert errors and any("contradictions[0]" in e and "quote" in e for e in errors)


def test_contradiction_identical_sides_is_error():
    side = {"location": "s.2 / Özet", "quote": "tüm üretim yerli"}
    errors = validate(report(contradictions=[contradiction(a=dict(side), b=dict(side))]))
    assert errors and any("contradictions[0]" in e and "aynı" in e for e in errors)


def test_contradiction_same_quote_different_location_ok():
    a = {"location": "s.2 / Özet", "quote": "tüm üretim yerli"}
    b = {"location": "s.5 / Tedarik", "quote": "tüm üretim yerli"}
    assert validate(report(contradictions=[contradiction(a=a, b=b)])) == []


# --- tip denetimi: hatalı tip çökme değil, hata mesajı üretmeli ---
@pytest.mark.parametrize("overrides", [
    {"source_refs": ["notlar.txt"]},
    {"source_refs": [{"source": "n"}]},
    {"source_refs": [{"source": "n", "quote": " "}]},
    {"source_refs": "notlar.txt"},
    {"quote": None},
    {"quote": " "},
    {"location": None},
    {"note": 5},
    {"suggestion": []},
    {"correction": 3},
    {"origin": ["sourced"]},
    {"world": ["verified"]},
    {"claim_type": ["number"]},
    {"id": None},
])
def test_wrong_finding_types_are_errors(overrides):
    assert validate(report(finding(**overrides)))


@pytest.mark.parametrize("links", ["https://a.b", [{"url": "https://a.b"}], ["hafizam"],
                                   ["https://a.b\n# x"], [""], ["https://"]])
def test_web_sources_must_be_list_of_urls(links):
    f = finding(claim_type="statistic", origin="not_checked", source_refs=[],
                world="verified", web_sources=links)
    assert validate(report(f))


@pytest.mark.parametrize("overrides", [
    {"sources": None}, {"sources": "notlar.txt"}, {"sources": [1]},
    {"document": None}, {"language": ["tr"]},
])
def test_wrong_report_types_are_errors(overrides):
    assert validate(report(**overrides))


def test_null_optional_texts_ok():
    assert validate(report(finding(note=None, suggestion=None, correction=None))) == []


def test_duplicate_ids_are_errors():
    errors = validate(report(finding(id="F1"), finding(id="F1", quote="başka")))
    assert any("F1" in e for e in errors)


# --- hüküm kuralları (bkz. verdicts.md) ---
@pytest.mark.parametrize("claim_type", ["statistic", "regulation"])
def test_world_claim_types_need_world_verdict(claim_type):
    assert validate(report(finding(claim_type=claim_type, origin="fabricated", source_refs=[])))
    assert validate(report(finding(claim_type=claim_type, origin="not_checked", source_refs=[],
                                   world="not_found"))) == []


@pytest.mark.parametrize("claim_type", ["number", "commitment"])
def test_not_checked_needs_reason_when_sources_given(claim_type):
    f = finding(claim_type=claim_type, origin="not_checked", source_refs=[])
    assert validate(report(f))
    assert validate(report(f, sources_provided=False, sources=[])) == []


def test_cli_reads_json_with_bom(tmp_path):
    path = tmp_path / "f.json"
    path.write_text(json.dumps(report()), encoding="utf-8-sig")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True)
    assert proc.returncode == 0


# nearest: yalnızca fabricated/elaborated, kaynak verilmişse, üç alan da dolu
NEAREST = {"source": "notlarim.txt", "quote": "3 kişiyiz", "change": "3 kişi 30 kişi olmuş"}


def test_nearest_ok_on_fabricated():
    assert validate(report(finding(origin="fabricated", source_refs=[], nearest=NEAREST))) == []


def test_nearest_ok_on_elaborated():
    assert validate(report(finding(origin="elaborated", source_refs=[], nearest=NEAREST))) == []


def test_nearest_rejected_on_sourced():
    errors = validate(report(finding(origin="sourced", nearest=NEAREST)))
    assert any("nearest" in e for e in errors)


def test_nearest_rejected_without_sources():
    errors = validate(report(finding(origin="not_checked", source_refs=[], world="not_found",
                                     nearest=NEAREST), sources_provided=False, sources=[]))
    assert any("nearest" in e for e in errors)


@pytest.mark.parametrize("field", ["source", "quote", "change"])
@pytest.mark.parametrize("value", ["", "   "])
def test_nearest_empty_field_rejected(field, value):
    near = {**NEAREST, field: value}
    errors = validate(report(finding(origin="fabricated", source_refs=[], nearest=near)))
    assert any("nearest" in e for e in errors)
