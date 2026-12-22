/* source-check HTML rapor. Veri #data içindeki JSON'dan okunur; kullanıcı metni
   yalnızca textContent / setAttribute ile sayfaya girer (innerHTML kullanılmaz). */
(function () {
  'use strict';
  var D = JSON.parse(document.getElementById('data').textContent);
  var T = D.i18n;
  var $ = function (id) { return document.getElementById(id); };
  var SVGNS = $('marks').namespaceURI;
  var REDUCE = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var NARROW = window.matchMedia('(max-width: 899px)');
  var RANK = {};
  D.kind_order.forEach(function (k, i) { RANK[k] = i; });
  var CHECK = {};
  D.check_ids.forEach(function (id) { CHECK[id] = true; });
  // filtre yalnızca 🟢 ve ⚪ işaretleri soldurur (spec §6.5); çelişki hiç soluklaşmaz
  var QUIET = { sourced: true, not_checked: true };
  function quiet(id) { return !!(D.findings[id] && QUIET[D.findings[id].kind]); }
  var STYLE = { sourced: 'under', verified: 'tickline', altered: 'circle', fabricated: 'loop', false: 'wave',
    not_found: 'dash', not_checked: 'dash', elaborated: 'dot', placeholder: 'box', contradiction: 'double' };
  var GLYPH = { sourced: 'check', verified: 'check', altered: 'ask', fabricated: 'cross', false: 'cross',
    contradiction: 'both', not_found: 'ask', not_checked: 'ask', elaborated: 'ask', placeholder: 'ask' };
  var GLYPH_D = {
    check: 'M3 11 C5 13 7 15 8 17 C10 11 13 6 18 2',
    cross: 'M4 4 C8 8 12 12 16 17 M16 3 C12 8 8 12 3 17',
    ask: 'M5 6 C5 0.5 15 0.5 15 6 C15 10 10 10 10 13.5 M10 17.6 L10.2 18',
    both: 'M2 10 L18 10 M5.5 6 L1.5 10 L5.5 14 M14.5 6 L18.5 10 L14.5 14'
  };

  var paper = $('paper'), marksSvg = $('marks'), wires = $('wires'), notesBox = $('notes'), card = $('why');
  var marks = [];        // {el, span, kind, calm, g, tick}
  var markOf = {};       // bulgu/çelişki id -> mark indeksleri
  var notes = [];        // {el, key}
  var noteOf = {};       // "kaynak\u0000alıntı" -> note indeksi
  var state = { intro: false, introSet: [], hover: null, active: null, timers: [] };

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function sv(tag, attrs) {
    var e = document.createElementNS(SVGNS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }
  function fmt(s, vals) { return s.replace(/\{(\w+)\}/g, function (_, k) { return vals[k]; }); }
  function short(s, n) { s = s.replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s; }
  function worst(ids) {
    return ids.map(kindOf).sort(function (a, b) { return RANK[a] - RANK[b]; })[0];
  }
  function kindOf(id) { return D.findings[id] ? D.findings[id].kind : 'contradiction'; }
  function contra(id) { return D.contradictions.filter(function (c) { return c.id === id; })[0]; }
  function noteKey(src, quote) { return src + '\u0000' + quote; }

  /* ---------- üst bilgiler ---------- */
  function buildHead() {
    document.documentElement.lang = D.lang;
    $('kicker').textContent = T.report;
    $('doc').textContent = D.document;
    $('srcs').textContent = T.sources + ': ' + (D.sources.length ? D.sources.join(', ') : T.no_sources) + ' · ' + D.generated;
    if (D.summary) $('sum').textContent = D.summary;
    else $('sum').hidden = true;
    var h = $('headline');
    h.textContent = D.headline;
    if (!D.check_ids.length) h.className = 'clean';
    if (D.ratio) {
      $('ratio-note').textContent = D.ratio_note;
      $('ring').setAttribute('aria-label', T.ratio_label + ': ' + pctText(pct()));
    } else {
      $('ring').hidden = true;
    }
    if (D.placeholders_empty) $('empty').textContent = fmt(T.empty, { n: D.placeholders_empty });
    if (D.banner) { $('banner').hidden = false; $('banner').textContent = D.banner; }
    $('filter').textContent = T.filter;
    $('replay').textContent = '↻ ' + T.replay;
    $('foot').textContent = T.footnote;
    idleCard();
  }
  function pct() { return D.ratio ? Math.round(D.ratio[0] / D.ratio[1] * 100) : 0; }
  function pctText(v) { return D.lang === 'tr' ? '%' + v : v + '%'; }

  /* ---------- defter metni ---------- */
  function buildText() {
    if (D.text == null) {
      $('notext').hidden = false;
      $('notext').textContent = T.no_text;
      return;
    }
    var t = D.text, box = $('text'), pos = 0;
    var labels = [], re = /^\[([^\[\]\n]{1,160})\]$/gm, m;
    while ((m = re.exec(t))) if ((D.not_labels || []).indexOf(m[1]) < 0) labels.push({ start: m.index, end: m.index + m[0].length, label: m[1] });
    function plain(a, b) {
      labels.forEach(function (l) {
        if (l.start < a || l.end > b) return;
        if (l.start > a) box.appendChild(document.createTextNode(t.slice(a, l.start)));
        box.appendChild(el('span', 'sec', l.label.split(' | ').join(' · ')));
        a = l.end;
      });
      if (b > a) box.appendChild(document.createTextNode(t.slice(a, b)));
    }
    D.spans.forEach(function (s, i) {
      plain(pos, s.start);
      var e = el('span', 'c k-' + s.kind, t.slice(s.start, s.end));   // k-*: yazdırmadaki CSS işareti
      var kind = s.kind, calm = s.ids.every(quiet);
      if (calm) e.classList.add('calm');
      e.tabIndex = 0;
      e.setAttribute('role', 'button');
      e.setAttribute('aria-label', s.ids.map(function (id) { return verdict(id); }).join('; ') +
        ': ' + short(t.slice(s.start, s.end), 80));
      e.dataset.i = i;
      box.appendChild(e);
      marks.push({ el: e, span: s, kind: kind, calm: calm, need: s.ids.some(function (id) { return CHECK[id]; }) });
      s.ids.forEach(function (id) { (markOf[id] = markOf[id] || []).push(i); });
      pos = s.end;
    });
    plain(pos, t.length);
  }

  /* ---------- el çizimi işaretler ---------- */
  function rng(seed) {
    var x = (seed * 2654435761) % 4294967296;
    return function () { x = (x * 1664525 + 1013904223) % 4294967296; return x / 4294967296; };
  }
  function n(v) { return Math.round(v * 10) / 10; }
  function shape(style, x, y, w, h, r) {
    var j = function (a) { return (r() - 0.5) * 2 * a; };
    var b = y + h, mid = y + h / 2, d, k;
    switch (style) {
      case 'under': case 'tickline': case 'dash': case 'dot':
        d = 'M' + n(x - 2) + ' ' + n(b + j(1)) + ' Q' + n(x + w / 2) + ' ' + n(b + 3 + j(1.5)) + ' ' + n(x + w + 2) + ' ' + n(b - 1 + j(1));
        if (style === 'tickline') d += ' M' + n(x + w - 9) + ' ' + n(b + 4) + ' L' + n(x + w - 6) + ' ' + n(b + 7) + ' L' + n(x + w + 1) + ' ' + n(b - 1);
        return d;
      case 'double':
        return 'M' + n(x - 1) + ' ' + n(b) + ' Q' + n(x + w / 2) + ' ' + n(b + 2 + j(1)) + ' ' + n(x + w + 1) + ' ' + n(b) +
          ' M' + n(x + 2) + ' ' + n(b + 4) + ' Q' + n(x + w / 2) + ' ' + n(b + 6 + j(1)) + ' ' + n(x + w - 1) + ' ' + n(b + 4);
      case 'wave':
        d = 'M' + n(x - 1) + ' ' + n(b + 1);
        for (k = 0; k * 8 < w + 2; k++) d += ' q2 ' + (k % 2 ? 3.2 : -3.2) + ' 4 0 q2 ' + (k % 2 ? -3.2 : 3.2) + ' 4 0';
        return d;
      case 'box':
        return 'M' + n(x - 4) + ' ' + n(y - 2 + j(1)) + ' L' + n(x + w + 4 + j(1)) + ' ' + n(y - 3) + ' L' + n(x + w + 3) + ' ' + n(b + 3 + j(1)) +
          ' L' + n(x - 3 + j(1)) + ' ' + n(b + 2) + ' Z';
      case 'circle': case 'loop':
        d = 'M' + n(x - 3) + ' ' + n(mid + j(2)) + ' C' + n(x - 4) + ' ' + n(y - 6 + j(2)) + ' ' + n(x + w + 6) + ' ' + n(y - 7 + j(2)) + ' ' + n(x + w + 6) + ' ' + n(mid) +
          ' C' + n(x + w + 7) + ' ' + n(b + 7 + j(2)) + ' ' + n(x - 3) + ' ' + n(b + 7 + j(2)) + ' ' + n(x - 5) + ' ' + n(mid + 1);
        if (style === 'loop') d += ' C' + n(x - 6) + ' ' + n(y - 1) + ' ' + n(x + w * 0.3) + ' ' + n(y - 6) + ' ' + n(x + w * 0.6) + ' ' + n(y - 5 + j(1));
        return d;
    }
    return '';
  }
  function layout() {
    while (marksSvg.firstChild) marksSvg.removeChild(marksSvg.firstChild);
    var pr = paper.getBoundingClientRect(), lines = {};
    var gutter = parseFloat(getComputedStyle(paper).paddingLeft);
    marks.forEach(function (m, i) {
      var style = STYLE[m.kind] || 'dash', r = rng(i + 1);
      var g = sv('g', { 'class': 'mk k-' + m.kind + (style === 'dash' ? ' dash' : style === 'dot' ? ' dot' : style === 'box' ? ' box' : '') + (m.calm ? ' calm' : '') });
      var rects = Array.prototype.filter.call(m.el.getClientRects(), function (q) { return q.width > 1; });
      rects.forEach(function (q) {
        g.appendChild(sv('path', { d: shape(style, q.left - pr.left, q.top - pr.top, q.width, q.height, r) }));
      });
      marksSvg.appendChild(g);
      m.g = g;
      m.tick = null;
      if (!rects.length) return;
      var top = rects[0].top - pr.top, key = Math.round(top / 14);
      if (!lines[key] || RANK[m.kind] < RANK[marks[lines[key]].kind]) lines[key] = i;
      m.top = top + rects[0].height / 2;
    });
    Object.keys(lines).forEach(function (key) {
      var m = marks[lines[key]];
      var at = sv('g', { transform: 'translate(' + n(gutter * 0.22) + ' ' + n(m.top - 10) + ')' });
      var t = sv('g', { 'class': 'tick k-' + m.kind + (m.calm ? ' calm' : '') });
      t.appendChild(sv('path', { d: GLYPH_D[GLYPH[m.kind]] }));
      at.appendChild(t);
      marksSvg.appendChild(at);
      m.tick = t;
    });
  }
  function animateMarks(list) {
    var step = Math.min(500, 2600 / Math.max(list.length, 1));
    list.forEach(function (i, k) {
      var m = marks[i], delay = 300 + k * step;
      Array.prototype.forEach.call(m.g.querySelectorAll('path'), function (p) {
        if (/dash|dot/.test(m.g.getAttribute('class'))) {
          p.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 700, delay: delay, fill: 'backwards' });
          return;
        }
        var len = Math.ceil(p.getTotalLength()) + 2;
        p.animate([{ strokeDasharray: len + ' ' + len, strokeDashoffset: len },
          { strokeDasharray: len + ' ' + len, strokeDashoffset: 0 }],
        { duration: 850, delay: delay, easing: 'ease-out', fill: 'backwards' });
      });
      if (m.tick) {
        m.tick.animate([{ opacity: 0, transform: 'scale(1.6) rotate(-8deg)' }, { opacity: 1, transform: 'none' }],
        { duration: 380, delay: delay + 300, easing: 'cubic-bezier(.2,1.6,.4,1)', fill: 'backwards' });
      }
      m.delay = delay;
    });
  }

  /* ---------- kaynak notları ---------- */
  function buildNotes() {
    var groups = {}, order = [];
    function add(src, quote, line, near) {
      var key = noteKey(src, quote);
      if (noteOf[key] != null) { if (!near) notes[noteOf[key]].el.classList.remove('near'); return; }
      if (!groups[src]) { groups[src] = []; order.push(src); }
      var e = el('div', 'note' + (near ? ' near' : ''));
      var tag = (near ? T.nearest_tag : '') + (near && line ? ' · ' : '') + (line ? fmt(T.line, { n: line }) : '');
      if (tag) e.appendChild(el('small', '', tag));
      e.appendChild(document.createTextNode('“' + quote + '”'));
      noteOf[key] = notes.length;
      notes.push({ el: e, key: key });
      groups[src].push(e);
    }
    Object.keys(D.findings).forEach(function (id) {
      var f = D.findings[id];
      (f.source_refs || []).forEach(function (ref, i) { add(ref.source, ref.quote, f.ref_lines[i], false); });
      if (f.nearest) add(f.nearest.source, f.nearest.quote, f.nearest_line, true);
    });
    if (!order.length) {
      notesBox.appendChild(el('p', 'empty-notes', D.banner ? T.no_notes_nosrc : T.no_notes));
      return;
    }
    order.forEach(function (src) {
      notesBox.appendChild(el('h2', 'lbl', T.notes_label + ' · ' + src));
      groups[src].forEach(function (e) { notesBox.appendChild(e); });
    });
  }
  function targetsOf(i) {     // bir işaretin ipleri: [{note|mark, cls}]
    var out = [];
    marks[i].span.ids.forEach(function (id) {
      var f = D.findings[id];
      if (!f) {
        (markOf[id] || []).forEach(function (j) { if (j !== i) out.push({ mark: j, cls: 'wb' }); });
        return;
      }
      (f.source_refs || []).forEach(function (ref) {
        out.push({ note: noteOf[noteKey(ref.source, ref.quote)], cls: f.kind === 'altered' ? 'wy' : 'wg' });
      });
      if (f.nearest) out.push({ note: noteOf[noteKey(f.nearest.source, f.nearest.quote)], cls: f.origin === 'fabricated' ? 'wr' : 'wq' });
    });
    return out;
  }

  /* ---------- ipler ---------- */
  function visibleIn(r, box) { return r.bottom > box.top + 4 && r.top < box.bottom - 4; }
  function drawWires(animate) {
    while (wires.firstChild) wires.removeChild(wires.firstChild);
    if (NARROW.matches || !marks.length) return;
    var rr = $('rp').getBoundingClientRect(), nb = notesBox.getBoundingClientRect();
    var tb = $('text').getBoundingClientRect(), textL = tb.left - rr.left, textR = tb.right - rr.left;
    var set = state.intro ? state.introSet.slice() : [];
    [state.hover, state.active && state.active.mark].forEach(function (i) { if (i != null && set.indexOf(i) < 0) set.push(i); });
    set.forEach(function (i) {
      var rects = marks[i].el.getClientRects();
      if (!rects.length) return;
      var a = rects[rects.length - 1];
      targetsOf(i).forEach(function (t) {
        var d;
        if (t.mark != null) {
          var other = marks[t.mark].el.getClientRects()[0];
          if (!other) return;
          // çelişki ipi metnin üstünden geçmez: iki satırı soldaki kenar boşluğundan bağlar
          var a0 = rects[0], x0 = textL - 6, ya = a0.top + a0.height / 2 - rr.top;
          var yb = other.top + other.height / 2 - rr.top, bow = Math.max(4, Math.min(textL - 50, 16 + Math.abs(yb - ya) / 8));  // kenar işaretlerine değmez
          d = 'M' + n(x0) + ' ' + n(ya) + ' C' + n(x0 - bow) + ' ' + n(ya) + ' ' + n(x0 - bow) + ' ' + n(yb) + ' ' + n(x0) + ' ' + n(yb);
        } else {
          if (t.note == null) return;
          var b = notes[t.note].el.getBoundingClientRect();
          if (!visibleIn(b, nb)) return;
          // ip, satırın kalanını harflerin altından (çizgi hizasında) geçer, sonra nota kıvrılır
          var x0 = a.right - rr.left + 3, y1 = a.bottom - rr.top + 4, x1 = Math.max(x0, textR + 8);
          var x2 = b.left - rr.left, y2 = Math.max(nb.top, Math.min(nb.bottom, b.top + b.height / 2)) - rr.top, mx = (x1 + x2) / 2;
          d = 'M' + n(x0) + ' ' + n(y1) + ' L' + n(x1) + ' ' + n(y1) +
            ' C' + n(mx) + ' ' + n(y1) + ' ' + n(mx) + ' ' + n(y2) + ' ' + n(x2) + ' ' + n(y2);
        }
        var p = sv('path', { d: d, 'class': t.cls });
        wires.appendChild(p);
        if (animate && !REDUCE) {
          var delay = (marks[i].delay || 300) + 200;
          if (t.cls === 'wr' || t.cls === 'wq') {
            p.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 600, delay: delay + 600, fill: 'backwards' });
          } else {
            var len = Math.ceil(p.getTotalLength()) + 2;
            p.animate([{ strokeDasharray: len + ' ' + len, strokeDashoffset: len },
              { strokeDasharray: len + ' ' + len, strokeDashoffset: 0 }], { duration: 1000, delay: delay, easing: 'ease', fill: 'backwards' });
          }
        }
      });
    });
  }
  var queued = false;
  function redraw() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(function () { queued = false; drawWires(false); });
  }

  /* ---------- açıklama kartı ---------- */
  function verdict(id) {
    var f = D.findings[id];
    if (!f) return '↔ ' + T.verdict.contradiction;
    return f.marks + ' ' + (f.claim_type === 'commitment' ? T.commitment + ': ' : '') + T.verdict[f.kind];
  }
  function row(label, content, sub) {
    var r = el('div', 'r'), body = el('div');
    r.appendChild(el('i', '', label));
    if (sub) body.appendChild(el('small', '', sub));
    if (typeof content === 'string') body.appendChild(document.createTextNode(content));
    else body.appendChild(content);
    r.appendChild(body);
    return r;
  }
  function quote(text, ops, side) {   // side: 'src' -> del gösterilir, 'doc' -> ins gösterilir
    var q = el('span', 'q');
    q.appendChild(document.createTextNode('“'));
    if (!ops) q.appendChild(document.createTextNode(text));
    else {
      var first = true;
      ops.forEach(function (o) {
        if ((o[0] === 'del' && side === 'doc') || (o[0] === 'ins' && side === 'src')) return;
        if (!first) q.appendChild(document.createTextNode(' '));
        first = false;
        q.appendChild(o[0] === 'same' ? document.createTextNode(o[1]) : el(o[0], '', o[1]));
      });
    }
    q.appendChild(document.createTextNode('”'));
    return q;
  }
  function srcLabel(src, line) { return src + (line ? ' · ' + fmt(T.line, { n: line }) : ''); }
  function links(urls) {
    var box = el('span');
    urls.forEach(function (u, i) {
      if (i) box.appendChild(document.createTextNode(', '));
      if (/^https?:\/\//i.test(u)) {
        var a = el('a', '', u);
        a.setAttribute('href', u);
        a.setAttribute('target', '_blank');
        a.setAttribute('rel', 'noopener noreferrer');
        box.appendChild(a);
      } else box.appendChild(document.createTextNode(u));
    });
    return box;
  }
  function findingBlock(id) {
    var f = D.findings[id], b = el('div', 'fb k-' + kindOf(id));
    b.appendChild(el('h3', '', verdict(id)));
    if (!f) {
      var c = contra(id);
      b.appendChild(row('A', quote(c.a.quote), c.a.location));
      b.appendChild(row('B', quote(c.b.quote), c.b.location));
      if (c.note && c.note.trim()) b.appendChild(row(T.what, c.note));
      return b;
    }
    var refs = f.source_refs || [];
    if (f.kind === 'fabricated' || (f.nearest && f.kind === 'elaborated')) {
      if (f.nearest) b.appendChild(row(T.nearest, quote(f.nearest.quote, f.diff, 'src'), srcLabel(f.nearest.source, f.nearest_line)));
      else if (f.kind === 'fabricated') b.appendChild(row(T.in_source, T.none_near));
    }
    refs.forEach(function (ref, i) {
      b.appendChild(row(T.in_source, quote(ref.quote, i === 0 ? f.diff : null, 'src'), srcLabel(ref.source, f.ref_lines[i])));
    });
    b.appendChild(row(T.in_doc, quote(f.quote, f.diff, 'doc'), f.location));
    if (f.nearest) b.appendChild(row(T.derived, f.nearest.change));
    if (f.correction) b.appendChild(row(T.correction, f.correction));
    if (f.web_sources && f.web_sources.length) b.appendChild(row(T.web, links(f.web_sources)));
    if (f.note) b.appendChild(row(f.kind === 'altered' ? T.what : T.note, f.note));
    if (f.suggestion) b.appendChild(row(T.suggestion, f.suggestion));
    if (f.kind === 'sourced' || f.kind === 'verified') b.appendChild(el('p', 'fine', T.footnote));
    return b;
  }
  function idleCard() {
    card.textContent = '';
    card.className = 'why idle';
    card.setAttribute('aria-label', T.card_label);
    card.appendChild(el('p', 'hint', D.text == null ? T.card_hint_list : T.card_hint));
  }
  function setOn(on) {
    marks.forEach(function (m) { m.el.classList.remove('on'); });
    notes.forEach(function (x) { x.el.classList.remove('on'); });
    if (!on || on.mark == null) return;
    marks[on.mark].el.classList.add('on');
    var first = null;
    targetsOf(on.mark).forEach(function (t) {
      if (t.note == null) return;
      notes[t.note].el.classList.add('on');
      if (first == null) first = notes[t.note].el;
    });
    if (first && !NARROW.matches) {   // not yan sütunda görünmüyorsa yalnızca o sütunu kaydır
      var nb = notesBox.getBoundingClientRect(), r = first.getBoundingClientRect();
      if (!visibleIn(r, nb) || r.top < nb.top || r.bottom > nb.bottom) notesBox.scrollTop += r.top - nb.top - 12;
    }
  }
  function openCard(markIdx, ids, focus) {
    endIntro();
    state.active = { mark: markIdx, ids: ids };
    card.textContent = '';
    card.className = 'why pop k-' + worst(ids);
    var top = el('div', 'top');
    top.appendChild(el('h2', 'lbl', ids.length > 1 ? fmt(T.many, { n: ids.length }) : T.card_label));
    var x = el('button', 'x', '×');
    x.type = 'button';
    x.setAttribute('aria-label', T.close);
    x.addEventListener('click', function () { closeCard(true); });
    top.appendChild(x);
    card.appendChild(top);
    ids.forEach(function (id) { card.appendChild(findingBlock(id)); });
    setOn(state.active);
    drawWires(false);
    if (focus) card.focus();
  }
  function closeCard(restore) {
    var a = state.active;
    state.active = null;
    setOn(null);
    idleCard();
    drawWires(false);
    if (restore && a && a.mark != null) marks[a.mark].el.focus();
  }
  function spanIds(i) {
    return marks[i].span.ids.slice().sort(function (a, b) { return RANK[kindOf(a)] - RANK[kindOf(b)]; });
  }

  /* ---------- bölüm listesi ---------- */
  function rowFor(id) {
    var f = D.findings[id], c = f ? null : contra(id);
    var btn = el('button', 'row' + (quiet(id) ? ' calm' : ''));
    btn.type = 'button';
    btn.appendChild(el('span', 'm', f ? f.marks : '↔'));
    btn.appendChild(el('span', 'loc', f ? f.location : c.a.location + ' ↔ ' + c.b.location));
    btn.appendChild(el('span', 'qt', f ? '“' + short(f.quote, 160) + '”' : '“' + short(c.a.quote, 70) + '” ↔ “' + short(c.b.quote, 70) + '”'));
    btn.addEventListener('click', function () { goTo(id); });
    return btn;
  }
  function goTo(id) {
    var at = markOf[id];
    if (!at || !at.length) { openCard(null, [id], true); return; }
    var i = at[0], ids = [id].concat(spanIds(i).filter(function (x) { return x !== id; }));
    marks[i].el.scrollIntoView({ block: 'center', behavior: REDUCE ? 'auto' : 'smooth' });
    openCard(i, ids, false);
    marks[i].el.focus({ preventScroll: true });
  }
  function buildList() {
    var list = $('list');
    if (D.text == null) list.classList.add('cards');
    list.appendChild(el('h2', 'lbl', T.all_findings));
    D.sections.forEach(function (s) {
      list.appendChild(el('h3', 'lbl', s.title));
      s.ids.forEach(function (id) { list.appendChild(rowFor(id)); });
    });
    if (D.text != null && D.unfound.length) {
      $('unfound').hidden = false;
      $('unfound-title').textContent = T.unfound_title;
      $('unfound-hint').textContent = T.unfound_hint;
      D.unfound.forEach(function (id) { $('unfound-list').appendChild(rowFor(id)); });
    }
  }

  /* ---------- açılış ---------- */
  function endIntro() {
    if (!state.intro) return;
    state.intro = false;
    state.timers.forEach(clearTimeout);
    state.timers = [];
    countRing(0);                  // yarıda kesilen açılış halkayı 0'da bırakmasın
    $('sum').style.opacity = '';
    drawWires(false);
  }
  function countRing(dur) {
    var target = pct(), ring = $('ring'), out = $('pct'), t0 = null;
    if (!D.ratio) return;
    if (REDUCE || !dur) { ring.style.setProperty('--p', target); out.textContent = pctText(target); return; }
    (function step(ts) {
      if (t0 == null) t0 = ts;
      var k = Math.min(1, (ts - t0) / dur), v = Math.round(target * (1 - Math.pow(1 - k, 3)));
      ring.style.setProperty('--p', v);
      out.textContent = pctText(v);
      if (k < 1) requestAnimationFrame(step);
    })(performance.now());
  }
  function onScreen() {
    return marks.map(function (m, i) { return i; }).filter(function (i) {
      var r = marks[i].el.getBoundingClientRect();
      return r.top >= 0 && r.bottom <= window.innerHeight;
    });
  }
  function intro() {
    endIntro();
    if (state.active) closeCard(false);
    layout();
    var seen = onScreen();
    // dar ekranda kart alttan açılan bir paneldir; kendiliğinden açılıp metni örtmesin
    var firstCheck = NARROW.matches ? undefined : seen.filter(function (i) { return marks[i].need; })
      .sort(function (a, b) { return RANK[marks[a].kind] - RANK[marks[b].kind] || a - b; })[0];
    if (REDUCE) {
      countRing(0);
      drawWires(false);
      if (firstCheck != null) openCard(firstCheck, spanIds(firstCheck), false);
      return;
    }
    state.intro = true;
    state.introSet = seen.slice(0, 12);
    animateMarks(seen);
    drawWires(true);
    $('sum').style.opacity = '0';
    $('sum').style.transition = 'none';
    var last = seen.length ? marks[seen[seen.length - 1]].delay + 900 : 600;
    state.timers.push(setTimeout(function () { countRing(1300); }, 600));
    state.timers.push(setTimeout(function () {
      $('sum').style.transition = 'opacity .8s';
      $('sum').style.opacity = '1';
    }, Math.min(3600, last)));
    state.timers.push(setTimeout(function () {
      var keep = state.introSet;
      if (firstCheck != null) openCard(firstCheck, spanIds(firstCheck), false);
      state.intro = true;          // açılış ipleri ilk kullanıcı hareketine kadar kalır
      state.introSet = keep;
      drawWires(false);
    }, Math.min(4400, last + 500)));
    if (!D.ratio) return;
    $('pct').textContent = pctText(0);
    $('ring').style.setProperty('--p', 0);
  }

  /* ---------- olaylar ---------- */
  function wire() {
    marks.forEach(function (m, i) {
      m.el.addEventListener('click', function () { openCard(i, spanIds(i), false); });
      m.el.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openCard(i, spanIds(i), true); }
      });
      var on = function () { state.hover = i; m.el.classList.add('hov'); drawWires(false); };
      var off = function () { if (state.hover === i) state.hover = null; m.el.classList.remove('hov'); drawWires(false); };
      m.el.addEventListener('mouseenter', on);
      m.el.addEventListener('mouseleave', off);
      m.el.addEventListener('focus', on);
      m.el.addEventListener('blur', off);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && state.active) closeCard(card.contains(document.activeElement));
    });
    $('filter').addEventListener('click', function () {
      var on = document.body.classList.toggle('focus');
      this.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    $('replay').addEventListener('click', intro);
    ['wheel', 'touchstart', 'pointerdown'].forEach(function (ev) {
      window.addEventListener(ev, function (e) {
        if (!(e.target.closest && e.target.closest('#replay'))) endIntro();
      }, { passive: true });
    });
    window.addEventListener('scroll', redraw, { passive: true });
    notesBox.addEventListener('scroll', redraw, { passive: true });
    var t, lastH = 0;
    var relayout = function () {
      clearTimeout(t);
      t = setTimeout(function () { layout(); drawWires(false); }, 120);
    };
    window.addEventListener('resize', relayout);
    if (window.ResizeObserver) {   // defterin boyu değişirse (geç yüklenen font vb.) işaretleri yeniden ölç
      new ResizeObserver(function () {
        var h = paper.offsetHeight;
        if (lastH && h !== lastH) relayout();
        lastH = h;
      }).observe(paper);
    }
  }

  buildHead();
  buildText();
  buildNotes();
  buildList();
  wire();
  countRing(0);
  // el yazısı font yüklenince başlık satırının yüksekliği değişebilir; ölçümden önce bekle
  var fontsReady = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
  fontsReady.then(function () { requestAnimationFrame(intro); });
})();
