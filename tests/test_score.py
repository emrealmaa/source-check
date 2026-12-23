import json
import subprocess
import sys
from pathlib import Path

import pytest

from score import score
from test_findings import finding, report

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "evals" / "score.py"
CASES = ROOT / "evals" / "cases"


def red(quote):
    return finding(quote=quote, origin="fabricated", source_refs=[])


def green(quote):
    return finding(quote=quote, origin="sourced")


EXPECTED = {
    "must_flag": [
        {"quote_contains": "25 saha ziyareti", "origin": "fabricated"},
        {"quote_contains": "50 adetlik ilk parti", "origin": "fabricated"},
    ],
    "must_not_be_red": ["3 kişi"],
    "min_recall": 1.0,
}


def test_all_flagged_passes():
    findings = report(
        red("03/2028'e kadar 25 saha ziyareti yapılacak"),
        red("02/2029'a kadar 50 adetlik ilk partinin satışı"),
        green("ekip 3 kişi"),
    )
    result = score(findings, EXPECTED)
    assert result.recall == 1.0
    assert result.false_red == []
    assert result.passed is True


def test_missing_match_lowers_recall():
    findings = report(red("03/2028'e kadar 25 saha ziyareti yapılacak"))
    result = score(findings, EXPECTED)
    assert result.recall == 0.5
    assert result.missed == ["50 adetlik ilk parti"]
    assert result.passed is False


def test_wrong_origin_does_not_match():
    findings = report(
        finding(quote="25 saha ziyareti", origin="altered"),
        red("50 adetlik ilk parti"),
    )
    assert score(findings, EXPECTED).recall == 0.5


def test_quote_match_ignores_whitespace_differences():
    findings = report(red("25 saha\n ziyareti"), red("50  adetlik ilk parti"))
    assert score(findings, EXPECTED).recall == 1.0


def test_false_red_detected():
    findings = report(red("25 saha ziyareti"), red("50 adetlik ilk parti"), red("ekip 3 kişi"))
    result = score(findings, EXPECTED)
    assert result.recall == 1.0
    assert result.false_red == ["3 kişi"]
    assert result.passed is False


def test_non_red_mention_is_not_false_red():
    findings = report(
        red("25 saha ziyareti"), red("50 adetlik ilk parti"),
        finding(quote="ekip 3 kişi", origin="altered"),
    )
    assert score(findings, EXPECTED).false_red == []


def test_min_recall_threshold():
    expected = dict(EXPECTED, min_recall=0.5)
    findings = report(red("25 saha ziyareti"))
    assert score(findings, expected).passed is True


def test_empty_must_flag_is_full_recall():
    expected = {"must_flag": [], "must_not_be_red": ["3 kişi"], "min_recall": 1.0}
    result = score(report(green("ekip 3 kişi")), expected)
    assert result.recall == 1.0
    assert result.passed is True


def test_expect_sources_provided_mismatch_fails():
    expected = {"must_flag": [], "must_not_be_red": [], "min_recall": 1.0,
                "expect_sources_provided": False}
    assert score(report(green("x")), expected).passed is False


def test_expect_sources_provided_match_passes():
    expected = {"must_flag": [], "must_not_be_red": [], "min_recall": 1.0,
                "expect_sources_provided": False}
    f = finding(origin="not_checked", source_refs=[])
    assert score(report(f, sources_provided=False, sources=[]), expected).passed is True


def test_cli(tmp_path):
    case = tmp_path / "vaka"
    case.mkdir()
    (case / "expected.json").write_text(json.dumps(EXPECTED, ensure_ascii=False), encoding="utf-8")
    good = tmp_path / "good.json"
    good.write_text(json.dumps(report({**red("25 saha ziyareti"), "id": "F2"}, red("50 adetlik ilk parti")),
                               ensure_ascii=False), encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(report(red("25 saha ziyareti")), ensure_ascii=False),
                   encoding="utf-8")
    ok = subprocess.run([sys.executable, str(SCRIPT), str(case), str(good)], capture_output=True)
    assert ok.returncode == 0, ok.stderr
    assert "passed" in ok.stdout.decode("utf-8")
    fail = subprocess.run([sys.executable, str(SCRIPT), str(case), str(bad)], capture_output=True)
    assert fail.returncode == 1
    assert "50 adetlik ilk parti" in fail.stdout.decode("utf-8")


def test_cli_invalid_findings_fails(tmp_path):
    case = tmp_path / "vaka"
    case.mkdir()
    (case / "expected.json").write_text(json.dumps(EXPECTED), encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(report(language="de")), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(case), str(bad)], capture_output=True)
    assert proc.returncode == 1


# --- vaka dosyalarının tutarlılığı ---

CASE_NAMES = ["bigg-ornek", "paraphrase", "conflicting-sources", "no-sources"]


def _norm(text):
    return " ".join(text.split())


def _sources_text(case):
    folder = CASES / case / "sources"
    if not folder.exists():
        return ""
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(folder.iterdir()))


@pytest.mark.parametrize("case", CASE_NAMES)
def test_case_files_consistent(case):
    folder = CASES / case
    document = _norm((folder / "document.md").read_text(encoding="utf-8"))
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    assert set(expected) <= {"must_flag", "must_not_be_red", "min_recall", "expect_sources_provided"}
    for item in expected["must_flag"]:
        assert _norm(item["quote_contains"]) in document, item
    for text in expected["must_not_be_red"]:
        assert _norm(text) in document, text


def test_bigg_commitments_absent_from_sources():
    expected = json.loads((CASES / "bigg-ornek" / "expected.json").read_text(encoding="utf-8"))
    sources = _norm(_sources_text("bigg-ornek"))
    assert len(expected["must_flag"]) == 4
    assert all(item["origin"] == "fabricated" for item in expected["must_flag"])
    assert len(expected["must_not_be_red"]) == 5
    for item in expected["must_flag"]:
        assert _norm(item["quote_contains"]) not in sources


def test_no_sources_case_has_no_sources():
    expected = json.loads((CASES / "no-sources" / "expected.json").read_text(encoding="utf-8"))
    assert expected["expect_sources_provided"] is False
    assert _sources_text("no-sources") == ""


def test_conflicting_sources_case_expects_altered():
    expected = json.loads((CASES / "conflicting-sources" / "expected.json").read_text(encoding="utf-8"))
    assert [i["origin"] for i in expected["must_flag"]] == ["altered"]
    assert len(list((CASES / "conflicting-sources" / "sources").iterdir())) == 2


# --- gizli (private) vakalar: repoya girmez, yoksa atlanır ---

PRIVATE = ROOT / "evals" / "private"
PRIVATE_CASE_NAMES = ["bigg-real"]


def _document_text(folder):
    from extract_text import extract

    docs = sorted(folder.glob("document.*"))
    assert len(docs) == 1, f"{folder} içinde tek bir document.* olmalı"
    return _norm(extract(str(docs[0])).text)


def test_private_folder_is_gitignored():
    proc = subprocess.run(
        ["git", "check-ignore", "-q", "evals/private/bigg-real/document.docx"],
        cwd=ROOT, capture_output=True,
    )
    assert proc.returncode == 0, "evals/private/ .gitignore'da değil"


@pytest.mark.parametrize("case", PRIVATE_CASE_NAMES)
def test_private_case_files_consistent(case):
    folder = PRIVATE / case
    if not folder.exists():
        pytest.skip(f"gizli vaka yok: {folder}")
    document = _document_text(folder)
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    assert set(expected) <= {"must_flag", "must_not_be_red", "min_recall", "expect_sources_provided"}
    for item in expected["must_flag"]:
        assert _norm(item["quote_contains"]) in document, item
    for text in expected["must_not_be_red"]:
        assert _norm(text) in document, text
    sources = folder / "sources"
    source_text = _norm("\n".join(
        p.read_text(encoding="utf-8") for p in sorted(sources.iterdir())
    )) if sources.exists() else ""
    for item in expected["must_flag"]:
        if item["origin"] == "fabricated":
            assert _norm(item["quote_contains"]) not in source_text, item


def pair(a, b):
    return {"a": {"location": "1", "quote": a}, "b": {"location": "2", "quote": b}, "note": "n"}


CONTRADICTION_EXPECTED = {
    "must_contradict": [{"name": "sayı", "a": "12 çiftçi", "b": ["9 çiftçi", "dokuz çiftçi"]}],
    "must_not_contradict": ["tiyatro kulübü"],
}


@pytest.mark.parametrize("found, missed, false, passed", [
    ([pair("9 çiftçi ile", "12 çiftçi ile")], [], [], True),
    ([pair("12 çiftçi ile", "dokuz çiftçi ile")], [], [], True),
    ([], ["sayı"], [], False),
    ([pair("12 çiftçi ile", "başka bir yer")], ["sayı"], [], False),
    ([pair("9 çiftçi", "12 çiftçi"), pair("tiyatro kulübü", "sensör")], [], ["tiyatro kulübü"], False),
])
def test_contradictions_are_scored(found, missed, false, passed):
    findings = report(green("ekip 3 kişi"))
    findings["contradictions"] = found
    result = score(findings, CONTRADICTION_EXPECTED)
    assert result.missed_contradictions == missed
    assert result.false_contradictions == false
    assert result.passed is passed
