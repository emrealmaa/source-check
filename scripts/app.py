"""Yükleme sayfası için yerel sunucu: belge ve kaynakları alır, işleri saklar.

Kullanım: python scripts/app.py

Yalnızca 127.0.0.1'e bağlanır. Açılışta rastgele bir anahtar üretilir; adres
`?key=` ile açılır, anahtar çereze yazılır. Her istekte çerez ve Host başlığı
denetlenir, tutmazsa 403 (DNS rebinding / CSRF koruması). Durum değiştiren isteklerde
Origin başlığı varsa kendi adresimiz olmalı.
Bu dosya sunucuyu ve yüklemeyi içerir; kontrolü çalıştırma (`start`, `cancel`)
`app_runner.py`'dedir.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import sys
import time
import webbrowser
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app_runner  # noqa: E402

ALLOWED_EXT = {".docx", ".pdf", ".md", ".txt"}
MAX_BYTES = 25 * 1024 * 1024
MAX_SOURCES = 20
MAX_NAME = 120
DRAIN_CAP = 1024 * 1024  # erken reddedilen isteğin okunup atılacak en çok gövdesi
DRAIN_TIMEOUT = 2.0
COOKIE = "sc_key"
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "font-src 'self' data:; img-src 'self' data:; frame-src 'self'; frame-ancestors 'self'")
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
    ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf",
}
PLACEHOLDER = ("<!doctype html><html lang=\"tr\"><meta charset=\"utf-8\"><title>Kaynak Kontrol</title>"
               "<body><h1>Kaynak Kontrol</h1><p>Arayüz dosyaları henüz yok.</p></body></html>")
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
PASTE_LABEL = "Yapıştırılan metin"
JOB_ID_RE = re.compile(r"^\d{8}-\d{6}-[a-z0-9]{1,16}$")


def safe_name(name: str) -> str:
    """Yalnızca son yol bileşenini alır, tehlikeli karakterleri `_` yapar."""
    last = name.replace("\\", "/").rsplit("/", 1)[-1]
    last = re.sub(r"[^\w.\- ]", "_", last).strip(" .")
    if last in ("", "_"):
        return "dosya"
    stem, dot, ext = last.rpartition(".")
    if not dot:
        stem, ext = last, ""
    # CON, "con .md", "CON.txt", "nul." gibi adlar Windows'ta cihaz adıdır; ilk noktadan önceki
    # kısım sondaki boşluk/noktalarla birlikte karşılaştırılır
    if stem.split(".")[0].rstrip(" ").upper() in RESERVED:
        stem = "_" + stem
    stem = stem.rstrip(" .")
    ext = ("." + ext) if ext else ""
    return stem[: MAX_NAME - len(ext)] + ext if stem else "dosya" + ext


def _write_unique(folder: Path, name: str, body: bytes) -> str:
    """Dosyayı yazar; ad doluysa `ad (2).md`, `ad (3).md` diye çoğaltır (üzerine yazmaz)."""
    stem, ext = Path(name).stem, Path(name).suffix
    n = 1
    while True:
        cand = name if n == 1 else f"{stem[: MAX_NAME - len(ext) - len(f' ({n})')]} ({n}){ext}"
        try:
            with open(folder / cand, "xb") as f:  # "x": aynı anda gelen iki istek de çakışmaz
                f.write(body)
            return cand
        except FileExistsError:
            n += 1


def _same(a: str, b: str) -> bool:
    """Sabit sürede karşılaştırır; ASCII dışı girdi sadece uyuşmaz sayılır."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def runs_root() -> Path:
    home = os.environ.get("SOURCE_CHECK_HOME")
    return (Path(home) if home else Path.home() / ".source-check") / "runs"


@dataclass
class Job:
    id: str
    dir: Path
    state: str = "idle"
    step: int = 0
    error: str | None = None
    log_tail: list[str] = field(default_factory=list)
    headline: str | None = None
    doc_name: str | None = None
    doc_label: str | None = None  # arayüzde gösterilecek ad (yapıştırılan metin için)
    no_sources: bool = False
    started: float | None = None

    def save(self) -> None:
        data = asdict(self)
        data.pop("dir")
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / "job.json.tmp"
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.dir / "job.json")

    @classmethod
    def load(cls, dir: Path) -> "Job":
        data = json.loads((dir / "job.json").read_text(encoding="utf-8"))
        known = {f.name for f in fields(cls)} - {"dir"}
        return cls(dir=dir, **{k: v for k, v in data.items() if k in known})

    def public(self) -> dict:
        done = 5 if self.state == "done" else max(self.step - 1, 0)
        return {"state": self.state, "step": self.step, "steps_done": done, "error": self.error,
                "log_tail": self.log_tail, "headline": self.headline, "doc_name": self.doc_label or self.doc_name,
                "no_sources": self.no_sources}


def new_job() -> Job:
    root = runs_root()
    root.mkdir(parents=True, exist_ok=True)
    while True:
        jid = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        d = root / jid
        try:
            d.mkdir()
            break
        except FileExistsError:
            continue
    (d / "belge").mkdir()
    (d / "kaynaklar").mkdir()
    job = Job(id=jid, dir=d)
    job.save()
    return job


def find_job(job_id: str) -> Job | None:
    if not JOB_ID_RE.match(job_id):
        return None
    d = runs_root() / job_id
    try:
        return Job.load(d) if (d / "job.json").is_file() else None
    except (OSError, ValueError, TypeError):
        return None


def recover_running() -> None:
    """Açılışta 'running' kalmış işleri hataya çevirir."""
    root = runs_root()
    if not root.is_dir():
        return
    for d in root.iterdir():
        try:
            job = Job.load(d)
        except (OSError, ValueError, TypeError):
            continue
        if job.state == "running":
            job.state, job.error = "error", "Sunucu kapandı"
            job.save()


class Handler(BaseHTTPRequestHandler):
    server_version = "SourceCheck"

    def log_message(self, fmt, *args):  # sessiz
        pass

    # --- yanıt yardımcıları ---
    def _drain(self) -> None:
        """Okunmamış istek gövdesini (sınırlı) okuyup atar.

        Gövde okunmadan yanıt verip bağlantıyı kapatmak istemcide bağlantı sıfırlanmasına
        (RST) yol açar ve 400/413 yanıtı görünmez. Küçük gövde okunup atılır. DRAIN_CAP'ten
        büyükse gövde okunmaz (dev yükü boşuna çekmeyiz), yanıt `Connection: close` ile
        gider; tarayıcı bu durumda yine sıfırlanma görebilir, bu yüzden arayüz boyutu
        gönderimden önce kendisi denetler.
        """
        if getattr(self, "_body_done", True):
            return
        self._body_done = True
        raw = self.headers.get("Content-Length")
        if raw is None or not (raw.isascii() and raw.isdigit()):
            return
        n = int(raw)
        if n > DRAIN_CAP:
            self.close_connection = True
            return
        deadline = time.monotonic() + DRAIN_TIMEOUT  # toplam süre; damlatan istemci tutamaz
        try:
            while n > 0:
                left = deadline - time.monotonic()
                if left <= 0:
                    self.close_connection = True
                    return
                self.connection.settimeout(left)
                chunk = self.rfile.read1(min(n, 64 * 1024))
                if not chunk:
                    break
                n -= len(chunk)
        except OSError:
            self.close_connection = True

    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None, csp: bool = False):
        self._drain()
        self.send_response(status)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if csp:
            self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, obj) -> None:
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _err(self, status: int, msg: str) -> None:
        self._json(status, {"error": msg})

    # --- erişim denetimi ---
    def _authorized(self, query: dict) -> bool | str:
        """True: tamam. 'redirect': geçerli ?key= geldi. False: reddet."""
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        key = self.server.key
        cookies = {}
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            cookies[k] = v
        if _same(cookies.get(COOKIE, ""), key):
            return True
        if _same(query.get("key", [""])[0], key):
            return "redirect"
        return False

    def _origin_ok(self) -> bool:
        """Durum değiştiren isteklerde Origin varsa kendi adresimiz olmalı (başka sitenin formu/fetch'i)."""
        origin = self.headers.get("Origin")
        if origin is None:  # curl, testler
            return True
        port = self.server.server_address[1]
        return origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _dispatch(self, method: str) -> None:
        self._body_done = method not in ("POST", "PUT")  # gövde beklenen istekler
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        if self.command not in ("GET", "HEAD") and not self._origin_ok():
            return self._err(403, "Erişim reddedildi")
        auth = self._authorized(query)
        if not auth:
            return self._err(403, "Erişim reddedildi")
        if auth == "redirect":
            rest = {k: v for k, v in query.items() if k != "key"}
            loc = parts.path + (("?" + urlencode(rest, doseq=True)) if rest else "")
            return self._send(303, b"", "text/plain", {
                "Location": loc, "Set-Cookie": f"{COOKIE}={self.server.key}; Path=/; HttpOnly; SameSite=Strict"})
        segs = [s for s in parts.path.split("/") if s]
        try:
            self._route(method, parts.path, segs, query)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:  # noqa: BLE001 - sunucu hiçbir istekte düşmesin
            self._err(500, "Sunucu hatası")

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_HEAD(self):
        self._dispatch("GET")

    # --- yönlendirme ---
    def _route(self, method: str, path: str, segs: list[str], query: dict) -> None:
        if method == "GET" and path == "/":
            index = ASSETS_DIR / "app" / "index.html"
            body = index.read_bytes() if index.is_file() else PLACEHOLDER.encode("utf-8")
            return self._send(200, body, CONTENT_TYPES[".html"], csp=True)
        if method == "GET" and len(segs) >= 3 and segs[0] == "assets" and segs[1] in ("app", "fonts"):
            return self._static(segs)
        if segs[:2] == ["api", "jobs"]:
            return self._api_jobs(method, segs[2:], query)
        if method == "GET" and segs == ["api", "runs"]:
            return self._json(200, {"runs": self._runs()})
        if method == "GET" and len(segs) == 3 and segs[0] == "runs" and segs[2] in ("report.html", "report.md"):
            return self._report(segs[1], segs[2], query)
        self._err(404, "Bulunamadı")

    def _static(self, segs: list[str]) -> None:
        base = (ASSETS_DIR / segs[1]).resolve()
        target = (base / Path(*segs[2:])).resolve()
        if not target.is_relative_to(base) or not target.is_file():
            return self._err(404, "Bulunamadı")
        ctype = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send(200, target.read_bytes(), ctype, csp=True)

    def _runs(self) -> list[dict]:
        root = runs_root()
        out = []
        for d in sorted((p for p in root.iterdir() if p.is_dir()), reverse=True) if root.is_dir() else []:
            job = find_job(d.name)
            if job and job.state != "idle":  # hiç başlatılmamış işler geçmişi doldurmasın
                out.append({"id": job.id, "state": job.state, "doc_name": job.doc_label or job.doc_name,
                            "headline": job.headline, "started": job.started,
                            "has_report": job.state == "done" and (d / "report.html").is_file()})
        return out[:50]

    def _report(self, job_id: str, name: str, query: dict) -> None:
        # Durum isteğiyle aynı kayıt: "done" göründüğünde diskteki job.json henüz yazılmamış olabilir
        job = app_runner.current_job(job_id) or find_job(job_id)
        f = job.dir / name if job else None
        if not job or job.state != "done" or not f.is_file():  # hatalı işte Claude'un yazdığı dosya sunulmaz
            return self._err(404, "Rapor bulunamadı")
        ctype = CONTENT_TYPES[".html"] if name.endswith(".html") else "text/markdown; charset=utf-8"
        extra = {"Content-Disposition": f'attachment; filename="{name}"'} if query.get("download") == ["1"] else None
        self._send(200, f.read_bytes(), ctype, extra)

    # --- /api/jobs ---
    def _api_jobs(self, method: str, rest: list[str], query: dict) -> None:
        if not rest:
            if method != "POST":
                return self._err(404, "Bulunamadı")
            if self._read_body(1024 * 1024) is None:  # gövde yok sayılır
                return
            return self._json(200, {"id": new_job().id})
        job = app_runner.current_job(rest[0]) or find_job(rest[0])
        if job is None:
            return self._err(404, "İş bulunamadı")
        action = rest[1] if len(rest) > 1 else ""
        if method == "GET" and not action:
            return self._json(200, job.public())
        if method == "PUT" and action == "files":
            return self._put_file(job, query)
        if method == "PUT" and action == "text":
            return self._put_text(job)
        if method == "POST" and action == "start":
            return self._start(job)
        if method == "POST" and action == "cancel":
            if not app_runner.cancel_job(job):
                return self._err(409, "Bu iş çalışmıyor")
            return self._json(200, {"ok": True})
        self._err(404, "Bulunamadı")

    def _start(self, job: Job) -> None:
        body = self._read_body(64 * 1024)
        if body is None:
            return
        try:
            data = json.loads(body.decode("utf-8")) if body.strip() else {}
        except (UnicodeDecodeError, ValueError):
            return self._err(400, "Geçersiz JSON")
        no_sources = data.get("no_sources") is True if isinstance(data, dict) else False
        try:
            app_runner.start_job(job, no_sources)
        except app_runner.JobBusy as exc:
            return self._err(409, str(exc))
        except app_runner.JobNotStartable as exc:
            return self._err(409 if job.state != "idle" else 400, str(exc))
        self._json(200, job.public())

    def _read_body(self, limit: int) -> bytes | None:
        """Gövdeyi okur; Content-Length yoksa 411, limit aşılırsa 413 yanıtlar ve None döner."""
        raw = self.headers.get("Content-Length")
        if raw is None or not (raw.isascii() and raw.isdigit()):
            self._err(411, "Content-Length gerekli")
            return None
        n = int(raw)
        if n > limit:
            self._err(413, "Dosya çok büyük (en fazla 25 MB)")
            return None
        self._body_done = True
        return self.rfile.read(n)

    def _check_editable(self, job: Job) -> bool:
        if job.state != "idle":
            self._err(409, "Bu iş artık değiştirilemez")
            return False
        return True

    def _put_file(self, job: Job, query: dict) -> None:
        role = (query.get("role") or [""])[0]
        if role not in ("doc", "source"):
            return self._err(400, "role doc ya da source olmalı")
        name = safe_name((query.get("name") or [""])[0])
        if Path(name).suffix.lower() not in ALLOWED_EXT:
            return self._err(400, "Desteklenmeyen dosya türü (.docx, .pdf, .md, .txt)")
        if not self._check_editable(job):
            return
        folder = job.dir / ("belge" if role == "doc" else "kaynaklar")
        existing = [p for p in folder.iterdir() if p.is_file()]
        if role == "doc":
            if existing:
                return self._err(400, "Zaten bir belge var")
        elif len(existing) >= MAX_SOURCES:
            return self._err(400, f"En fazla {MAX_SOURCES} kaynak yüklenebilir")
        body = self._read_body(MAX_BYTES)
        if body is None:
            return
        name = _write_unique(folder, name, body)
        if role == "doc":
            job.doc_name = name
            job.save()
        self._json(200, {"name": name, "size": len(body)})

    def _put_text(self, job: Job) -> None:
        if not self._check_editable(job):
            return
        if any(p.is_file() for p in (job.dir / "belge").iterdir()):
            return self._err(400, "Belge zaten var; dosya ve yapıştırılan metin birlikte kullanılamaz")
        body = self._read_body(MAX_BYTES)
        if body is None:
            return
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            return self._err(400, "Metin UTF-8 olmalı")
        if not text.strip():
            return self._err(400, "Metin boş")
        (job.dir / "belge" / "belge.md").write_text(text, encoding="utf-8")
        job.doc_name = "belge.md"  # claude'a giden gerçek ad
        job.doc_label = PASTE_LABEL
        job.save()
        self._json(200, {"name": "belge.md", "size": len(body)})


def make_server(port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    """Sunucuyu kurar ama çalıştırmaz. (sunucu, açılış adresi) döner."""
    recover_running()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.key = secrets.token_urlsafe(24)
    return server, f"http://127.0.0.1:{server.server_address[1]}/?key={server.key}"


def _utf8_stdio(*streams) -> None:
    """cp1252 ya da yönlendirilmiş çıktıda 'ı' gibi harfler çökertmesin (diğer betikler de yapar)."""
    for stream in streams:
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _utf8_stdio(sys.stdout, sys.stderr)
    app_runner.print_warnings()
    server, url = make_server()
    print(f"Kaynak Kontrol açıldı: {url}\nKapatmak için Ctrl+C.")
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nKapatılıyor.")
    finally:
        app_runner.cancel_current()  # claude ayrı süreç grubunda; Ctrl+C ona ulaşmaz
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
