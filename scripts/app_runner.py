"""Yükleme sayfasının iş çalıştırıcısı: metni çıkarır, `claude -p` çalıştırır, raporu basar.

Kesin adımları sunucu yapar (tasarım §10.1): 1) `extract_text.extract` ile
`belge.text.txt`, 5) `findings.validate` + `render_report.render` (Markdown önce)
+ `render_html.build_html` + `render_html.headline`. Claude yalnızca
`findings.json` yazar ve `findings.py` OK diyene kadar düzeltir (adım 2-4).
İlerleme claude'un stream-json satırlarından yaklaşık olarak çıkarılır.
Aynı anda tek iş çalışır; yuva (`CURRENT`) ve kilit (`LOCK`) bu modüldedir.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SKILL_DIR = Path(__file__).resolve().parent.parent
TIMEOUT_S = 20 * 60
TAIL = 20
STEPS = ["Metin okunuyor", "İddialar çıkarılıyor", "Kaynaklarla karşılaştırılıyor",
         "Web'de doğrulanıyor", "Rapor hazırlanıyor"]
ALLOWED_TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch"]

ERR_NO_CLAUDE = "Claude Code bulunamadı. Kurulum: https://claude.com/claude-code"
ERR_NO_REPORT = "Rapor üretilemedi"
ERR_INVALID = "Kontrol sonucu geçersiz"
ERR_TIMEOUT = "Zaman aşımı (20 dakika)"
ERR_BUSY = "Bir kontrol zaten sürüyor"


def _claude_cmd() -> list[str]:
    raw = os.environ.get("SOURCE_CHECK_CLAUDE")
    if raw:
        try:
            cmd = json.loads(raw)
        except ValueError:
            cmd = None
        if isinstance(cmd, list) and cmd and all(isinstance(c, str) for c in cmd):
            return cmd
        print("UYARI: SOURCE_CHECK_CLAUDE bir JSON dizi olmalı; 'claude' kullanılıyor", file=sys.stderr)
    return ["claude"]


CLAUDE_CMD: list[str] = _claude_cmd()

LOCK = threading.Lock()
# job: çalışan Job; proc: claude süreci; cancel/timeout: durdurma nedeni
CURRENT: dict = {"job": None, "proc": None, "cancel": False, "timeout": False}


class JobBusy(Exception):
    """Başka bir kontrol zaten çalışıyor."""


class JobNotStartable(Exception):
    """İş başlatılamaz (belge yok ya da iş zaten başlamış)."""


# --- istem ---------------------------------------------------------------

def _python() -> str:
    return Path(sys.executable).as_posix()


def _sources(job) -> list[str]:
    folder = job.dir / "kaynaklar"
    return sorted(p.name for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []


def build_prompt(job, skill_dir: Path, python: str) -> str:
    """claude -p istemi. Dosya adları yalnızca bu metnin içinde geçer, ayrı argüman olmaz."""
    skill = skill_dir.as_posix()
    lines = [
        f"source-check skill'ini uygula: önce {skill}/SKILL.md dosyasını oku ve kurallarını uygula. "
        "Bu istemdeki kurallar SKILL.md'deki soru sorma adımlarının önüne geçer.",
        f"Belgenin metni bu klasördeki belge.text.txt dosyasında (özgün adı: {job.doc_name}). "
        "Metni sunucu çıkardı, extract_text.py'yi belge için yeniden çalıştırma. "
        "belge/ klasöründeki özgün belgeyi değiştirme. findings.json'da \"document\" alanı "
        f"\"{job.doc_name}\" olsun.",
    ]
    sources = [] if job.no_sources else _sources(job)
    if sources:
        lines.append("Kaynaklar kaynaklar/ klasöründeki şu dosyalar: " + ", ".join(sources) + ". "
                     ".docx ve .pdf kaynakları şu komutla oku: "
                     f"\"{python}\" \"{skill}/scripts/extract_text.py\" kaynaklar/<dosya-adı>")
    else:
        lines.append("Kaynak yok: kullanıcı kaynak vermedi. Kaynak yok, sorma, isteme; "
                     "sources_provided false ve sources [] ile devam et, yalnızca web doğrulaması yap.")
    lines += [
        "\"Bu sohbet\" bir kaynak değildir; bu istemdeki hiçbir şey belge için kaynak sayılmaz.",
        "Kullanıcıya asla soru sorma, cevap verecek kimse yok.",
        "Rapor basma adımını YAPMA (render_report.py çalıştırma, rapor dosyası yazma); yalnızca bu "
        "klasörde findings.json dosyasını yaz, sonra şu komutu çalıştır ve OK verene kadar düzelt:",
        f"\"{python}\" \"{skill}/scripts/findings.py\" findings.json",
    ]
    return "\n".join(lines)


def build_cmd(prompt: str) -> list[str]:
    return [*CLAUDE_CMD, "-p", prompt, "--output-format", "stream-json", "--verbose",
            "--permission-mode", "acceptEdits", "--allowedTools", *ALLOWED_TOOLS,
            f"Bash({_python()} *)", "--add-dir", SKILL_DIR.as_posix()]


# --- ilerleme ------------------------------------------------------------

def _tool_uses(event: dict) -> list[dict]:
    if event.get("type") != "assistant":
        return []
    content = (event.get("message") or {}).get("content")
    if not isinstance(content, list):
        return []
    return [c for c in content if isinstance(c, dict) and c.get("type") == "tool_use"]


def _basename(path: object) -> str:
    return str(path or "").replace("\\", "/").rsplit("/", 1)[-1].lower()


def step_from_event(event: dict, current: int) -> int:
    """stream-json satırından adım çıkarır; yalnızca ileri gider, 5'i sunucu verir."""
    step = current
    for use in _tool_uses(event):
        name = use.get("name")
        inp = use.get("input") if isinstance(use.get("input"), dict) else {}
        target = " ".join(str(inp.get(k) or "") for k in ("file_path", "path", "pattern", "command"))
        target = target.replace("\\", "/")
        if name in ("WebSearch", "WebFetch"):
            step = max(step, 4)
        elif name in ("Write", "Edit") and _basename(inp.get("file_path")) == "findings.json":
            step = max(step, 4)
        elif name == "Bash" and "findings.py" in target:
            step = max(step, 4)
        elif "kaynaklar/" in target or target.strip().endswith("kaynaklar"):
            step = max(step, 3)
        else:
            step = max(step, 2)
    return current if step <= current else min(step, 4)


def _short(text: object, n: int = 160) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _tool_label(use: dict) -> str:
    inp = use.get("input") if isinstance(use.get("input"), dict) else {}
    name = use.get("name", "?")
    if name in ("Read", "Write", "Edit"):
        detail = _basename(inp.get("file_path")) or ""
    elif name == "WebSearch":
        detail = inp.get("query", "")
    elif name == "WebFetch":
        detail = inp.get("url", "")
    elif name == "Bash":
        detail = inp.get("command", "")
    else:
        detail = inp.get("pattern") or inp.get("path") or ""
    return _short(f"{name}: {detail}" if detail else name)


def tail_lines(event: dict) -> list[str]:
    """Bir olaydan günlükte gösterilecek kısa satırlar (dev JSON değil)."""
    kind = event.get("type")
    out: list[str] = []
    if kind == "assistant":
        for c in (event.get("message") or {}).get("content") or []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use":
                out.append(_tool_label(c))
            elif c.get("type") == "text" and str(c.get("text", "")).strip():
                out.append(_short(c["text"]))
    elif kind == "user":
        content = (event.get("message") or {}).get("content")
        for c in content if isinstance(content, list) else []:
            if isinstance(c, dict) and c.get("type") == "tool_result":
                body = c.get("content")
                if isinstance(body, list):
                    body = " ".join(str(b.get("text", "")) for b in body if isinstance(b, dict))
                prefix = "Hata: " if c.get("is_error") else "Sonuç: "
                out.append(_short(prefix + str(body or "")))
    elif kind == "system" and event.get("subtype") == "permission_denied":
        out.append(_short(f"İzin verilmedi ({event.get('tool_name')}): {event.get('message', '')}"))
    elif kind == "result":
        out.append(_short(f"Claude bitti ({event.get('subtype')}): {event.get('result', '')}"))
    return out


# --- iş ------------------------------------------------------------------

def _save(job) -> None:
    """Windows'ta okuyan bir istek job.json'u kısa süre kilitleyebilir; birkaç kez dener."""
    for attempt in range(20):
        try:
            job.save()
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def _note(job, line: str) -> None:
    job.log_tail = (job.log_tail + [line])[-TAIL:]


def _fail(job, msg: str) -> None:
    job.state, job.error = "error", msg
    _save(job)


def _kill(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


def current_job(job_id: str):
    """Çalışan iş bu kimlikteyse bellekteki nesnesini döner (diskten okuma yarışı olmaz)."""
    with LOCK:
        job = CURRENT["job"]
        return job if job is not None and job.id == job_id else None


def start_job(job, no_sources: bool) -> None:
    """İşi 'running' yapar ve çalıştırıcı thread'i başlatır. JobBusy / JobNotStartable fırlatır."""
    with LOCK:
        if CURRENT["job"] is not None:
            raise JobBusy(ERR_BUSY)
        if job.state != "idle":
            raise JobNotStartable("Bu iş zaten başlatıldı")
        docs = [p for p in (job.dir / "belge").iterdir() if p.is_file()]
        if not docs:
            raise JobNotStartable("Önce bir belge yükle")
        job.no_sources = bool(no_sources) or not _sources(job)
        job.state, job.step, job.error, job.log_tail = "running", 1, None, []
        job.headline, job.started = None, time.time()
        _save(job)
        CURRENT.update(job=job, proc=None, cancel=False, timeout=False)
    threading.Thread(target=run_job, args=(job,), daemon=True, name=f"job-{job.id}").start()


def cancel_job(job) -> bool:
    """Çalışan işi durdurur; iş çalışmıyorsa False. Durumu çalıştırıcı thread yazar."""
    with LOCK:
        if CURRENT["job"] is None or CURRENT["job"].id != job.id:
            return False
        CURRENT["cancel"] = True
        proc = CURRENT["proc"]
    if proc is not None:
        _kill(proc)
    return True


def cancel_current() -> None:
    """Sunucu kapanırken çalışan claude sürecini (ve alt süreçlerini) sonlandırır."""
    with LOCK:
        job = CURRENT["job"]
    if job is not None:
        cancel_job(job)


def _stopped(job) -> bool:
    with LOCK:
        cancel, timeout = CURRENT["cancel"], CURRENT["timeout"]
    if timeout:
        _fail(job, ERR_TIMEOUT)
    elif cancel:
        job.state = "cancelled"
        _save(job)
    return cancel or timeout


def _on_timeout() -> None:
    with LOCK:
        CURRENT["timeout"] = True
        proc = CURRENT["proc"]
    if proc is not None:
        _kill(proc)


def _extract(job) -> str | None:
    """Adım 1: belge.text.txt yazar ve metni döner; okunamazsa işi hataya çeker, None döner."""
    from extract_text import UnreadableFile, _marker, extract

    doc = next(p for p in sorted((job.dir / "belge").iterdir()) if p.is_file())
    try:
        result = extract(str(doc))
    except UnreadableFile as exc:
        _fail(job, f"Belge okunamadı: {exc}")
        return None
    except ImportError as exc:
        _fail(job, f"Gerekli paket kurulu değil: {exc.name}")
        return None
    except ValueError as exc:
        _fail(job, str(exc))
        return None
    if not result.blocks:
        if result.warning == "no_text_layer":
            _fail(job, "Belgede metin katmanı yok (taranmış PDF olabilir). Metni seçilebilir bir PDF, "
                       ".docx ya da yapıştırılan metin olarak yükle.")
        else:
            _fail(job, "Belgede metin yok")
        return None
    parts: list[str] = []  # extract_text.py --out ile aynı biçim
    for block in result.blocks:
        marker = _marker(block)
        if marker:
            parts.append(marker + "\n")
        if block.text:
            parts.append(block.text + "\n")
        parts.append("\n")
    text = "".join(parts)
    (job.dir / "belge.text.txt").write_bytes(text.encode("utf-8"))
    if result.warning:
        _note(job, f"Uyarı: {result.warning}")
    return text


def _run_claude(job) -> bool:
    """Adım 2-4. Süreç bitince True; claude yoksa ya da durdurulduysa işi kapatır, False."""
    cmd = build_cmd(build_prompt(job, SKILL_DIR, _python()))
    if os.name == "nt":
        spawn = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    else:
        spawn = {"start_new_session": True}
    with LOCK:
        if CURRENT["cancel"]:
            proc = None
        else:
            try:
                proc = subprocess.Popen(cmd, cwd=job.dir, shell=False, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **spawn)
            except FileNotFoundError:
                proc = False
            else:
                CURRENT["proc"] = proc
    if proc is None:
        return not _stopped(job)
    if proc is False:
        _fail(job, ERR_NO_CLAUDE)
        return False
    timer = threading.Timer(TIMEOUT_S, _on_timeout)
    timer.daemon = True
    timer.start()
    try:
        with open(job.dir / "claude.log", "ab") as log:
            for raw in proc.stdout:
                log.write(raw)
                log.flush()
                line = raw.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    event = None
                if not isinstance(event, dict):
                    _note(job, _short(line))
                    _save(job)
                    continue
                step = step_from_event(event, job.step)
                shown = tail_lines(event)
                if step != job.step or shown:
                    job.step = step
                    for s in shown:
                        _note(job, s)
                    _save(job)
        proc.wait()
    finally:
        timer.cancel()
        proc.stdout.close()
    return not _stopped(job)


def _render(job, text: str) -> None:
    """Adım 5: findings.json'u denetler, report.md (önce) ve report.html yazar, başlığı koyar."""
    import findings
    import render_html
    import render_report

    path = job.dir / "findings.json"
    if not path.is_file():
        return _fail(job, ERR_NO_REPORT)
    try:
        report = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        _note(job, _short(f"findings.json okunamadı: {exc}"))
        return _fail(job, ERR_INVALID)
    errors = findings.validate(report)
    if errors:
        for e in errors[:10]:
            _note(job, _short(e))
        return _fail(job, ERR_INVALID)
    try:
        md = render_report.render(report)
    except ValueError as exc:
        _note(job, _short(str(exc)))
        return _fail(job, ERR_INVALID)
    (job.dir / "report.md").write_bytes(md.encode("utf-8"))
    paths = [] if job.no_sources else [str(job.dir / "kaynaklar" / n) for n in _sources(job)]
    sources = render_report._read_sources(paths)  # bozuk kaynak atlanır
    html = render_html.build_html(report, text, sources or None)
    (job.dir / "report.html").write_bytes(html.encode("utf-8"))
    job.headline = render_html.headline(report)
    job.state = "done"
    _save(job)


def run_job(job) -> None:
    """Thread içinde: extract → claude → validate → render → headline → done."""
    try:
        text = _extract(job)
        if text is None or _stopped(job):
            return
        job.step = 2
        _save(job)
        if not _run_claude(job):
            return
        job.step = 5
        _save(job)
        _render(job, text)
    except Exception as exc:  # noqa: BLE001 - iş 'running' takılı kalmasın
        _note(job, _short(f"{type(exc).__name__}: {exc}"))
        try:
            _fail(job, ERR_NO_REPORT)
        except OSError:
            pass
    finally:
        with LOCK:
            CURRENT.update(job=None, proc=None, cancel=False, timeout=False)
