/* source-check yükleme sayfası.
   Seçilen dosyalar tarayıcıda tutulur; "Kontrol et" basılınca sırayla gönderilir:
   POST /api/jobs → PUT belge (dosya ya da metin) → PUT kaynaklar → POST start.
   Sunucudan gelen veri yalnızca textContent ile basılır. */
"use strict";
(() => {
  const STEPS = ["Metin okunuyor", "İddialar çıkarılıyor", "Kaynaklarla karşılaştırılıyor",
    "Web'de doğrulanıyor", "Rapor hazırlanıyor"];
  const EXT = [".docx", ".pdf", ".md", ".txt"];
  const MAX_BYTES = 25 * 1024 * 1024;
  const MAX_SOURCES = 20;
  const HISTORY = 10;
  const POLL_MS = 1000;
  const MSG = {
    ext: "Desteklenmeyen dosya türü (.docx, .pdf, .md, .txt)",
    big: "Dosya çok büyük (en fazla 25 MB)",
    many: "En fazla 20 kaynak yüklenebilir",
    net: "Sunucuya ulaşılamadı. Sunucu açık mı?",
    busy: "Bir kontrol zaten sürüyor",
    session: "Oturum sona erdi. Sayfayı terminalde yazan adresten yeniden aç.",
    idle: "Bu kontrol hiç başlatılmamış. Belgeni ekleyip yeniden başlat.",
  };
  const STATE_LABEL = { done: "Bitti", error: "Hata", cancelled: "İptal edildi", running: "Sürüyor" };

  const $ = (id) => document.getElementById(id);
  const el = {};
  const st = {
    doc: null, sources: [], busy: false, view: "giris",
    jobId: null, startedAt: null, lastStep: 0,
    pollTimer: null, polling: false, tickTimer: null, failures: 0,
  };

  // ---- yardımcılar -------------------------------------------------------

  class ApiError extends Error {
    constructor(message, status) { super(message); this.status = status; }
  }

  async function api(method, path, body, headers) {
    let res;
    try {
      res = await fetch(path, { method, body, headers, cache: "no-store", credentials: "same-origin" });
    } catch {
      throw new ApiError(MSG.net, 0);
    }
    let data = null;
    try { data = await res.json(); } catch { /* gövde JSON değil */ }
    if (!res.ok) {
      let msg = data && typeof data.error === "string" && data.error ? data.error : `Beklenmeyen yanıt (${res.status})`;
      // 403: anahtar çerezi geçersiz (sunucu yeni anahtarla açıldı); yeniden denemek işe yaramaz
      if (res.status === 403) msg = `${msg.replace(/\.$/, "")}. ${MSG.session}`;
      throw new ApiError(msg, res.status);
    }
    return data;
  }

  const jobPath = (id, rest = "") => `/api/jobs/${encodeURIComponent(id)}${rest}`;
  const ext = (name) => { const i = name.lastIndexOf("."); return i < 0 ? "" : name.slice(i).toLowerCase(); };

  function checkFile(f) {
    if (!EXT.includes(ext(f.name))) return MSG.ext;
    if (f.size > MAX_BYTES) return MSG.big;
    return null;
  }

  function fmtSize(n) {
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
    return `${(n / 1048576).toFixed(1).replace(".", ",")} MB`;
  }

  function fmtElapsed(sec) {
    const s = Math.max(0, Math.floor(sec));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = String(s % 60).padStart(2, "0");
    return h ? `${h}:${String(m).padStart(2, "0")}:${r}` : `${m}:${r}`;
  }

  const dateFmt = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  function fmtRunDate(run) {
    let d = null;
    if (typeof run.started === "number") d = new Date(run.started * 1000);
    else {
      const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/.exec(run.id || "");
      if (m) d = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]);
    }
    return d && !Number.isNaN(d.getTime()) ? dateFmt.format(d) : "";
  }

  let announceTimer = null;
  function announce(text) {
    clearTimeout(announceTimer);
    el.announce.textContent = "";
    announceTimer = setTimeout(() => { el.announce.textContent = text; }, 60);
  }

  /** Metni basar; içindeki https:// adreslerini tıklanır bağlantı yapar (yine textContent ile). */
  function setTextWithLinks(node, text) {
    node.textContent = "";
    const re = /https:\/\/[^\s)]+/g;
    let last = 0, m;
    while ((m = re.exec(text))) {
      node.append(text.slice(last, m.index));
      const a = document.createElement("a");
      a.href = m[0];
      a.textContent = m[0];
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      node.append(a);
      last = m.index + m[0].length;
    }
    node.append(text.slice(last));
  }

  // ---- görünümler --------------------------------------------------------

  function showView(view, { focus = true } = {}) {
    st.view = view;
    el.vGiris.hidden = view !== "giris";
    el.vKontrol.hidden = view !== "kontrol";
    el.vHata.hidden = view !== "hata";
    el.vSonuc.hidden = view !== "sonuc";
    document.body.classList.toggle("is-result", view === "sonuc");
    if (view !== "kontrol") stopPolling();
    const heading = { giris: el.tGiris, kontrol: el.tKontrol, hata: el.tHata, sonuc: el.tSonuc }[view];
    if (focus && heading) heading.focus({ preventScroll: view === "sonuc" });
    if (view !== "sonuc") window.scrollTo(0, 0);
  }

  function setTitle(prefix) {
    document.title = prefix ? `${prefix} · Kaynak Kontrol` : "Kaynak Kontrol";
  }

  // ---- giriş formu -------------------------------------------------------

  function hasText() { return el.paste.value.trim() !== ""; }

  function fileRow(file, label, onRemove) {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.className = "fn";
    name.textContent = file.name;
    const size = document.createElement("span");
    size.className = "fs";
    size.textContent = fmtSize(file.size);
    const x = document.createElement("button");
    x.type = "button";
    x.className = "x";
    x.textContent = "×";
    x.setAttribute("aria-label", `${file.name} ${label}`);
    x.disabled = st.busy;
    x.addEventListener("click", onRemove);
    li.append(name, size, x);
    return li;
  }

  function renderForm() {
    const text = hasText();
    const noSrc = el.noSrc.checked;
    const busy = st.busy;

    // belge: dosya ya da yapıştırılan metin, ikisi birden değil
    const docOff = text || busy;
    el.dropDoc.hidden = !!st.doc;
    el.inDoc.disabled = docOff;
    el.dropDoc.classList.toggle("off", docOff);
    el.docFile.textContent = "";
    el.docFile.hidden = !st.doc;
    if (st.doc) {
      el.docFile.append(fileRow(st.doc, "belgesini kaldır", () => {
        st.doc = null;
        clearFormError();
        renderForm();
        el.inDoc.focus();
      }));
    }
    el.nDoc.hidden = !(text && !st.doc);
    el.nDoc.textContent = "Yapıştırılan metin kullanılacak. Dosya eklemek için önce metni sil.";
    el.paste.disabled = !!st.doc || busy;
    el.nPaste.hidden = !st.doc;
    el.nPaste.textContent = "Belge dosyası seçili. Metin yapıştırmak için önce dosyayı kaldır.";

    // kaynaklar
    const full = st.sources.length >= MAX_SOURCES;
    const srcOff = noSrc || busy || full;
    el.inSrc.disabled = srcOff;
    el.dropSrc.classList.toggle("off", srcOff);
    el.srcCount.textContent = st.sources.length ? `${st.sources.length} / ${MAX_SOURCES}` : "";
    el.srcFiles.textContent = "";
    el.srcFiles.hidden = st.sources.length === 0;
    el.srcFiles.classList.toggle("dim", noSrc);
    st.sources.forEach((f, i) => {
      el.srcFiles.append(fileRow(f, "kaynağını kaldır", () => {
        st.sources.splice(i, 1);
        clearFormError();
        renderForm();
        const xs = el.srcFiles.querySelectorAll(".x");
        (xs[Math.min(i, xs.length - 1)] || (el.inSrc.disabled ? el.noSrc : el.inSrc)).focus();
      }));
    });
    el.noSrc.disabled = busy;
    if (noSrc) {
      el.nSrc.textContent = st.sources.length
        ? "Kaynaklar gönderilmeyecek; yalnızca web doğrulaması yapılır."
        : "Yalnızca web doğrulaması yapılır.";
    } else if (full) {
      el.nSrc.textContent = MSG.many + ".";
    } else {
      el.nSrc.textContent = st.sources.length ? "Belgedeki iddialar bu kaynaklarla karşılaştırılır."
        : "Kaynak vermezsen yalnızca web doğrulaması yapılır.";
    }

    // düğme
    const ready = !!st.doc || text;
    el.run.disabled = busy || !ready;
    if (!busy) el.run.textContent = "Kontrol et";
    el.runHint.hidden = ready || busy;
  }

  function addDoc(files) {
    if (!files || !files.length || hasText() || st.busy) return;
    clearFormError();
    const f = files[0];
    const err = checkFile(f);
    if (err) return showFormError(`${f.name}: ${err}`);
    st.doc = f;
    renderForm();
    if (files.length > 1) showFormError("Belge tek dosya olmalı; yalnızca ilki alındı.");
  }

  function addSources(files) {
    if (!files || !files.length || el.noSrc.checked || st.busy) return;
    clearFormError();
    const errors = [];
    for (const f of files) {
      const err = checkFile(f);
      if (err) { errors.push(`${f.name}: ${err}`); continue; }
      const same = st.sources.findIndex((s) => s.name === f.name);
      if (same >= 0) { st.sources[same] = f; continue; }
      if (st.sources.length >= MAX_SOURCES) { errors.push(MSG.many); break; }
      st.sources.push(f);
    }
    renderForm();
    if (errors.length) showFormError(errors.join(" · "));
  }

  function showFormError(msg, offerRunning = false) {
    el.formErrMsg.textContent = msg;
    el.openRunning.hidden = !offerRunning;
    el.formErr.hidden = false;
  }

  function clearFormError() {
    el.formErr.hidden = true;
    el.formErrMsg.textContent = "";
    el.openRunning.hidden = true;
  }

  function resetForm() {
    st.doc = null;
    st.sources = [];
    el.paste.value = "";
    el.noSrc.checked = false;
    clearFormError();
    renderForm();
  }

  function setBusy(busy) {
    st.busy = busy;
    renderForm();
  }

  async function submit() {
    if (st.busy) return;
    clearFormError();
    const text = el.paste.value;
    const useText = !st.doc && text.trim() !== "";
    if (!st.doc && !useText) return;
    const noSources = el.noSrc.checked;
    const sources = noSources ? [] : st.sources.slice();
    const doc = st.doc;
    const total = 1 + sources.length;
    let sent = 0;
    setBusy(true);
    const progress = () => { el.run.textContent = `Yükleniyor… ${sent}/${total}`; };
    progress();
    announce("Dosyalar yükleniyor");
    try {
      const { id } = await api("POST", "/api/jobs", "{}", { "Content-Type": "application/json" });
      if (useText) {
        await api("PUT", jobPath(id, "/text"), text, { "Content-Type": "text/plain; charset=utf-8" });
      } else {
        await api("PUT", jobPath(id, `/files?role=doc&name=${encodeURIComponent(doc.name)}`), doc);
      }
      sent++; progress();
      for (const f of sources) {
        await api("PUT", jobPath(id, `/files?role=source&name=${encodeURIComponent(f.name)}`), f);
        sent++; progress();
      }
      const job = await api("POST", jobPath(id, "/start"), JSON.stringify({ no_sources: noSources }),
        { "Content-Type": "application/json" });
      setBusy(false);
      enterKontrol(id, job, Date.now());
    } catch (e) {
      setBusy(false);
      showFormError(e.message, e.status === 409 && e.message === MSG.busy);  // role=alert duyurur
    }
  }

  // ---- son kontroller ----------------------------------------------------

  async function loadHistory() {
    let runs;
    try {
      runs = (await api("GET", "/api/runs")).runs || [];
    } catch (e) {
      el.runs.textContent = "";
      el.runsEmpty.textContent = e.message;
      el.runsEmpty.hidden = false;
      return [];
    }
    const shown = runs.filter((r) => r.state !== "idle").slice(0, HISTORY);
    el.runs.textContent = "";
    for (const run of shown) {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      b.className = "run";
      const state = document.createElement("span");
      state.className = `run-state s-${run.state}`;
      state.textContent = STATE_LABEL[run.state] || run.state;
      const main = document.createElement("span");
      const name = document.createElement("span");
      name.className = "run-name";
      name.textContent = run.doc_name || "(adsız belge)";
      main.append(name);
      if (run.headline) {
        const head = document.createElement("span");
        head.className = "run-head";
        head.textContent = run.headline;
        main.append(head);
      }
      const date = document.createElement("span");
      date.className = "run-date";
      date.textContent = fmtRunDate(run);
      b.append(state, main, date);
      b.addEventListener("click", () => openJob(run.id, run.started));
      li.append(b);
      el.runs.append(li);
    }
    el.runsEmpty.textContent = "Henüz bir kontrol yok.";
    el.runsEmpty.hidden = shown.length > 0;
    return runs;
  }

  async function openJob(id, startedSec) {
    let job;
    try {
      job = await api("GET", jobPath(id));
    } catch (e) {
      showView("giris");
      showFormError(e.message);
      return;
    }
    const started = typeof startedSec === "number" ? startedSec * 1000 : null;
    routeJob(id, job, started);
  }

  async function openRunning() {
    const runs = await loadHistory();
    const running = runs.find((r) => r.state === "running");
    if (running) openJob(running.id, running.started);
    else { clearFormError(); showFormError("Şu an süren bir kontrol yok. Yeniden dene."); }
  }

  function routeJob(id, job, startedMs) {
    st.jobId = id;
    if (job.state === "idle") showIdle();
    else if (job.state === "running") enterKontrol(id, job, startedMs);
    else if (job.state === "done") showResult(id, job);
    else showError(job);
  }

  /** Başlatılmamış iş: sorgulanmaz, giriş formuna dönülür. */
  function showIdle() {
    st.jobId = null;
    setTitle("");
    showView("giris");
    showFormError(MSG.idle);
  }

  // ---- kontrol (ilerleme) ------------------------------------------------

  function enterKontrol(id, job, startedMs) {
    st.jobId = id;
    st.startedAt = startedMs;
    st.lastStep = 0;
    st.failures = 0;
    el.kDoc.textContent = job.doc_name || "";
    el.pollWarn.hidden = true;
    el.cancel.disabled = false;
    el.cancel.textContent = "İptal";
    setTitle("Kontrol ediliyor");
    showView("kontrol");
    renderSteps(job);
    startTick();
    schedulePoll(0);
  }

  function renderSteps(job) {
    const done = job.state === "done" ? 5 : (job.steps_done || 0);
    const cur = job.step || 0;
    el.stepItems.forEach((li, i) => {
      const n = i + 1;
      const s = n <= done ? "done" : (n === cur && job.state === "running") ? "run" : "wait";
      li.dataset.s = s;
      li.querySelector(".st").textContent = s === "done" ? "bitti" : s === "run" ? "sürüyor" : "bekliyor";
      if (s === "run") li.setAttribute("aria-current", "step");
      else li.removeAttribute("aria-current");
    });
    if (job.state === "running" && cur >= 1 && cur <= 5 && cur !== st.lastStep) {
      st.lastStep = cur;
      announce(`Adım ${cur}/5: ${STEPS[cur - 1]}`);
    }
  }

  function startTick() {
    clearInterval(st.tickTimer);
    const tick = () => {
      el.elapsed.textContent = st.startedAt ? fmtElapsed((Date.now() - st.startedAt) / 1000) : "—";
    };
    tick();
    st.tickTimer = setInterval(tick, 1000);
  }

  function schedulePoll(delay) {
    clearTimeout(st.pollTimer);
    st.pollTimer = setTimeout(poll, delay);
  }

  function stopPolling() {
    clearTimeout(st.pollTimer);
    st.pollTimer = null;
    clearInterval(st.tickTimer);
    st.tickTimer = null;
  }

  async function poll() {
    st.pollTimer = null;
    if (st.view !== "kontrol" || document.hidden || st.polling) return;
    const id = st.jobId;
    st.polling = true;
    let job = null;
    try {
      job = await api("GET", jobPath(id));
      st.failures = 0;
      el.pollWarn.hidden = true;
    } catch (e) {
      if (e.status === 404 || e.status === 403) {  // kalıcı: yeniden denemek işe yaramaz
        st.polling = false;
        if (st.jobId === id && st.view === "kontrol") {
          showError({ state: "error", error: e.message, log_tail: [], expired: e.status === 403 });
        }
        return;
      }
      st.failures++;
      if (st.failures >= 3) {
        el.pollWarn.textContent = `${e.message.replace(/\.$/, "")}. Yeniden deneniyor…`;
        el.pollWarn.hidden = false;
      }
    }
    st.polling = false;
    if (st.jobId !== id || st.view !== "kontrol") return;
    if (job) {
      if (job.state === "done") { showResult(id, job); announce("Kontrol bitti. Rapor açıldı."); return; }
      if (job.state === "error" || job.state === "cancelled") { showError(job); return; }
      if (job.state === "idle") { showIdle(); return; }
      renderSteps(job);
    }
    if (!document.hidden) schedulePoll(POLL_MS);
  }

  async function cancel() {
    if (!st.jobId) return;
    el.cancel.disabled = true;
    el.cancel.textContent = "İptal ediliyor…";
    announce("İptal ediliyor");
    try {
      await api("POST", jobPath(st.jobId, "/cancel"), "{}", { "Content-Type": "application/json" });
    } catch (e) {
      if (e.status !== 409) {  // 409: iş zaten bitmiş; sıradaki sorgu durumu gösterir
        el.pollWarn.textContent = e.message;
        el.pollWarn.hidden = false;
        el.cancel.disabled = false;
        el.cancel.textContent = "İptal";
      }
    }
    schedulePoll(0);
  }

  // ---- hata / iptal ------------------------------------------------------

  function showError(job) {
    const cancelled = job.state === "cancelled";
    const title = job.expired ? "Oturum sona erdi" : cancelled ? "Kontrol iptal edildi" : "Kontrol tamamlanamadı";
    el.tHata.textContent = title;
    el.eDoc.textContent = job.doc_name || "";
    const msg = job.error || (cancelled ? "Kontrolü sen durdurdun." : "Bilinmeyen bir hata oluştu.");
    setTextWithLinks(el.eMsg, msg);
    el.eMsg.classList.toggle("calm", cancelled);
    const log = Array.isArray(job.log_tail) ? job.log_tail : [];
    el.eDetails.hidden = log.length === 0;
    el.eDetails.open = false;
    el.eLog.textContent = log.join("\n");
    // oturum bittiyse sunucuya giden her istek 403 alır; düğmeler yalnızca aynı hatayı tekrarlar
    el.retry.hidden = !!job.expired;
    el.eNew.hidden = !!job.expired;
    setTitle(title);
    showView("hata");
    announce(`${title}. ${msg}`);
  }

  function retry() {
    showView("giris");
    setTitle("");
    if (st.doc || hasText()) submit();
    else loadHistory();
  }

  // ---- sonuç -------------------------------------------------------------

  function showResult(id, job) {
    st.jobId = id;
    const base = `/runs/${encodeURIComponent(id)}`;
    el.tSonuc.textContent = job.doc_name || id;
    el.rHead.textContent = job.headline || "";
    el.dlHtml.href = `${base}/report.html?download=1`;
    el.dlMd.href = `${base}/report.md?download=1`;
    const src = `${base}/report.html`;
    if (el.report.getAttribute("src") !== src) {
      el.report.classList.add("loading"); // gizle ama boyutunu koru (rapor betiği ölçüm yapar)
      el.report.setAttribute("src", src);
    }
    setTitle(job.doc_name || "Rapor");
    showView("sonuc");
  }

  // iframe'in load olayı: rapor geldi, göster
  function reportReady() { el.report.classList.remove("loading"); }

  function newCheck() {
    resetForm();
    st.jobId = null;
    setTitle("");
    showView("giris");
    loadHistory();
  }

  // ---- sürükle-bırak -----------------------------------------------------

  function wireDrop(zone, input, onFiles) {
    let depth = 0;
    const off = () => input.disabled;
    zone.addEventListener("dragenter", (e) => {
      e.preventDefault();
      if (off()) return;
      depth++;
      zone.classList.add("over");
    });
    zone.addEventListener("dragover", (e) => {
      e.preventDefault();
      e.stopPropagation(); // yoksa document dinleyicisi dropEffect'i "none" yapar, bırakma reddedilir
      e.dataTransfer.dropEffect = off() ? "none" : "copy";
    });
    zone.addEventListener("dragleave", () => {
      depth = Math.max(0, depth - 1);
      if (!depth) zone.classList.remove("over");
    });
    zone.addEventListener("drop", (e) => {
      e.preventDefault();
      e.stopPropagation();
      depth = 0;
      zone.classList.remove("over");
      if (!off()) onFiles(e.dataTransfer.files);
    });
    input.addEventListener("change", () => {
      onFiles(input.files);
      input.value = "";
    });
  }

  // ---- açılış ------------------------------------------------------------

  function init() {
    for (const [key, id] of Object.entries({
      vGiris: "v-giris", vKontrol: "v-kontrol", vHata: "v-hata", vSonuc: "v-sonuc",
      tGiris: "t-giris", tKontrol: "t-kontrol", tHata: "t-hata", tSonuc: "t-sonuc",
      form: "form", dropDoc: "drop-doc", inDoc: "in-doc", docFile: "doc-file", nDoc: "n-doc",
      paste: "paste", nPaste: "n-paste", dropSrc: "drop-src", inSrc: "in-src", srcFiles: "src-files",
      srcCount: "src-count", noSrc: "no-src", nSrc: "n-src", formErr: "form-err", formErrMsg: "form-err-msg",
      openRunning: "open-running", run: "run", runHint: "run-hint", runs: "runs", runsEmpty: "runs-empty",
      kDoc: "k-doc", elapsed: "elapsed", pollWarn: "poll-warn", cancel: "cancel",
      eDoc: "e-doc", eMsg: "e-msg", eDetails: "e-details", eLog: "e-log", retry: "retry", eNew: "e-new",
      rHead: "r-head", rNew: "r-new", dlHtml: "dl-html", dlMd: "dl-md", report: "report", announce: "announce",
    })) el[key] = $(id);
    el.stepItems = Array.from(document.querySelectorAll("#steps li"));

    wireDrop(el.dropDoc, el.inDoc, addDoc);
    wireDrop(el.dropSrc, el.inSrc, addSources);
    // kutuların dışına bırakılan dosya sayfayı terk ettirmesin
    document.addEventListener("dragover", (e) => { e.preventDefault(); e.dataTransfer.dropEffect = "none"; });
    document.addEventListener("drop", (e) => e.preventDefault());

    el.paste.addEventListener("input", () => { clearFormError(); renderForm(); });
    el.noSrc.addEventListener("change", () => { clearFormError(); renderForm(); });
    el.form.addEventListener("submit", (e) => { e.preventDefault(); submit(); });
    el.openRunning.addEventListener("click", openRunning);
    el.cancel.addEventListener("click", cancel);
    el.retry.addEventListener("click", retry);
    el.eNew.addEventListener("click", newCheck);
    el.rNew.addEventListener("click", newCheck);
    el.report.addEventListener("load", reportReady);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && st.view === "kontrol" && !st.pollTimer && !st.polling) poll();
    });

    renderForm();
    showView("giris", { focus: false });
    loadHistory().then((runs) => {
      const running = runs.find((r) => r.state === "running");
      if (running && st.view === "giris" && !st.busy) openJob(running.id, running.started);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
