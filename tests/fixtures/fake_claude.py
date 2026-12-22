"""Testler için sahte `claude` CLI: stream-json satırları basar, findings.json yazar.

Ortam değişkenleriyle sürülür:
- FAKE_CLAUDE_MODE: ok | no_findings | invalid | invalid_then_ok | exit3 | sleep (varsayılan ok)
- FAKE_CLAUDE_LOG: her çağrının argv'si (program adı hariç) bu dosyaya bir JSON satırı olarak eklenir

Çalışma klasörü iş klasörüdür (app_runner cwd=job.dir verir); findings.json oraya yazılır.
Satırlar Task 0'daki gerçek stream-json örneklerinin sade halidir.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

SESSION = "80980e39-150e-4b3a-bcd6-b92b7b015377"

VALID_REPORT = {
    "document": "belge.md",
    "language": "tr",
    "sources_provided": False,
    "sources": [],
    "findings": [{
        "id": "F1",
        "location": "1. paragraf",
        "quote": "Ekip 3 kişi",
        "claim_type": "number",
        "origin": "not_checked",
        "source_refs": [],
        "world": "false",
        "web_sources": ["https://example.org/ekip"],
        "correction": "doğrusu 5 kişi",
        "note": "",
        "suggestion": "",
    }],
    "contradictions": [],
}

# Şemaya uymayan rapor: findings.validate hata döner (origin ve alanlar eksik/yanlış)
INVALID_REPORT = {
    "document": "belge.md",
    "language": "xx",
    "sources_provided": False,
    "sources": [],
    "findings": [{"id": "F1", "quote": "Ekip 3 kişi", "origin": "uydurma"}],
    "contradictions": [],
}


def emit(event: dict) -> None:
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


def tool_use(name: str, inp: dict) -> dict:
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_fake", "name": name, "input": inp}]},
        "session_id": SESSION}


def write_findings(report: dict) -> None:
    path = Path.cwd() / "findings.json"
    emit(tool_use("Write", {"file_path": str(path), "content": "…"}))
    path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    argv = sys.argv[1:]
    log = os.environ.get("FAKE_CLAUDE_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(argv) + "\n")
    mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
    resumed = "--resume" in argv

    emit({"type": "system", "subtype": "init", "cwd": str(Path.cwd()), "session_id": SESSION,
          "tools": ["Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch"],
          "permissionMode": "acceptEdits"})
    if mode == "sleep":
        time.sleep(60)
        return 0
    if mode == "exit3":
        sys.stdout.write("Error: something went wrong\n")
        sys.stdout.flush()
        return 3
    emit(tool_use("Read", {"file_path": str(Path.cwd() / "belge.text.txt")}))
    emit(tool_use("WebSearch", {"query": "ekip 3 kişi"}))
    if mode == "ok" or (mode == "invalid_then_ok" and resumed):
        write_findings(VALID_REPORT)
    elif mode in ("invalid", "invalid_then_ok"):
        write_findings(INVALID_REPORT)
    emit({"type": "result", "subtype": "success", "is_error": False, "result": "bitti",
          "session_id": SESSION, "stop_reason": "end_turn"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
