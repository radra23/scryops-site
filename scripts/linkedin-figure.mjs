#!/usr/bin/env node
// Screenshot a page's key figure from the live site, for the LinkedIn post image.
//
//   node scripts/linkedin-figure.mjs <page-url> <out.png> [--nth 1]
//
// Writes <out.png> and <out.png>.json ({alt, width, height, layout}). Exits 3
// when the page has no figure, so the caller can fall back to the share card.
//
// The figure is rendered in the site's dark theme at a phone-like width, where
// the two-panel figures stack: a portrait image reads far better in a feed
// than a wide one. Figures that would come out taller than 4:5 are rendered at
// desktop width instead. The caption is left out and a small source line is
// added, because an image post has no link preview.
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
const [url, out] = args;
if (!url || !out) {
  console.error('usage: linkedin-figure.mjs <page-url> <out.png> [--nth N]');
  process.exit(2);
}

const SELECTOR = 'main figure.diagram';      // content figures; mascot cards are figure.scry-cucco
const NARROW = 620, WIDE = 1280;             // viewport widths: stacked vs side-by-side panels
const MAX_PORTRAIT = 1.6;                    // a stacked figure taller than this is rendered wide instead
const MAX_RATIO = 1.25;                      // 4:5, the tallest image a feed shows uncropped
const PAD = 28, SCALE = 2;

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

  // Load the page at a width, pick the figure, and hide its caption: captions
  // are small, long, and often say "left" or "right", which is wrong once the
  // panels stack. The post text and the alt text carry the words instead.
  const prepare = async (width) => {
    await page.setViewport({ width, height: 1000, deviceScaleFactor: SCALE });
    await page.goto(url, { waitUntil: 'networkidle2', timeout: 60000 });
    await page.evaluate(() => document.fonts.ready);
    const figures = await page.$$(SELECTOR);
    if (figures.length < nth) return null;
    const figure = figures[nth - 1];
    const alt = await figure.evaluate((el) => {
      const pick = (s) => (s || '').replace(/\s+/g, ' ').trim();
      const svg = el.querySelector('svg');
      const text = pick([...el.querySelectorAll('svg > desc')].map((d) => d.textContent).join(' '))
        || pick(svg?.getAttribute('aria-label'))
        || pick(el.querySelector('img')?.getAttribute('alt'))
        || pick(el.querySelector('figcaption')?.textContent);
      el.querySelectorAll('figcaption').forEach((c) => { c.style.display = 'none'; });
      el.style.margin = '0';
      // The sticky header and reading bar would sit on top of the screenshot.
      for (const node of document.querySelectorAll('body *')) {
        const position = getComputedStyle(node).position;
        if ((position === 'fixed' || position === 'sticky') && !node.contains(el)) node.style.display = 'none';
      }
      el.scrollIntoView({ block: 'start' });
      const clipped = [el, ...el.querySelectorAll('*')].some((n) => n.scrollWidth > n.clientWidth + 2
        && getComputedStyle(n).overflowX !== 'visible');
      return { text, clipped };
    });
    return { figure, alt: alt.text, clipped: alt.clipped, box: await figure.boundingBox() };
  };

  let layout = 'stacked';
  let shot = await prepare(NARROW);
  if (!shot) {
    console.error(`No figure #${nth} matching "${SELECTOR}" on ${url}`);
    process.exit(3);
  }
  if (shot.clipped || shot.box.height / shot.box.width > MAX_PORTRAIT) {
    layout = 'wide';
    shot = await prepare(WIDE);
  }

  // Frame the screenshot: page background, padding, and a source line (an
  // image post has no link preview). Composed on the same page so the site's
  // fonts and colours apply.
  const raw = await shot.figure.screenshot({ type: 'png', encoding: 'base64' });
  await page.setViewport({ width: Math.ceil(shot.box.width) + PAD * 2, height: 1000, deviceScaleFactor: SCALE });
  await page.evaluate((b64, width, pad, maxRatio) => {
    const bg = getComputedStyle(document.body).backgroundColor;
    const source = location.host + location.pathname.replace(/\/$/, '');
    document.body.innerHTML = '';
    document.body.style.cssText = `margin:0;padding:0;background:${bg};min-height:0`;
    const frame = document.createElement('div');
    frame.id = 'li-frame';
    frame.style.cssText = `display:inline-block;padding:${pad}px;background:${bg}`;
    const img = document.createElement('img');
    img.src = 'data:image/png;base64,' + b64;
    img.style.cssText = `display:block;width:${width}px;height:auto`;
    const line = document.createElement('div');
    line.textContent = source;
    line.style.cssText = 'margin-top:16px;font:500 13px/1.4 var(--font-code, ui-monospace, monospace);'
      + 'letter-spacing:.03em;color:var(--mc-ink-secondary, #999)';
    frame.append(img, line);
    document.body.appendChild(frame);
    return img.decode().then(() => {
      // Too tall for the feed: widen the frame instead of cropping the figure.
      const { width: w, height: h } = frame.getBoundingClientRect();
      if (h / w > maxRatio) {
        frame.style.boxSizing = 'border-box';
        frame.style.width = Math.ceil(h / maxRatio) + 'px';
        img.style.margin = '0 auto';
      }
    });
  }, raw, shot.box.width, PAD, MAX_RATIO);
  const need = await page.$eval('#li-frame', (f) => Math.ceil(f.getBoundingClientRect().width));
  await page.setViewport({ width: need, height: 1000, deviceScaleFactor: SCALE });
  const frame = await page.$('#li-frame');
  const framed = await frame.boundingBox();
  await frame.screenshot({ path: out, type: 'png' });
  const alt = shot.alt;
  const meta = {
    alt: alt.slice(0, 1000),
    width: Math.round(framed.width * SCALE),
    height: Math.round(framed.height * SCALE),
    layout,
  };
  writeFileSync(out + '.json', JSON.stringify(meta, null, 2) + '\n');
  console.log(`${out}: ${meta.width}x${meta.height} (${layout})`);
} finally {
  await browser.close();
}
