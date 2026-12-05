/* ============================================================
   scryops — footprint.js  (permacomputing, Phase 2)
   Measures THIS page's real transfer size from the Performance API
   and estimates CO₂, then fills any [data-footprint] badge on the
   page. No build step, no third-party calls — observability applied
   to the publication itself.

   transferSize reflects the NETWORK, so cached resources count as
   ~0 on repeat visits (a return visitor sees a lighter footprint —
   that's correct). Caveat: cross-origin resources without a
   Timing-Allow-Origin header report transferSize 0, so a CDN font
   is invisible here until you self-host it (that's Phase 4, and a
   reason to do it).

   Carbon uses the Sustainable Web Design v4 model — the one CO2.js
   (@tgwf/co2) implements — inlined below so the badge adds no runtime
   dependency. Method + constants are published at /colophon/#method.
   ============================================================ */
(function () {
  // --- carbon model: Sustainable Web Design v4 (as implemented by CO2.js) ---
  // Per-segment energy in kWh/GB: operational (op*) + embodied (em*). The
  // green-hosting factor offsets only the data-centre operational share; kept
  // at 0 — conservative and honest (github.io isn't a verified green host).
  var SWD = {
    opDC: 0.055, emDC: 0.012,    // data centre
    opNet: 0.059, emNet: 0.013,  // network
    opDev: 0.080, emDev: 0.081,  // user device
    grid: 494,                   // gCO₂e/kWh — global average (Ember)
    green: 0                     // green-hosting factor, 0–1
  };
  var DEFAULT_BUDGET = 120 * 1024; // bytes; per-page override via data-fp-budget

  function totalBytes() {
    if (!('performance' in window) || !performance.getEntriesByType) return null;
    var bytes = 0;
    var res = performance.getEntriesByType('resource');
    for (var i = 0; i < res.length; i++) bytes += (res[i].transferSize || 0);
    var nav = performance.getEntriesByType('navigation')[0];
    if (nav) bytes += (nav.transferSize || 0);
    return bytes;
  }

  // SWD v4 per-byte: sum the segment energy (green offsets only the data-centre
  // operational share), then apply grid carbon intensity.
  function grams(bytes) {
    var kwhPerGB = (SWD.opDC * (1 - SWD.green) + SWD.emDC)
                 + (SWD.opNet + SWD.emNet)
                 + (SWD.opDev + SWD.emDev);
    return bytes / 1e9 * kwhPerGB * SWD.grid;
  }

  function fmtBytes(b) {
    if (b < 1024) return b + ' B';
    if (b < 1048576) return (b / 1024).toFixed(1) + ' KB';
    return (b / 1048576).toFixed(2) + ' MB';
  }
  function fmtG(g) {
    if (g < 0.01) return '<0.01 g CO\u2082';
    return '~' + (g < 1 ? g.toFixed(2) : g.toFixed(1)) + ' g CO\u2082';
  }

  function render() {
    var hosts = document.querySelectorAll('[data-footprint]');
    if (!hosts.length) return;
    var bytes = totalBytes();
    hosts.forEach(function (host) {
      if (bytes === null) { host.setAttribute('hidden', ''); return; }
      var set = function (sel, txt) { var el = host.querySelector(sel); if (el) el.textContent = txt; };
      var fill0 = host.querySelector('[data-fp-fill]');
      // Repeat visit: every resource came from cache, so transferSize is 0.
      // "0 B" reads like a bug — say so plainly instead.
      if (bytes === 0) {
        set('[data-fp-size]', 'cached');
        set('[data-fp-co2]', '~0 g CO₂');
        set('[data-fp-status]', '✓ served from cache');
        set('[data-fp-note]', 'no new transfer this visit');
        if (fill0) fill0.style.width = '0%';
        host.classList.remove('over');
        return;
      }
      var budget = parseInt(host.getAttribute('data-fp-budget'), 10) || DEFAULT_BUDGET;
      var pct = Math.min(100, Math.round(bytes / budget * 100));
      var under = bytes <= budget;
      set('[data-fp-size]', fmtBytes(bytes));
      set('[data-fp-co2]', fmtG(grams(bytes)));
      set('[data-fp-status]', under ? '\u2713 under budget' : '\u26A0 over budget');
      set('[data-fp-note]', pct + '% of the ' + fmtBytes(budget) + ' page budget');
      var fill = host.querySelector('[data-fp-fill]');
      if (fill) fill.style.width = pct + '%';
      host.classList.toggle('over', !under);
    });
  }

  // --- field vitals (RUM-lite) ---------------------------------------------
  // LCP, CLS and INP from the same Performance API the badge reads, sent as one
  // Umami custom event when the page is hidden (the only point all three are
  // final; see sendVitals for the single late-INP follow-up). No library, no new endpoint: if Umami isn't loaded, this is a no-op.
  // Umami can't do percentiles, so values go out pre-bucketed (see summarize).
  var vitals = {};
  function observe(type, cb, opts) {
    var PO = window.PerformanceObserver;
    if (!PO || !PO.supportedEntryTypes || PO.supportedEntryTypes.indexOf(type) < 0) return false;
    try {
      new PO(function (list) { list.getEntries().forEach(cb); })
        .observe(Object.assign({ type: type, buffered: true }, opts || {}));
      return true;
    } catch (e) { return false; }
  }

  // LCP: the latest candidate wins.
  observe('largest-contentful-paint', function (e) { vitals.lcp = e.startTime; });

  // CLS: largest "session window" (shifts <1s apart, window ≤5s), per web.dev.
  // A page that never shifts has CLS 0 (good), not "unmeasured": seed it once
  // the observer is known to work, so stable pages don't land in 'n/a'.
  var win = { value: 0, first: 0, last: 0 };
  function onShift(e) {
    if (e.hadRecentInput) return;
    if (win.value && e.startTime - win.last < 1000 && e.startTime - win.first < 5000) {
      win.value += e.value;
    } else {
      win = { value: e.value, first: e.startTime, last: e.startTime };
    }
    win.last = e.startTime;
    vitals.cls = Math.max(vitals.cls || 0, win.value);
  }
  if (observe('layout-shift', onShift)) vitals.cls = vitals.cls || 0;

  // INP (approx.): slowest interaction. True INP drops one outlier per 50
  // interactions; reading sessions here rarely get near 50.
  // `event` only reports interactions ≥40ms, so a fast click would look like
  // "no interaction" ('n/a'). `first-input` is emitted for the first tap/click/
  // key regardless of speed, so any interacting reader gets a real INP bucket.
  function onInteraction(e) {
    if (e.interactionId || e.entryType === 'first-input') {
      vitals.inp = Math.max(vitals.inp || 0, e.duration);
    }
  }
  observe('event', onInteraction, { durationThreshold: 40 });
  observe('first-input', onInteraction);

  // Labels, not raw values: Umami shows a property as a share of its values,
  // so "good 84%" is directly readable; raw ms would be hundreds of rows.
  // Thresholds are the Core Web Vitals cut-offs. 'n/a' (Safari has no LCP/INP;
  // no interaction → no INP) keeps the denominator honest instead of silently
  // describing only Chromium readers who clicked.
  function summarize(v) {
    function rate(x, good, poor) {
      return x == null ? 'n/a' : x <= good ? 'good' : x <= poor ? 'ni' : 'poor';
    }
    if (v.lcp == null && v.cls == null && v.inp == null) return null;
    return {
      lcp: rate(v.lcp, 2500, 4000),
      inp: rate(v.inp, 200, 500),
      cls: rate(v.cls, 0.1, 0.25)
    };
  }

  // One event per page view, with one exception. The first hide (often a tab
  // switch) can land before the reader has touched anything, which would pin
  // inp to 'n/a' for a reader who comes back and interacts. So a second event
  // is allowed, but only when it adds the one thing the first lacked: a
  // measured INP. It carries late:'yes' so the extra row can be filtered out
  // of page-view counts. Never more than two, and never a repeat of a send
  // that already had an INP (pagehide after hide is therefore a no-op).
  var sends = 0, sentHadInp = false;
  function sendVitals() {
    if (sends >= 2 || !window.umami || typeof window.umami.track !== 'function') return;
    var payload = summarize(vitals);
    if (!payload) return;
    if (sends === 1) {
      if (sentHadInp || payload.inp === 'n/a') return;
      payload.late = 'yes';
    }
    sends++;
    sentHadInp = payload.inp !== 'n/a';
    try { window.umami.track('vitals', payload); } catch (e) {}
  }
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'hidden') sendVitals();
  });
  window.addEventListener('pagehide', sendVitals);

  // Run after load so late/async resources are included.
  if (document.readyState === 'complete') setTimeout(render, 0);
  else window.addEventListener('load', function () { setTimeout(render, 200); });

  window.scryopsFootprint = render; // re-run manually if you inject content
})();
