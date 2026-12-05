---
title: "Colophon"
type: "page"
layout: "single"
description: "How this site is built, what it measures, and how we estimate its carbon footprint — stated openly, no greenwash."
---

Observability turned on its own publication. This page is the honest accounting:
how the site is built, what it loads, and how the footprint badge in the footer
arrives at its numbers. Awareness, not absolution.

<div class="scry-colophon">
  <div class="scry-colophon__cmd"><b>scry@ops</b>:~$ cat colophon.txt</div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">generator</span><span class="scry-colophon__v">Hugo · static HTML, no server runtime</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">delivery</span><span class="scry-colophon__v">prebuilt files served as-is</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">analytics</span><span class="scry-colophon__v"><a href="https://umami.is/">Umami</a> · cookieless, no personal data · script self-hosted; page-view and page-speed events go to Umami Cloud</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">newsletter</span><span class="scry-colophon__v"><a href="https://scryops.substack.com">Substack</a> · a plain link, nothing loads from Substack until you click</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">feed</span><span class="scry-colophon__v"><a href="/index.xml">RSS</a> · every article, guide, how-to and Q&amp;A, with its excerpt</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">offline</span><span class="scry-colophon__v">service worker · reads from cache when the network drops</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">fonts</span><span class="scry-colophon__v">all <span class="eco">self-hosted</span> — Space Mono, Courier Prime, IBM Plex Mono, Atkinson Hyperlegible, Press Start 2P, Doto, Pixelify Sans (no CDN; Pixelify re-cut for label sizes: C, G, S, Z, 2, 3, 5, 6 and 9 get apertures wide enough to stay open, and B a square stem, so none reads as O, 8 or S)</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">diagrams</span><span class="scry-colophon__v">Mermaid · pre-rendered static SVG <span class="eco">(0 JS, themes via CSS vars)</span></span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">deps</span><span class="scry-colophon__v"><span class="eco">0</span> runtime dependencies · budget: none by default</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">carbon</span><span class="scry-colophon__v">estimated per visit — see <a href="#method">method</a></span></div>
</div>

## Annual footprint

The loop opened when we first instrumented the publication closes here: the site
measuring itself, published openly. **2026 is the baseline year** — each future
year lands beside it so the trend is visible, not just asserted.

<div class="scry-colophon">
  <div class="scry-colophon__cmd"><b>scry@ops</b>:~$ footprint --year 2026</div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">pages</span><span class="scry-colophon__v">33 published</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">median page</span><span class="scry-colophon__v"><span class="eco">2.8 KB</span> · HTML, gzipped</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">heaviest</span><span class="scry-colophon__v">25.1 KB · HTML, gzipped</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">shared</span><span class="scry-colophon__v">35.4 KB · CSS + JS, cached after the first visit</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">font set</span><span class="scry-colophon__v">289.1 KB · all faces, cached; a page uses a subset — Lite / blocked = 0</span></div>
  <div class="scry-colophon__row"><span class="scry-colophon__k">trend</span><span class="scry-colophon__v"><span class="eco">baseline</span> · first year of record</span></div>
</div>

Measured from the built site (`public/`), gzipped, by
[`scripts/footprint-report.py`](https://github.com/radra23/scryops-site/blob/main/scripts/footprint-report.py)
— inspectable and reproducible: run it after a build and you get these numbers.
One third-party destination: Umami, at gateway.umami.is. Every page sends it
two small POSTs: the page-view event on load, and a page-speed event when you
leave or switch tabs. That second one carries three words and nothing else: how
fast the main content appeared (LCP), how quickly the page answered your first
click or key (INP), and whether the layout jumped (CLS), each graded `good`,
`ni` (needs improvement), `poor`, or `n/a` when your browser doesn't measure it.
No timings, no element names, no scroll or click positions: grades are enough
to tell which pages read slowly, so that's all that leaves your browser. One
exception: if you switch tabs before touching the page, then come back and use
it, a single follow-up carries the same three grades plus a `late` flag, so a
quick tab switch doesn't leave the click-speed grade blank.
Pressing the newsletter's Subscribe button sends one more small event the same
way, so we can see which pages lead to sign-ups. Everything else (HTML, CSS,
JS, fonts, diagrams and the analytics script itself) comes from this site. Every page sits well within its per-template budget
(article 100 KB, guide 200 KB, front page 120 KB), and the whole site is small
enough to cache offline in full.

Subscribing to the newsletter happens on Substack (scryops.substack.com), not
on this site, and is covered by [Substack's privacy policy](https://substack.com/privacy).
The site only links there, so no Substack code or request runs on these pages.

## Method

The footprint badge in the footer measures **this page's real network
transfer** using the browser's [Performance API][perf] — the same
`resource` and `navigation` timing entries you'd read off any instrumented
service. It sums `transferSize` across every resource the page actually
pulled, then converts bytes to an estimated carbon figure:

```text
gCO₂e = transferred_GB × Σ(segment energy, kWh/GB) × 494 gCO₂e/kWh

  data centre   0.055 operational + 0.012 embodied
  network       0.059 operational + 0.013 embodied
  user device   0.080 operational + 0.081 embodied
                                    ────────────────
                             Σ =    0.300 kWh/GB
  (a green-hosting factor would offset the data-centre operational
   share; we keep it 0 — github.io isn't a verified green host)
```

This is the **[Sustainable Web Design v4][swd]** model — the same one the
[CO2.js][co2js] library implements — **inlined** into the footprint script so the
badge adds *no runtime dependency* (keeping the `0 runtime deps` budget above
honest). Energy is summed across three system segments — data centre, network,
and user device — each with an operational and an embodied share, then
multiplied by the global grid intensity, `494 gCO₂e/kWh` ([Ember][ember]). It's
an approximation, not a meter — treat it as an order-of-magnitude signal, the
way you'd treat a sampled trace rather than a billing record.

### What the number honestly leaves out

- **Repeat visits read lighter.** `transferSize` reflects the *network*, so
  cached assets count as ~0 on a return visit. That's correct — a returning
  reader really does pull fewer bytes — but it means the badge shows less
  than a cold first load.
- **Cross-origin assets report zero.** Resources served without a
  `Timing-Allow-Origin` header return `transferSize: 0`. Fonts are now all
  self-hosted and counted, diagrams are pre-rendered SVG with no library to
  load, and the Umami script is self-hosted too, so the meter sees it. What's
  still hidden is what Umami posts to its own server (the page-view event, and
  the page-speed event sent as you leave), which sends no such header. They're
  small requests, but the badge can't weigh them.
- **It's modelled averages, not your request.** The SWD model uses
  global-average energy intensities and grid carbon — not your actual device,
  network, or the grid where the page was served. It's a rigorous industry
  estimate, not a per-request measurement.
- **`hugo server` reads high.** The local dev server doesn't gzip its
  responses; production hosting does. The badge measures real `transferSize`,
  so testing it against localhost compares raw, uncompressed bytes to a budget
  sized for compressed transfer — a page can show "over budget" in dev while
  sitting well under it once deployed. `scripts/footprint-report.py` measures
  gzip and matches production; trust that number over a localhost reading if
  the two disagree.

The point isn't a precise gram count. It's the habit: a publication about
seeing your systems clearly should be able to see itself.

[perf]: https://developer.mozilla.org/en-US/docs/Web/API/Performance_API
[swd]: https://sustainablewebdesign.org/estimating-digital-emissions/
[co2js]: https://developers.thegreenwebfoundation.org/co2js/overview/
[ember]: https://ember-energy.org/data/
