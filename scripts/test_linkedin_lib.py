"""Tests for the LinkedIn announce pipeline (linkedin_lib.py + linkedin-announce.py).

Standard library only apart from pytest, matching CI. Network calls are
replaced, so nothing here talks to LinkedIn or scryops.dev.

Run: pytest scripts/test_linkedin_lib.py
"""
import datetime as dt
import importlib.util
import json
import os

import pytest
import linkedin_lib as ll

HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = dt.date(2026, 10, 12)


def write_md(path, fm, body="Body.\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"---\n{fm}\n---\n\n{body}")


def page_fm(title="A Title", date="2026-10-01", draft="false", extra=""):
    fm = (f'title: "{title}"\ndate: {date}\ndraft: {draft}\n'
          'excerpt: "An excerpt (with parens) and a #hash."\nreadtime: 5\n'
          'tags: ["OpenTelemetry", "Best Practices", "CI/CD", "Tracing"]')
    return fm + ("\n" + extra if extra else "")


def card(section, stem):
    path = os.path.join("static", "cards", section, f"{stem}.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(b"\x89PNG")


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def announce():
    spec = importlib.util.spec_from_file_location("announce", os.path.join(HERE, "linkedin-announce.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------- frontmatter ----------

def test_scalar_handles_quotes_blocks_and_absence(site):
    write_md("content/guides/a.md", page_fm(extra='linkedin_text: |\n  Line one.\n\n  Line two #Tag.\nweight: 3'))
    fm = ll.card_lib.frontmatter("content/guides/a.md")
    assert ll.scalar(fm, "title") == "A Title"
    assert ll.scalar(fm, "draft") == "false"
    assert ll.scalar(fm, "linkedin_text") == "Line one.\n\nLine two #Tag."
    assert ll.scalar(fm, "slug") is None


def test_scalar_unescapes_double_quoted_strings(site):
    write_md("content/qa/q.md", 'title: "Say \\"hi\\""\ndate: 2026-10-01\ndraft: false')
    assert ll.scalar(ll.card_lib.frontmatter("content/qa/q.md"), "title") == 'Say "hi"'


def test_tag_list_inline_and_block(site):
    write_md("content/guides/a.md", page_fm())
    write_md("content/guides/b.md", 'title: "B"\ndate: 2026-10-01\ntags:\n  - "SLOs"\n  - Alerting')
    assert ll.tag_list(ll.card_lib.frontmatter("content/guides/a.md")) == ["OpenTelemetry", "Best Practices", "CI/CD", "Tracing"]
    assert ll.tag_list(ll.card_lib.frontmatter("content/guides/b.md")) == ["SLOs", "Alerting"]


def test_page_url_respects_url_and_slug():
    assert ll.page_url("", "articles", "foo") == "https://scryops.dev/articles/foo/"
    assert ll.page_url('slug: "Bar"', "guides", "foo") == "https://scryops.dev/guides/bar/"
    assert ll.page_url('url: "/alert-body-template/"', "howtos", "x") == "https://scryops.dev/alert-body-template/"


def test_load_pages_skips_drafts_and_index_and_sorts_oldest_first(site):
    write_md("content/articles/new.md", page_fm(date="2026-10-10"))
    write_md("content/articles/old.md", page_fm(date="2026-09-01"))
    write_md("content/articles/draft.md", page_fm(draft="true"))
    write_md("content/articles/_index.md", 'title: "Articles"')
    write_md("content/articles/off.md", page_fm(extra="linkedin: false"))
    card("articles", "old")
    pages = ll.load_pages()
    assert [p.key for p in pages] == ["articles/old", "articles/off", "articles/new"]
    assert pages[0].card.endswith("static/cards/articles/old.png") and pages[2].card == ""
    assert pages[1].enabled is False


# ---------- post text ----------

def test_hashtags_are_cleaned_capped_and_deduplicated():
    assert ll.hashtag("Best Practices") == "BestPractices"
    assert ll.hashtag("CI/CD") == "CICD"
    assert ll.hashtag("3D") == ""
    p = ll.Page("a/b", "articles", "b", "x", "T", "", TODAY, ["SLOs", "slos", "AI", "eBPF", "Tracing"], "https://scryops.dev/a/b/")
    assert ll.plain_text(p).endswith("#SLOs #AI #eBPF")


def test_little_text_escapes_reserved_characters_but_keeps_hashtags():
    out = ll.to_little_text("Costs (really) drop by 50% @ scale_ok #OpenTelemetry, see https://x.dev/a#frag")
    assert "\\(really\\)" in out and "\\@" in out and "scale\\_ok" in out
    assert "{hashtag|\\#|OpenTelemetry}" in out
    assert "a\\#frag" in out                       # a URL fragment is not a hashtag


def test_commentary_has_lead_excerpt_link_and_tags(site):
    write_md("content/howtos/h.md", page_fm(title="Do the thing"))
    p = ll.load_pages()[0]
    text = ll.plain_text(p)
    assert text.startswith("An excerpt (with parens) and a #hash.\n\n")
    assert "Do the thing" not in text            # the title is left to the link preview
    assert "New how-to on scryops: https://scryops.dev/howtos/h/" in text
    assert text.endswith("#OpenTelemetry #BestPractices #CICD")
    assert "—" not in text


def test_custom_text_wins(site):
    write_md("content/qa/q.md", page_fm(extra='linkedin_text: "My own words. #SRE"'))
    p = ll.load_pages()[0]
    assert ll.commentary(p) == "My own words. {hashtag|\\#|SRE}"


def test_commentary_over_limit_raises():
    p = ll.Page("a/b", "articles", "b", "x", "T", "", TODAY, custom_text="x" * 3001)
    with pytest.raises(ValueError):
        ll.commentary(p)


def test_payload_shape():
    p = ll.Page("a/b", "articles", "b", "x", "Title", "Ex", TODAY, [], "https://scryops.dev/articles/b/")
    body = ll.post_payload(p, "urn:li:person:abc", "urn:li:image:1")
    assert body["author"] == "urn:li:person:abc"
    assert body["content"] == {"article": {"source": p.url, "title": "Title", "description": "Ex", "thumbnail": "urn:li:image:1"}}
    assert body["lifecycleState"] == "PUBLISHED" and body["visibility"] == "PUBLIC"
    assert "thumbnail" not in ll.post_payload(p, "urn:li:person:abc")["content"]["article"]


# ---------- ledger ----------

def pages_fixture(site):
    write_md("content/articles/live.md", page_fm(date="2026-10-01"))
    write_md("content/guides/today.md", page_fm(date="2026-10-12"))
    write_md("content/guides/future.md", page_fm(date="2026-11-01"))
    write_md("content/qa/off.md", page_fm(date="2026-10-02", extra="linkedin: false"))
    return ll.load_pages()


def test_baseline_records_only_live_pages(site):
    state = ll.baseline(ll.new_state(), pages_fixture(site), TODAY, "t")
    assert sorted(state["posts"]) == ["articles/live", "guides/today", "qa/off"]
    assert ll.pending(ll.load_pages(), state, TODAY) == []
    assert [p.key for p in ll.scheduled(ll.load_pages(), state, TODAY)] == ["guides/future"]


def test_pending_skips_ledger_opt_outs_and_future(site):
    pages = pages_fixture(site)
    state = ll.new_state()
    ll.record(state, ll.find(pages, "articles/live"), "t", "urn:li:share:1")
    assert [p.key for p in ll.pending(pages, state, TODAY)] == ["guides/today"]
    assert ll.find(pages, "content/guides/future.md").key == "guides/future"
    assert ll.find(pages, "./content/guides/today.md").key == "guides/today"


# ---------- CLI plan / post (network stubbed) ----------

def run(mod, monkeypatch, argv, live=True):
    monkeypatch.setattr(mod, "is_live", lambda url, timeout=15: live)
    monkeypatch.setattr("sys.argv", ["linkedin-announce.py", *argv])
    mod.main()


def outputs(capsys):
    return dict(l.split("=", 1) for l in capsys.readouterr().out.splitlines() if l.startswith(("key=", "state_changed=")))


def test_first_run_is_baseline_only(site, announce, monkeypatch, capsys):
    pages_fixture(site)
    open("state.json", "w").close()
    run(announce, monkeypatch, ["plan", "--state", "state.json", "--today", "2026-10-12"])
    assert outputs(capsys) == {"key": "", "state_changed": "true"}
    assert len(json.load(open("state.json"))["posts"]) == 3


def test_plan_picks_oldest_live_pending(site, announce, monkeypatch, capsys):
    pages = pages_fixture(site)
    write_md("content/howtos/also.md", page_fm(date="2026-10-11"))
    state = ll.baseline(ll.new_state(), pages, dt.date(2026, 10, 1), "t")
    announce.save_state("state.json", state)
    run(announce, monkeypatch, ["plan", "--state", "state.json", "--today", "2026-10-12", "--rounds", "1"])
    assert outputs(capsys)["key"] == "howtos/also"


def test_plan_waits_when_not_live(site, announce, monkeypatch, capsys):
    pages = pages_fixture(site)
    announce.save_state("state.json", ll.baseline(ll.new_state(), pages, dt.date(2026, 10, 1), "t"))
    run(announce, monkeypatch, ["plan", "--state", "state.json", "--today", "2026-10-12", "--rounds", "1"], live=False)
    assert outputs(capsys)["key"] == ""


def test_plan_ref_refuses_repeat_without_again(site, announce, monkeypatch):
    pages = pages_fixture(site)
    state = ll.new_state()
    ll.record(state, ll.find(pages, "articles/live"), "t", "urn:li:share:1")
    announce.save_state("state.json", state)
    with pytest.raises(SystemExit):
        run(announce, monkeypatch, ["plan", "--state", "state.json", "--ref", "content/articles/live.md"])


def test_post_uploads_card_posts_and_records(site, announce, monkeypatch):
    write_md("content/articles/a.md", page_fm())
    card("articles", "a")
    announce.save_state("state.json", ll.new_state())
    calls = []

    def fake_req(self, method, url, body=None, headers=None, raw=None):
        calls.append((method, url.split("?")[0], body))
        if "initializeUpload" in url:
            return 200, {}, {"value": {"uploadUrl": "https://upload.example/x", "image": "urn:li:image:42"}}
        if url.endswith("/rest/posts"):
            return 201, {"x-restli-id": "urn:li:share:99"}, None
        return 201, {}, None

    monkeypatch.setattr(announce.LinkedIn, "_req", fake_req)
    monkeypatch.setenv("LINKEDIN_ACCESS_TOKEN", "t")
    monkeypatch.setenv("LINKEDIN_AUTHOR_URN", "urn:li:person:me")
    monkeypatch.setenv("LINKEDIN_TOKEN_EXPIRES_AT", "2099-01-01T00:00:00+00:00")
    run(announce, monkeypatch, ["post", "--state", "state.json", "--key", "articles/a"])

    assert [c[0] for c in calls] == ["POST", "PUT", "POST"]
    assert calls[2][2]["content"]["article"]["thumbnail"] == "urn:li:image:42"
    entry = json.load(open("state.json"))["posts"]["articles/a"]
    assert entry["status"] == "announced" and entry["urn"] == "urn:li:share:99"

    calls.clear()   # a rerun is a no-op
    run(announce, monkeypatch, ["post", "--state", "state.json", "--key", "articles/a"])
    assert calls == []


def test_post_refuses_expired_token(site, announce, monkeypatch):
    write_md("content/articles/a.md", page_fm())
    announce.save_state("state.json", ll.new_state())
    monkeypatch.setenv("LINKEDIN_ACCESS_TOKEN", "t")
    monkeypatch.setenv("LINKEDIN_AUTHOR_URN", "urn:li:person:me")
    monkeypatch.setenv("LINKEDIN_TOKEN_EXPIRES_AT", "2020-01-01T00:00:00Z")
    with pytest.raises(SystemExit, match="expired"):
        run(announce, monkeypatch, ["post", "--state", "state.json", "--key", "articles/a"])


def test_post_looks_up_author_when_variable_is_unset(site, announce, monkeypatch):
    write_md("content/articles/a.md", page_fm())
    announce.save_state("state.json", ll.new_state())
    calls = []

    def fake_req(self, method, url, body=None, headers=None, raw=None):
        calls.append((method, url, body))
        if url.endswith("/v2/userinfo"):
            return 200, {}, {"sub": "abc123"}
        return 201, {"x-restli-id": "urn:li:share:7"}, None

    monkeypatch.setattr(announce.LinkedIn, "_req", fake_req)
    monkeypatch.setenv("LINKEDIN_ACCESS_TOKEN", "t")
    monkeypatch.delenv("LINKEDIN_AUTHOR_URN", raising=False)
    monkeypatch.delenv("LINKEDIN_TOKEN_EXPIRES_AT", raising=False)
    run(announce, monkeypatch, ["post", "--state", "state.json", "--key", "articles/a"])
    assert calls[0][1].endswith("/v2/userinfo")
    assert calls[-1][2]["author"] == "urn:li:person:abc123"


# ---------- hook-first text, single title, pacing ----------

def test_text_opens_on_the_first_sentence_of_the_excerpt():
    p = ll.Page("guides/x", "guides", "x", "x", "Title", "A hook, with error.type and v1.45.0 inside. Then the rest. And more.",
                TODAY, ["SLOs"], "https://scryops.dev/guides/x/")
    assert ll.plain_text(p).split("\n\n") == [
        "A hook, with error.type and v1.45.0 inside.", "Then the rest. And more.",
        "New guide on scryops: https://scryops.dev/guides/x/", "#SLOs"]


def test_text_without_excerpt_falls_back_to_the_title():
    p = ll.Page("qa/x", "qa", "x", "x", "A question?", "", TODAY, [], "https://scryops.dev/qa/x/")
    assert ll.plain_text(p) == "New Q&A on scryops: A question?\n\nhttps://scryops.dev/qa/x/"


def test_preview_uses_the_card_title_when_there_is_one(site):
    write_md("content/guides/a.md", page_fm(title="The Long Page Title", extra='card:\n  mascot: owl\n  title: "Short Card Title"'))
    write_md("content/guides/b.md", page_fm(title="Plain", extra="card:\n  mascot: owl"))
    a, b = ll.load_pages()
    assert ll.post_payload(a, "urn:li:person:x")["content"]["article"]["title"] == "Short Card Title"
    assert ll.post_payload(b, "urn:li:person:x")["content"]["article"]["title"] == "Plain"


def test_next_slot_respects_weekdays_and_gap():
    tue_wed_thu = ll.post_days("tue,wed,thu")
    state = ll.new_state()
    fri = dt.date(2026, 12, 4)
    assert ll.next_slot(state, fri, tue_wed_thu, 2) == dt.date(2026, 12, 8)          # no post yet: next Tuesday
    state["posts"]["guides/a"] = {"status": "announced", "at": "2026-12-08T09:00:00+00:00"}
    assert ll.next_slot(state, dt.date(2026, 12, 9), tue_wed_thu, 2) == dt.date(2026, 12, 10)   # Tue -> Thu
    assert ll.next_slot(state, dt.date(2026, 12, 9), tue_wed_thu, 3) == dt.date(2026, 12, 15)   # Fri is out
    assert ll.post_days("") == set(range(7)) and ll.post_days("Monday, fri") == {0, 4}


def test_paced_plan_holds_on_a_friday_but_manual_run_does_not(site, announce, monkeypatch, capsys):
    pages = pages_fixture(site)
    announce.save_state("state.json", ll.baseline(ll.new_state(), pages, dt.date(2026, 10, 1), "t"))
    base = ["plan", "--state", "state.json", "--today", "2026-12-04", "--rounds", "1"]
    run(announce, monkeypatch, base + ["--pace"])
    assert outputs(capsys)["key"] == ""
    run(announce, monkeypatch, base)
    assert outputs(capsys)["key"] == "guides/today"
    run(announce, monkeypatch, ["plan", "--state", "state.json", "--today", "2026-12-08", "--rounds", "1", "--pace"])
    assert outputs(capsys)["key"] == "guides/today"


# ---------- post image ----------

def preview_file(folder, page, alt="What the figure shows."):
    path = os.path.join(folder, ll.preview_stem(page) + ".png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(b"\x89PNG")
    json.dump({"alt": alt}, open(path + ".json", "w"))
    return path


def test_frontmatter_image_knobs(site):
    write_md("content/guides/a.md", page_fm(extra="linkedin_figure: 2"))
    write_md("content/guides/b.md", page_fm(extra="linkedin_image: card"))
    write_md("content/guides/c.md", page_fm())
    a, b, c = ll.load_pages()
    assert (a.figure_nth, a.image) == (2, "") and b.image == "card" and (c.figure_nth, c.image) == (1, "")


def test_image_post_payload_carries_media_and_alt(site):
    write_md("content/guides/a.md", page_fm())
    page = ll.load_pages()[0]
    path = preview_file("previews", page)
    assert ll.find_preview("previews", page) == (path, "What the figure shows.")
    body = ll.post_payload(page, "urn:li:person:x", "urn:li:image:9", as_image=True, alt="Alt.")
    assert body["content"] == {"media": {"id": "urn:li:image:9", "altText": "Alt."}}
    assert "scryops.dev/guides/a/" in body["commentary"]        # the link stays in the text
    assert ll.find_preview("", page) == (None, "") and ll.find_preview("elsewhere", page) == (None, "")


def post_env(monkeypatch):
    monkeypatch.setenv("LINKEDIN_ACCESS_TOKEN", "t")
    monkeypatch.setenv("LINKEDIN_AUTHOR_URN", "urn:li:person:me")
    monkeypatch.delenv("LINKEDIN_TOKEN_EXPIRES_AT", raising=False)


def test_post_with_a_preview_is_an_image_post_and_uses_it_up(site, announce, monkeypatch):
    write_md("content/guides/a.md", page_fm())
    card("guides", "a")
    path = preview_file("previews", ll.load_pages()[0])
    announce.save_state("state.json", ll.new_state())
    bodies = []

    def fake_req(self, method, url, body=None, headers=None, raw=None):
        if "initializeUpload" in url:
            return 200, {}, {"value": {"uploadUrl": "https://upload.example/x", "image": "urn:li:image:42"}}
        if "/rest/images/" in url:
            return 200, {}, {"status": "AVAILABLE"}
        if url.endswith("/rest/posts"):
            bodies.append(body)
            return 201, {"x-restli-id": "urn:li:share:1"}, None
        return 201, {}, None

    monkeypatch.setattr(announce.LinkedIn, "_req", fake_req)
    post_env(monkeypatch)
    run(announce, monkeypatch, ["post", "--state", "state.json", "--key", "guides/a", "--images", "previews"])
    assert len(bodies) == 1 and bodies[0]["content"]["media"] == {"id": "urn:li:image:42", "altText": "What the figure shows."}
    assert not os.path.exists(path) and not os.path.exists(path + ".json")


def test_failed_image_post_falls_back_to_the_link_preview(site, announce, monkeypatch):
    write_md("content/guides/a.md", page_fm())
    card("guides", "a")
    preview_file("previews", ll.load_pages()[0])
    announce.save_state("state.json", ll.new_state())
    bodies = []

    def fake_req(self, method, url, body=None, headers=None, raw=None):
        if "initializeUpload" in url:
            return 200, {}, {"value": {"uploadUrl": "https://upload.example/x", "image": "urn:li:image:42"}}
        if url.endswith("/rest/posts"):
            bodies.append(body)
            if "media" in body["content"]:
                raise SystemExit("LinkedIn POST failed: HTTP 422")
            return 201, {"x-restli-id": "urn:li:share:2"}, None
        return 200, {}, None

    monkeypatch.setattr(announce.LinkedIn, "_req", fake_req)
    post_env(monkeypatch)
    run(announce, monkeypatch, ["post", "--state", "state.json", "--key", "guides/a", "--images", "previews"])
    assert [list(b["content"]) for b in bodies] == [["media"], ["article"]]
    assert json.load(open("state.json"))["posts"]["guides/a"]["urn"] == "urn:li:share:2"


def test_image_step_card_opt_out_and_static_file(site, announce, monkeypatch, capsys):
    write_md("content/guides/a.md", page_fm(extra="linkedin_image: card"))
    write_md("content/guides/b.md", page_fm(extra="linkedin_image: /images/pic.png"))
    write_md("content/guides/c.md", page_fm(extra="linkedin_image: /images/missing.png"))
    os.makedirs("static/images")
    open("static/images/pic.png", "wb").write(b"\x89PNG")
    stale = preview_file("previews", ll.find(ll.load_pages(), "guides/a"))

    def image_rel(key):
        run(announce, monkeypatch, ["image", "--key", key, "--dir", "previews"])
        return [l for l in capsys.readouterr().out.splitlines() if l.startswith("image_rel=")][0]

    assert image_rel("guides/a") == "image_rel=" and not os.path.exists(stale)
    assert image_rel("guides/b") == "image_rel=previews/guides/b.png" and os.path.exists("previews/guides/b.png")
    assert image_rel("guides/c") == "image_rel="


def test_image_step_survives_a_missing_renderer(site, announce, monkeypatch, capsys):
    write_md("content/guides/a.md", page_fm())
    run(announce, monkeypatch, ["image", "--key", "guides/a", "--dir", "previews", "--renderer", "/nonexistent/render.mjs"])
    assert "image_rel=\n" in capsys.readouterr().out + "\n"
