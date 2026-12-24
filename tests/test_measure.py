import json

from measure import agreement, found, main
from score import score


def pair(a, b):
    return {"a": {"location": "x", "quote": a}, "b": {"location": "y", "quote": b}, "note": ""}


def test_found_plain_and_regex_either_direction():
    runs = [pair("8 gönüllüyle deneme", "5 gönüllü katıldı")]
    assert found(runs, {"name": "g", "a": "5 gönüllü", "b": "8 gönüllü"})
    assert found(runs, {"name": "g", "a": r"^5\b", "b": r"^8\b", "regex": True})
    assert not found(runs, {"name": "g", "a": r"^5\b", "b": r"^9\b", "regex": True})


def test_agreement():
    x = pair("Uygulama mağazada yayında", "Uygulamanın kodlanmasına başlanacak")
    flipped_longer = pair("Mayıs ayında uygulamanın kodlanmasına başlanacak", "Uygulama mağazada yayında")
    other = pair("Ekip dört kişi", "Üç kişiyiz")
    assert agreement([x], [flipped_longer]) == 1.0
    assert agreement([x], [other]) == 0.0
    assert agreement([x, other], [x]) == 2 / 3
    assert agreement([], []) == 1.0
    assert agreement([x], []) == 0.0


def test_max_contradictions():
    report = {"findings": [], "sources_provided": False, "contradictions": [pair("a", "b"), pair("c", "d")]}
    assert not score(report, {"max_contradictions": 1}).passed
    assert score(report, {"max_contradictions": 2}).passed
    assert score(report, {}).passed


def test_main_prints_summary(tmp_path, capsys):
    (tmp_path / "e.json").write_text(json.dumps(
        {"must_contradict": [{"name": "gönüllü", "a": "8 gönüllü", "b": "5 gönüllü"}]}), encoding="utf-8")
    for name, items in (("1.json", [pair("8 gönüllü", "5 gönüllü")]), ("2.json", [])):
        (tmp_path / name).write_text(json.dumps({"contradictions": items}), encoding="utf-8")
    assert main(["measure.py", *(str(tmp_path / n) for n in ("e.json", "1.json", "2.json"))]) == 0
    out = capsys.readouterr().out
    assert "bilinen 1/1" in out and "bilinen 0/1" in out and "gönüllü: 1/2" in out and "ortalama 0%" in out
