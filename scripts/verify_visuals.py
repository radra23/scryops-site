#!/usr/bin/env python3
"""Verify scryops article visuals.

Run from the repo root after adding/editing figures:

    python3 scripts/verify_visuals.py [content/articles/my-article.md ...]

With no arguments it scans every markdown file under content/. Checks:
  1. every {{< obs-* >}} / {{< mermaid >}} reference resolves to a shortcode file
  2. each referenced obs-*.html SVG is well-formed XML and each HTML fragment has balanced tags
  3. normalize-tags.py passes (tag casing)
  4. figure labels don't trip the OTel correctness traps (see CLAUDE.md > OTel Correctness Gotchas)
  5. every published page has a current share card (full scan only; see render-cards.py)

Exit code is non-zero if any hard check fails. OTel hits are warnings (judgment needed).
Standard library only.
"""
import sys, os, re, glob, subprocess
import xml.dom.minidom as minidom
from html.parser import HTMLParser
import mermaid_lib

SHORTCODE_DIR = os.path.join("themes", "scryops", "layouts", "shortcodes")
VOID = {"br", "hr", "img", "input", "meta", "link", "rect", "line", "circle",
        "polyline", "polygon", "path", "use", "stop", "ellipse", "source"}
NAMED_ENTS = {"&rsquo;": "'", "&lsquo;": "'", "&rdquo;": '"', "&ldquo;": '"',
              "&mdash;": "-", "&ndash;": "-", "&middot;": ".", "&times;": "x",
              "&amp;": "&amp;", "&nbsp;": " ", "&hellip;": "...", "&deg;": " "}

GREEN, RED, YEL, DIM, OFF = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m"
def ok(m):   print(f"{GREEN}OK{OFF}   {m}")
def fail(m): print(f"{RED}FAIL{OFF} {m}")
def warn(m): print(f"{YEL}WARN{OFF} {m}")


class Balance(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.error = None
    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)
    def handle_startendtag(self, tag, attrs):
        pass
    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        elif tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass
        else:
            self.error = f"unexpected </{tag}>"


def check_wellformed(path):
    txt = open(path, encoding="utf-8").read()
    m = re.search(r"<svg.*?</svg>", txt, re.S)
    if m:
        test = m.group(0)
        for k, v in NAMED_ENTS.items():
            test = test.replace(k, v)
        test = re.sub(r"&(?!#?\w+;)", "&amp;", test)
        try:
            minidom.parseString(test)
        except Exception as e:
            return False, f"SVG not well-formed XML: {e}"
    b = Balance()
    b.feed(txt)
    if b.error:
        return False, b.error
    leftover = [t for t in b.stack if t not in ("style",)]
    if leftover:
        return False, f"unbalanced tags, open at EOF: {leftover}"
    return True, "well-formed"


# A lone straight double quote in SVG text content (an odd count per <svg>,
# outside tags) leaves Hugo's minifier (tdewolff, --minify) in XML mode from
# that SVG to the end of the page: it strips the space after inline tags and
# emits empty elements as <i/>, which HTML never closes, so every later
# paragraph inherits their styles. The dev server doesn't minify, so this only
# shows on the deployed site (#192). Paired quotes, apostrophes, &quot; and
# curly quotes are all fine; quotes produced by a template action are escaped
# by Hugo, so actions are stripped before counting.
_SVG = re.compile(r"<svg\b.*?</svg>", re.S)
_ACTION = re.compile(r"\{\{.*?\}\}", re.S)
_TAG = re.compile(r"<[^<>]*>")


def lone_quote_svgs(txt):
    """Return (line, snippet) for each <svg> whose text holds an odd number of
    straight double quotes."""
    hits = []
    for m in _SVG.finditer(txt):
        text = _TAG.sub("\x00", _ACTION.sub("", m.group(0)))
        if text.count('"') % 2:
            line = txt.count("\n", 0, m.start()) + 1
            run = next(r for r in text.split("\x00") if r.count('"') % 2)
            hits.append((line, " ".join(run.split())[:60]))
    return hits


def check_lone_quotes():
    """Every template and content file, not only referenced shortcodes: a
    partial or a raw <svg> in Markdown breaks the page the same way."""
    print(f"\n{DIM}— lone straight quotes in SVG text (minifier) —{OFF}")
    files = (glob.glob("themes/scryops/layouts/**/*.html", recursive=True)
             + glob.glob("layouts/**/*.html", recursive=True)
             + glob.glob("content/**/*.md", recursive=True))
    bad = False
    for f in sorted(files):
        for line, snippet in lone_quote_svgs(open(f, encoding="utf-8").read()):
            fail(f"{f}:{line}: SVG text has an unpaired straight \" near '{snippet}' — "
                 "use a curly quote or &quot; (it breaks --minify for the rest of the page)")
            bad = True
    if not bad:
        ok(f"no unpaired straight quotes in SVG text ({len(files)} files)")
    return bad


OTEL_PATTERNS = [
    (re.compile(r"jaeger\s+exporter|exporter\s*[:=]\s*jaeger\b", re.I),
     "labels a 'jaeger exporter' — removed in v0.85; use otlp/jaeger -> jaeger:4317"),
    (re.compile(r"otel/opentelemetry-collector(?!-contrib)\b"),
     "uses otel/opentelemetry-collector — prefer ...-collector-contrib for OTTL/most configs"),
    (re.compile(r"OTEL_SERVICE_VERSION"),
     "references OTEL_SERVICE_VERSION — no such env var; set service.version as a resource attribute or via OTEL_RESOURCE_ATTRIBUTES"),
    (re.compile(r"routing\s+connector[\s\S]{0,40}affinit", re.I),
     "implies routing connector gives trace-ID affinity — use loadbalancingexporter"),
]
BURN = re.compile(r"14\s*[x×][\s\S]{0,60}\b2\s*h(ours?)?\b", re.I)


def check_otel(path):
    txt = open(path, encoding="utf-8").read()
    hits = [msg for rx, msg in OTEL_PATTERNS if rx.search(txt)]
    if BURN.search(txt):
        hits.append("burn-rate label pairs 14x with '2 hours' — a 14x burn exhausts a 30d budget in ~2.1 days")
    return hits


def shortcode_refs(md):
    txt = open(md, encoding="utf-8").read()
    return re.findall(r"{{<\s*([a-zA-Z0-9_-]+)", txt)


def check_diagram_svgs(articles):
    """Every {{< mermaid >}} block must have a committed, current SVG; warn on orphans."""
    out_dir = os.path.join("themes", "scryops", "assets", "diagrams")
    referenced = set()
    hard = False
    print(f"\n{DIM}— diagram SVG pre-render —{OFF}")
    for md, source in mermaid_lib.iter_mermaid_blocks(articles):
        h = mermaid_lib.diagram_hash(source)
        referenced.add(h)
        path = os.path.join(out_dir, f"{h}.svg")
        if os.path.exists(path):
            esc = mermaid_lib.double_escaped(open(path, encoding="utf-8").read())
            over = mermaid_lib.sequence_overflows(open(path, encoding="utf-8").read())
            if esc:
                fail(f"{md} [{h}]: double-escaped label text {sorted(set(esc))} — re-run scripts/render-diagrams.py")
                hard = True
            elif over:
                label, needed, width = over[0]
                fail(f"{md} [{h}]: {len(over)} sequence label(s) wider than their box, e.g. '{label}' "
                     f"needs {needed:.0f} of {width:.0f} — top-level fontFamily/fontSize in "
                     "scripts/mermaid-config.json must match the drawn face; re-run scripts/render-diagrams.py")
                hard = True
            else:
                ok(f"{md} [{h}]: SVG present")
        else:
            fail(f"{md} [{h}]: missing SVG — run scripts/render-diagrams.py")
            hard = True
    # orphan check only meaningful on a full scan (no file args)
    if len(sys.argv) <= 1 and os.path.isdir(out_dir):
        for svg in glob.glob(os.path.join(out_dir, "*.svg")):
            h = os.path.splitext(os.path.basename(svg))[0]
            if h not in referenced:
                warn(f"orphan SVG {svg} — no diagram references it (safe to git rm)")
    return hard


def check_share_cards():
    """Every published page needs a committed, current share card (full scan only)."""
    import card_lib
    print(f"\n{DIM}— share cards —{OFF}")
    problems = card_lib.stale_cards()
    for path, why in problems:
        fail(f"{path}: {why} — run scripts/render-cards.py")
    if not problems:
        ok(f"{len(list(card_lib.pages())) + 1} share cards present and current")
    for orphan in card_lib.orphan_cards():
        warn(f"orphan card {orphan} — run scripts/render-cards.py --prune")
    return bool(problems)


def main():
    if not os.path.isdir(SHORTCODE_DIR):
        fail(f"run me from the repo root — {SHORTCODE_DIR} not found")
        return 2
    articles = sys.argv[1:] or glob.glob("content/**/*.md", recursive=True)
    hard_fail = False
    checked_files = set()

    print(f"{DIM}— reference resolution & well-formedness —{OFF}")
    for md in articles:
        if not os.path.exists(md):
            fail(f"{md}: not found"); hard_fail = True; continue
        for name in shortcode_refs(md):
            if name in ("mermaid",) or not name.startswith("obs-"):
                continue
            scf = os.path.join(SHORTCODE_DIR, f"{name}.html")
            if not os.path.exists(scf):
                fail(f"{md}: {{{{< {name} >}}}} -> no shortcode file {scf}"); hard_fail = True
                continue
            if scf in checked_files:
                continue
            checked_files.add(scf)
            good, msg = check_wellformed(scf)
            (ok if good else fail)(f"{name}.html: {msg}")
            hard_fail = hard_fail or not good

    if not checked_files:
        warn("no obs-* shortcodes referenced in the given file(s)")

    print(f"\n{DIM}— OTel correctness (warnings) —{OFF}")
    any_otel = False
    for scf in sorted(checked_files):
        for msg in check_otel(scf):
            warn(f"{os.path.basename(scf)}: {msg}"); any_otel = True
    if not any_otel:
        ok("no OTel correctness red flags in referenced figures")

    print(f"\n{DIM}— tag casing —{OFF}")
    tagscript = os.path.join("scripts", "normalize-tags.py")
    if os.path.exists(tagscript):
        r = subprocess.run([sys.executable, tagscript], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip() or "(no output)")
        if r.returncode != 0:
            hard_fail = True
    else:
        warn(f"{tagscript} not found — skipping")

    if check_diagram_svgs(articles):
        hard_fail = True

    if len(sys.argv) <= 1 and check_lone_quotes():
        hard_fail = True

    if len(sys.argv) <= 1 and check_share_cards():
        hard_fail = True

    print()
    if hard_fail:
        fail("verification FAILED — fix the items above")
        return 1
    ok("all hard checks passed" + (" (review OTel warnings above)" if any_otel else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
