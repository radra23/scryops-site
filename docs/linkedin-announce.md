# Announcing new pages on LinkedIn

When a page goes live on scryops.dev, a workflow drafts a LinkedIn post for it,
waits for your approval, then posts it to your profile with the page's key
figure as a large image.

```
push to main ─► Deploy Hugo site ─► Announce on LinkedIn
                                     plan: next new page, live? preview in run summary
                                     post: ⏸ approval (env `linkedin`) ─► LinkedIn ─► ledger
```

It posts a *link post* ("New article on scryops: …"), not a native LinkedIn
Article. LinkedIn has no API for Articles.

## How "new" is decided

A ledger, `announced.json` on the `linkedin-state` branch, lists every page
already announced. A page is announced when it is published (`draft: false`),
dated today or earlier, not in the ledger, and its URL returns 200. That covers
the usual flow of flipping a draft to `false`, and makes reruns safe.

- **First run:** there is no ledger, so every page already live is recorded as
  baseline and nothing is posted. Turning this on never floods your feed.
- **One page per run**, oldest first. The daily run (07:41 UTC) drains any queue
  and catches pages that weren't live when their deploy finished.
- **Paced.** Automatic runs only offer a post on Tuesday, Wednesday or Thursday,
  and at least two days after the previous one, so a batch of merges becomes
  about two posts a week. The run summary says which day it is holding for.
  Manual runs ignore the pacing.
- **Future-dated pages** wait: Hugo only builds them in a deploy after their date.

## One-time setup

1. **LinkedIn app.** At <https://www.linkedin.com/developers/apps> create an app
   (it needs a Company Page to attach to; the ScryOps page is fine), then under
   **Products** add *Share on LinkedIn* and *Sign In with LinkedIn using OpenID
   Connect*. Both are self-serve, no review.
2. **Credentials (terminal route only).** Under **Auth**, add
   `http://localhost:8765/callback` as an authorized redirect URL, and put the
   app's client ID and secret in `.env` (gitignored):
   ```
   LINKEDIN_CLIENT_ID=...
   LINKEDIN_CLIENT_SECRET=...
   ```
3. **Token.** Either way takes two minutes:
   - **In the browser:** open LinkedIn's
     [token generator](https://www.linkedin.com/developers/tools/oauth/token-generator),
     pick the app, tick `openid`, `profile` and `w_member_social`, request the
     token and approve. Paste it as the secret `LINKEDIN_ACCESS_TOKEN` in the
     `linkedin` environment, and set the repo variable
     `LINKEDIN_TOKEN_EXPIRES_AT` to the expiry date (ISO, 60 days out).
   - **From a terminal** (GitHub CLI signed in as radra23, app credentials in
     `.env`, redirect `http://localhost:8765/callback` authorized on the app):
     `python3 scripts/linkedin-auth.py` does all of the above.

   `LINKEDIN_AUTHOR_URN` is optional: when unset, the workflow asks LinkedIn
   who the token belongs to.
4. **Approval gate.** Settings → Environments → `linkedin` → *Required
   reviewers* → add yourself. Optionally restrict deployment branches to
   `main`. Without a reviewer, posts go out unattended.
5. **Try it.** Actions → *Announce on LinkedIn* → *Run workflow* with
   `dry_run` ticked. The first run records the baseline; run it again with a
   page path to see a real preview.

## Day to day

Publish as usual. After the deploy, the run summary shows the exact post. You
get the approval request from GitHub; approve, and the environment link opens
the post on LinkedIn.

Per-page frontmatter, both optional:

```yaml
linkedin: false            # never announce this page
linkedin_text: |           # your own post text instead of the generated one
  Most sampling advice optimises for cost and quietly loses the requests you need.

  https://scryops.dev/articles/sampling-strategy/

  #Tracing #OpenTelemetry
```

`#Words` become real LinkedIn hashtags; everything else is escaped for you.
### The image

A LinkedIn post carries either a link preview or a large image, not both. Posts
go out as **image posts**: the page's first figure, screenshotted from the live
site in the dark theme, with the link in the text.

A feed shows an image about 390px wide on a phone and crops anything taller than
4:5, so the image is built to fill that frame:

- It is cropped to the figure's panels, without the card around them or the caption.
- Two-panel figures are stacked, with the scryops wordmark, the card's title and
  the page address in a column beside them. Wide figures (diagrams, charts) get
  those above and below. The renderer keeps whichever layout leaves the text larger.
- The title is the one line that is readable in the feed without tapping (about
  14px on a phone). Figure labels come out near 9px on a phone and 13px on desktop.
- A caveat in the caption survives as a note: a caption that says "illustrative"
  adds "Illustrative numbers, not a measurement."

The run summary shows the exact image before you approve, with its alt text
(taken from the figure's own description).

Per page, in frontmatter:

```yaml
linkedin_figure: 2                 # use the 2nd figure on the page
linkedin_image: /images/photo.png  # use this file under static/ instead
linkedin_image: card               # no image: a link preview with the share card
```

A page with no figure falls back to the link preview with the share card, and
so does any post whose image fails to render or upload.

### The text

The generated text opens on the excerpt's first sentence, then the rest of the
excerpt, the link, and up to three hashtags from `tags`. The title is left to
the link preview, which uses `card.title` when the page has one, so it matches
the title drawn on the thumbnail.

**Announce an older page** (for example one swallowed by the baseline): run the
workflow manually with `page` set to `content/articles/foo.md` or
`articles/foo`. Tick `again` to repost something already announced.

## Token renewal (every 60 days)

Self-serve LinkedIn tokens last 60 days and come with no refresh token, so a
human signs in again. Two weeks before expiry, *LinkedIn token expiry* opens an
issue. Issue a new token as in setup step 3; the next weekly check closes the
issue. If the token does lapse, the post job fails with a re-auth message and
the page stays queued, so nothing is lost.

## Knobs and files

| What | Where |
|---|---|
| API version (`YYYYMM`, default `202608`) | repo variable `LINKEDIN_API_VERSION`; bump it when LinkedIn retires a version |
| Posting days (default `tue,wed,thu`) | repo variable `LINKEDIN_POST_DAYS` |
| Days between posts (default `2`) | repo variable `LINKEDIN_MIN_GAP_DAYS` |
| Figure rendering (size, framing, source line) | `scripts/linkedin-figure.mjs` |
| Post text template | `plain_text()` in `scripts/linkedin_lib.py` |
| Ledger | `announced.json` on branch `linkedin-state` (edit by hand to skip or reset) |
| Workflows | `.github/workflows/linkedin.yml`, `.github/workflows/linkedin-token-check.yml` |
| Tests | `pytest scripts/test_linkedin_lib.py` |

Posting to the ScryOps **Company Page** instead of your profile needs LinkedIn's
Community Management API, which goes through review; that would be a separate
change.
