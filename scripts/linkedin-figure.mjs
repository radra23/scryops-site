#!/usr/bin/env node
// Screenshot a page's key figure from the live site, for the LinkedIn post image.
//
//   node scripts/linkedin-figure.mjs <page-url> <out.png> [--nth 1] [--title "Short title"]
//
// Writes <out.png> and <out.png>.json ({alt, width, height, layout, note}).
// Exits 3 when the page has no figure, so the caller can fall back to the
// share card.
//
// A feed shows an image about 390px wide on a phone and crops anything taller
// than 4:5, so the figure has to fill the frame. This crops to the figure's
// panels (not the card around them), tries the stacked and the side-by-side
// layout and keeps whichever leaves the text larger, then frames it with the
// scryops wordmark, the title (the one thing readable without tapping) and
// the source address (an image post has no link preview). A tall figure is
// limited by the 4:5 cap, so its text goes in a column beside it, where the
// width is free; a wide figure gets it above and below.
// The caption is left out, except that a caveat in it survives as a note.
//
// Needs puppeteer-core and a Chrome binary (CHROME_PATH, or the one GitHub's
// runners ship). Run by .github/workflows/linkedin.yml; not part of the build.
import { writeFileSync, existsSync } from 'node:fs';
import puppeteer from 'puppeteer-core';

const args = process.argv.slice(2);
const flag = (name, fallback) => {
  const i = args.indexOf(name);
  return i === -1 ? fallback : args.splice(i, 2)[1];
};
const nth = Math.max(1, parseInt(flag('--nth', '1'), 10) || 1);
const title = (flag('--title', '') || '').trim();
const [url, out] = args;
if (!url || !out) {
  console.error('usage: linkedin-figure.mjs <page-url> <out.png> [--nth N] [--title T]');
  process.exit(2);
}

const SELECTOR = 'main figure.diagram, main figure.obs-fig';   // content figures; mascot cards are figure.scry-cucco
const LAYOUTS = { stacked: 620, wide: 1280 };  // viewport widths: panels stacked vs side by side
const MAX_RATIO = 1.25;                        // 4:5, the tallest image a feed shows uncropped
const PAD = 20, SCALE = 3;                     // frame padding (css px); device pixels per css px
const TEXT_ROWS = 120;                         // rough height of the title and source rows above and below a figure
const TEXT_COLUMN = 172;                       // width of the text column beside a tall figure
// A caption sentence that qualifies the data must not be lost with the caption.
const CAVEATS = [[/illustrative/i, 'Illustrative numbers, not a measurement.']];

const chrome = process.env.CHROME_PATH
  || ['/usr/bin/google-chrome', '/usr/bin/chromium-browser', '/usr/bin/chromium'].find(existsSync);
if (!chrome) {
  console.error('No Chrome found; set CHROME_PATH.');
  process.exit(2);
}
const launchArgs = ['--no-sandbox', '--disable-gpu', '--hide-scrollbars'];
if (process.env.HTTPS_PROXY) launchArgs.push(`--proxy-server=${process.env.HTTPS_PROXY}`);

const browser = await puppeteer.launch({ executablePath: chrome, args: launchArgs, acceptInsecureCerts: !!process.env.HTTPS_PROXY });
try {
  const page = await browser.newPage();
  await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);

  // Load the page at a width and measure the figure's content: the panels
  // inside the card, without the card's frame or the caption.
  const measure = async (width) => {
    await page.setViewport({ width, height: 1000, deviceScaleFactor: SCALE });
    await page.goto(url, { waitUntil: 'networkidle2', timeout: 60000 });
    await page.evaluate(() => document.fonts.ready);
    const figures = await page.$$(SELECTOR);
    if (figures.length < nth) return null;
    return figures[nth - 1].evaluate((el) => {
      const pick = (s) => (s || '').replace(/\s+/g, ' ').trim();
      const svg = el.querySelector('svg');
      const caption = pick(el.querySelector('figcaption')?.textContent);
      const alt = pick([...el.querySelectorAll('svg > desc')].map((d) => d.textContent).join(' '))
        || pick(el.getAttribute('aria-label'))
        || pick(svg?.getAttribute('aria-label'))
        || pick(el.querySelector('img')?.getAttribute('alt'))
        || caption;
      // The sticky header and reading bar would sit on top of the screenshot.
      for (const node of document.querySelectorAll('body *')) {
        const position = getComputedStyle(node).position;
        if ((position === 'fixed' || position === 'sticky') && !node.contains(el)) node.style.display = 'none';
      }
      el.scrollIntoView({ block: 'start' });
      const card = el.querySelector('.diag-card') || el;
      if (card !== el) {                       // the card's surface would show as a band between stacked panels
        card.style.background = 'transparent';
        card.style.borderColor = 'transparent';
      }
      const shown = (n) => !['FIGCAPTION', 'STYLE', 'SCRIPT'].includes(n.tagName) && n.getBoundingClientRect().width > 0;
      let parts = [...card.children].filter(shown);
      while (parts.length === 1 && parts[0].tagName === 'DIV' && [...parts[0].children].filter(shown).length > 1) {
        parts = [...parts[0].children].filter(shown);
      }
      const rects = parts.map((n) => n.getBoundingClientRect());
      const left = Math.min(...rects.map((r) => r.left)), top = Math.min(...rects.map((r) => r.top));
      const right = Math.max(...rects.map((r) => r.right)), bottom = Math.max(...rects.map((r) => r.bottom));
      const clipped = [card, ...card.querySelectorAll('*')].some((n) => n.scrollWidth > n.clientWidth + 2
        && getComputedStyle(n).overflowX !== 'visible');
      return {
        alt, caption, clipped,
        clip: { x: left + window.scrollX, y: top + window.scrollY, width: right - left, height: bottom - top },
      };
    });
  };
  // The width the finished frame needs: wide enough for the figure, and wide
  // enough that the whole frame is no taller than 4:5. Smaller means larger text.
  const rowsWidth = (m) => Math.max(m.clip.width + 2 * PAD, (m.clip.height + TEXT_ROWS + 2 * PAD) / MAX_RATIO);
  const columnWidth = (m) => Math.max(m.clip.width + TEXT_COLUMN + 3 * PAD, (m.clip.height + 2 * PAD) / MAX_RATIO);
  const frameWidth = (m) => Math.min(rowsWidth(m), columnWidth(m));

  let layout = 'stacked';
  let shot = await measure(LAYOUTS.stacked);
  if (!shot) {
    console.error(`No figure #${nth} matching "${SELECTOR}" on ${url}`);
    process.exit(3);
  }
  const wide = await measure(LAYOUTS.wide);
  if (shot.clipped || frameWidth(wide) < frameWidth(shot)) {
    layout = 'wide';
    shot = wide;
  } else {
    shot = await measure(LAYOUTS.stacked);      // the page is at the wide width now; go back
  }

  const note = (CAVEATS.find(([pattern]) => pattern.test(shot.caption)) || [])[1] || '';
  const raw = await page.screenshot({ type: 'png', encoding: 'base64', clip: shot.clip });

  // Compose the frame on the same page, so the site's fonts, colours and
  // wordmark apply.
  const beside = columnWidth(shot) < rowsWidth(shot);
  await page.setViewport({ width: 1600, height: 1000, deviceScaleFactor: SCALE });
  await page.evaluate((b64, size, pad, maxRatio, heading, caveat, beside, textColumn) => {
    const bg = getComputedStyle(document.body).backgroundColor;
    const source = location.host + location.pathname.replace(/\/$/, '');
    const wordmark = document.querySelector('a.scry-wordmark')?.cloneNode(true);
    document.body.innerHTML = '';
    document.body.style.cssText = `margin:0;padding:0;background:${bg};min-height:0`;
    const small = 'font:500 12px/1.45 var(--font-code, ui-monospace, monospace);letter-spacing:.02em;'
      + 'color:var(--mc-ink-secondary, #999);overflow-wrap:break-word';
    const make = (text, css) => {
      const node = document.createElement('div');
      node.textContent = text;
      node.style.cssText = css;
      return node;
    };

    const head = document.createElement('div');           // wordmark + title
    if (wordmark) {
      wordmark.removeAttribute('href');
      wordmark.style.cssText = 'display:inline-flex;align-items:center;text-decoration:none;border:0;background:none;box-shadow:none;padding:0';
      head.appendChild(wordmark);
    }
    if (heading) {
      head.appendChild(make(heading, `margin-top:${beside ? 18 : 10}px;font:400 21px/1.25 var(--font-display, ui-monospace, monospace);`
        + 'letter-spacing:-.01em;color:var(--heading, #eee);text-wrap:balance'));
    }
    const foot = document.createElement('div');           // caveat + source
    if (caveat) foot.appendChild(make(caveat, `${small};margin-bottom:8px`));
    foot.appendChild(make(source.replace(/\//g, '/\u200b'), small));   // let the address break after a slash

    const img = document.createElement('img');
    img.src = 'data:image/png;base64,' + b64;
    img.style.cssText = `display:block;flex:none;width:${size.width}px;height:${size.height}px`;

    const frame = document.createElement('div');
    frame.id = 'li-frame';
    frame.style.cssText = `box-sizing:border-box;display:inline-flex;justify-content:center;padding:${pad}px;background:${bg}`;
    if (beside) {
      const text = document.createElement('div');
      text.style.cssText = `display:flex;flex-direction:column;justify-content:space-between;flex:none;`
        + `width:${textColumn}px;height:${size.height}px;margin-right:${pad}px`;
      text.append(head, foot);
      frame.append(text, img);
    } else {
      const column = document.createElement('div');
      column.style.cssText = `width:${size.width}px`;
      head.style.marginBottom = '14px';
      foot.style.marginTop = '12px';
      column.append(head, img, foot);
      frame.appendChild(column);
    }
    document.body.appendChild(frame);
    return img.decode().then(() => {
      // Too tall for the feed: widen the frame instead of cropping the figure.
      const { width: w, height: h } = frame.getBoundingClientRect();
      if (h / w > maxRatio) frame.style.width = Math.ceil(h / maxRatio) + 'px';
    });
  }, raw, { width: shot.clip.width, height: shot.clip.height }, PAD, MAX_RATIO, title, note, beside, TEXT_COLUMN);

  const frame = await page.$('#li-frame');
  const framed = await frame.boundingBox();
  await frame.screenshot({ path: out, type: 'png' });
  const meta = {
    alt: shot.alt.slice(0, 1000),
    width: Math.round(framed.width * SCALE),
    height: Math.round(framed.height * SCALE),
    layout,
    note,
    fill: +(shot.clip.width / framed.width).toFixed(2),   // share of the frame's width the figure takes
  };
  writeFileSync(out + '.json', JSON.stringify(meta, null, 2) + '\n');
  console.log(`${out}: ${meta.width}x${meta.height} (${layout}, figure fills ${Math.round(meta.fill * 100)}% of the width)`);
} finally {
  await browser.close();
}
