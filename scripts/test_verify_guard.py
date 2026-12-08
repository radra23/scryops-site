import os, subprocess, sys, glob
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def test_guard_passes_clean():
    r = subprocess.run([sys.executable, "scripts/verify_visuals.py"],
                       cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "diagram SVG" in (r.stdout + r.stderr)  # the new section ran

def test_guard_fails_on_missing_svg(tmp_path):
    import mermaid_lib as m
    # pick any rendered svg, move it aside, expect non-zero, restore
    svgs = glob.glob(os.path.join(REPO, "themes/scryops/assets/diagrams/*.svg"))
    victim = svgs[0]; bak = victim + ".bak"
    os.rename(victim, bak)
    try:
        r = subprocess.run([sys.executable, "scripts/verify_visuals.py"],
                           cwd=REPO, capture_output=True, text=True)
        assert r.returncode != 0
        assert "render-diagrams" in (r.stdout + r.stderr)
    finally:
        os.rename(bak, victim)


def test_lone_quote_guard_matches_the_minifier():
    # Each case was built with `hugo --minify` (0.145): BROKEN ones left the
    # page in XML mode, the others did not.
    sys.path.insert(0, os.path.join(REPO, "scripts"))
    from verify_visuals import lone_quote_svgs
    svg = lambda body: f'<svg viewBox="0 0 10 10">{body}</svg>'
    broken = [
        '<text x="1" y="1">"cut off</text>',
        '<desc>says "cut off</desc><text x="1" y="1">x</text>',
        '<title>says "cut off</title>',
        '<text x="1" y="1">"a" and "b</text>',
    ]
    fine = [
        '<text x="1" y="1">"whole"</text>',
        '<text x="1" y="1">it\'s</text>',
        '<text x="1" y="1">&quot;cut off</text>',
        '<text x="1" y="1">\u201ccut off</text>',
        '<text x="1" y="1">"a</text><text x="1" y="2">b"</text>',
        '<text x="{{ index $c "x" }}" y="1">{{ printf "%s" $v }}</text>',
        '<text x="1" y="1">{{- /* a "comment */ -}}ok</text>',
    ]
    for body in broken:
        assert lone_quote_svgs(svg(body)), body
    for body in fine:
        assert not lone_quote_svgs(svg(body)), body
    # reports the line of the offending <svg>, and only that one
    txt = "<p>\n" + svg(fine[0]) + "\n" + svg(broken[0]) + "\n</p>"
    assert [l for l, _ in lone_quote_svgs(txt)] == [3]


def test_lone_quote_guard_fails_the_run():
    victim = os.path.join(REPO, "themes/scryops/layouts/shortcodes/zzz-lone-quote.html")
    with open(victim, "w", encoding="utf-8") as f:
        f.write('<svg viewBox="0 0 10 10"><text x="1" y="1">"cut off</text></svg>\n')
    try:
        r = subprocess.run([sys.executable, "scripts/verify_visuals.py"],
                           cwd=REPO, capture_output=True, text=True)
        assert r.returncode != 0
        assert "unpaired straight" in (r.stdout + r.stderr)
    finally:
        os.remove(victim)
