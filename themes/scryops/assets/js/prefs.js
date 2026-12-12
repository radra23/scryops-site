/* ============================================================
   scryops — reading preferences
   Supersedes mode-toggle.js. Manages, persists, and applies:
     • theme   : 'dark' | 'light' | 'calm'   -> html.light / html.calm
     • legible : Atkinson Hyperlegible face   -> html.pref-legible
     • spacing : looser lines & tracking      -> html.pref-spacing
     • reduce  : no transitions/animations     -> html.pref-reduce
     • mono    : collapse hue onto value ramp -> html.pref-mono
   Stored as JSON under 'scryops-prefs'. Re-themes Mermaid on change.

   Inline the FOUC guard (see README) in <head> BEFORE the stylesheet
   so the stored prefs paint on the first frame.
   ============================================================ */
(function () {
  var KEY = 'scryops-prefs';
  var root = document.documentElement;
  var DEFAULTS = { theme: 'dark', legible: false, spacing: false, reduce: false, mono: false, lite: false };

  function load() {
    var stored = null, legacy = null;
    try { stored = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) {}
    try { legacy = localStorage.getItem('scryops-mode'); } catch (e) {}
    var prefs = Object.assign({}, DEFAULTS, stored || (legacy ? { theme: legacy } : {}));
    // Auto-enable Lite on a data-saver / metered connection — unless the reader
    // has already made an explicit Lite choice (permacomputing Phase 3).
    var explicitLite = stored && Object.prototype.hasOwnProperty.call(stored, 'lite');
    if (!explicitLite) {
      try { if (navigator.connection && navigator.connection.saveData) prefs.lite = true; } catch (e) {}
    }
    return prefs;
  }

  var prefs = load();

  function apply() {
    root.classList.toggle('light', prefs.theme === 'light');
    root.classList.toggle('calm', prefs.theme === 'calm');
    root.classList.toggle('pref-legible', !!prefs.legible);
    root.classList.toggle('pref-spacing', !!prefs.spacing);
    root.classList.toggle('pref-reduce', !!prefs.reduce);
    root.classList.toggle('pref-mono', !!prefs.mono);
    root.classList.toggle('pref-lite', !!prefs.lite);
    syncUI();
  }

  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(prefs)); } catch (e) {}
  }

  function set(patch) { Object.assign(prefs, patch); save(); apply(); }

  function syncUI() {
    document.querySelectorAll('[data-pref-theme]').forEach(function (b) {
      b.setAttribute('aria-pressed', String(b.dataset.prefTheme === prefs.theme));
    });
    document.querySelectorAll('[data-pref-toggle]').forEach(function (b) {
      b.setAttribute('aria-checked', String(!!prefs[b.dataset.prefToggle]));
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    apply();

    var panel = document.querySelector('.scry-prefs__panel');
    var btn = document.querySelector('.scry-prefs__btn');
    if (btn && panel) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        var open = panel.hasAttribute('hidden');
        if (open) panel.removeAttribute('hidden'); else panel.setAttribute('hidden', '');
        btn.setAttribute('aria-expanded', String(open));
        // Move focus into the dialog on open, to the active theme (the control
        // a reader most often came for), so keyboard and screen-reader users
        // land inside it. Escape (below) hands focus back to the button.
        if (open) {
          var first = panel.querySelector('[data-pref-theme][aria-pressed="true"]') ||
                      panel.querySelector('button');
          if (first) first.focus();
        }
      });
      document.addEventListener('click', function (e) {
        if (!panel.hasAttribute('hidden') && !panel.contains(e.target) && e.target !== btn) {
          panel.setAttribute('hidden', ''); btn.setAttribute('aria-expanded', 'false');
        }
      });
      // Tabbing past the last control used to leave the panel open on top of
      // the element that had just taken focus. Close when focus moves to
      // something outside it (no relatedTarget = the window lost focus: stay).
      panel.addEventListener('focusout', function (e) {
        var to = e.relatedTarget;
        if (to && to !== btn && !panel.contains(to)) {
          panel.setAttribute('hidden', ''); btn.setAttribute('aria-expanded', 'false');
        }
      });
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && !panel.hasAttribute('hidden')) {
          panel.setAttribute('hidden', ''); btn.setAttribute('aria-expanded', 'false'); btn.focus();
        }
      });
    }

    document.querySelectorAll('[data-pref-theme]').forEach(function (b) {
      b.addEventListener('click', function () { set({ theme: b.dataset.prefTheme }); });
    });
    document.querySelectorAll('[data-pref-toggle]').forEach(function (b) {
      b.addEventListener('click', function () {
        var k = b.dataset.prefToggle; var p = {}; p[k] = !prefs[k]; set(p);
      });
    });
  });

  window.scryopsPrefs = { get: function () { return Object.assign({}, prefs); }, set: set };
})();
