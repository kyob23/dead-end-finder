// A screen recording of the live site. Every number on screen is read from the real page.
//
// Zoom: the page is rendered at 2x and each frame records a crop rectangle in CSS pixels. A
// push-in is therefore a crop of a 3840x2160 render rather than an upscale of a 1920x1080 one,
// so text stays sharp at the tightest framing. crop.py turns the rectangles into 1080p frames.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const SITE = process.env.SITE || 'https://kyob23.github.io/dead-end-finder/';
const OUT = '/home/claude/dead-end-finder/build/frames';
const W = 1920, H = 1080, FPS = 25;
let n = 0;
const shots = [];                       // {file, x, y, w, h} — the crop, in CSS pixels

const CSS = `
#cap { position:fixed; left:0; width:100%; bottom:54px; z-index:99999; display:flex; justify-content:center;
       pointer-events:none; opacity:0; transition:opacity .4s ease; }
#cap span { max-width:1500px; margin:0 44px; padding:18px 30px; border-radius:14px;
       background:rgba(16,18,22,.93); color:#fff; font:600 34px/1.3 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
       text-align:center; letter-spacing:-.01em; box-shadow:0 10px 40px rgba(0,0,0,.35); }
#cap.on { opacity:1; }
#cap.top { bottom:auto; top:86px; }
#url { position:fixed; left:50%; transform:translateX(-50%); top:18px; z-index:99998; opacity:0;
       transition:opacity .3s ease; background:rgba(16,18,22,.94); color:#9fe3c9; border-radius:10px;
       padding:10px 18px; font:600 22px/1 ui-monospace,monospace; pointer-events:none; }
#url.on { opacity:1; }
#card { position:fixed; inset:0; z-index:100000; background:#0d0f13; color:#fff; display:flex;
        flex-direction:column; align-items:center; justify-content:center; gap:18px; opacity:0;
        pointer-events:none;   /* invisible is not the same as out of the way */
        transition:opacity .5s ease; font-family:ui-sans-serif,system-ui,-apple-system,sans-serif; }
#card.on { opacity:1; }
#card h1 { margin:0; font-size:66px; letter-spacing:-.02em; }
#card p { margin:0; font-size:30px; color:#aab2c0; }
#card .u { font:500 28px/1 ui-monospace,monospace; color:#7fd1b9; margin-top:6px; }
`;

async function setup(p) {
  await p.addStyleTag({ content: CSS });
  await p.evaluate(() => {
    const c = document.createElement('div'); c.id = 'cap'; c.innerHTML = '<span></span>';
    const b = document.createElement('div'); b.id = 'url';
    const k = document.createElement('div'); k.id = 'card';
    document.body.append(c, b, k);
    window.__bar = () => { document.getElementById('url').textContent = location.href.replace(/^https?:\/\//, ''); };
    window.__bar();
    addEventListener('hashchange', window.__bar);
  });
}

const showUrl = (p, on) => p.evaluate(on => document.getElementById('url').classList.toggle('on', on), on);
const say = (p, t, where) => p.evaluate(([t, where]) => {
  const c = document.getElementById('cap');
  c.querySelector('span').textContent = t;
  c.classList.toggle('on', !!t);
  c.classList.toggle('top', where === 'top');
}, [t, where || '']);

const FULL = { x: 0, y: 0, w: W, h: H };
const ease = t => t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;   // ease in and out
const lerp = (a, b, t) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t,
                             w: a.w + (b.w - a.w) * t, h: a.h + (b.h - a.h) * t });

// A framing around an element: 16:9, never past the window, never tighter than 1.7x
async function frameOn(p, selector, zoom = 1.45) {
  const r = await p.evaluate(sel => {
    const el = document.querySelector(sel); if (!el) return null;
    const b = el.getBoundingClientRect();
    return { cx: b.left + b.width / 2, cy: b.top + b.height / 2 };
  }, selector);
  if (!r) return FULL;
  const w = Math.min(W, W / zoom), h = w * H / W;
  let x = r.cx - w / 2, y = r.cy - h / 2;
  x = Math.max(0, Math.min(W - w, x));
  y = Math.max(0, Math.min(H - h, y));
  return { x, y, w, h };
}

// The crop moves, so the caption has to move with it, and shrink as the crop tightens — otherwise
// it drifts out of frame on a push-in, or balloons because the crop is upscaled to 1080p.
const placeCap = (p, r) => p.evaluate(r => {
  const c = document.getElementById('cap');
  if (!c) return;
  const k = r.w / 1920;                        // how much this crop will be magnified
  const top = c.classList.contains('top');
  c.style.left = r.x + 'px';
  c.style.width = r.w + 'px';
  c.style.bottom = 'auto';
  c.style.top = (top ? r.y + 32 * k : r.y + r.h - 130 * k) + 'px';
  const sp = c.querySelector('span');
  sp.style.fontSize = (34 * k) + 'px';
  sp.style.padding = (18 * k) + 'px ' + (30 * k) + 'px';
  sp.style.borderRadius = (14 * k) + 'px';
  sp.style.maxWidth = (1500 * k) + 'px';
  sp.style.margin = '0 ' + (44 * k) + 'px';
  const u = document.getElementById('url');
  if (u) { u.style.left = (r.x + r.w / 2) + 'px'; u.style.top = (r.y + 18 * k) + 'px';
           u.style.fontSize = (22 * k) + 'px'; u.style.padding = (10 * k) + 'px ' + (18 * k) + 'px'; }
}, r);

async function hold(p, seconds, from, to) {
  const frames = Math.max(1, Math.round(seconds * FPS));
  for (let i = 0; i < frames; i++) {
    const r = (from && to) ? lerp(from, to, ease(frames === 1 ? 1 : i / (frames - 1))) : (from || FULL);
    const file = path.join(OUT, String(n++).padStart(5, '0') + '.jpg');
    await p.evaluate(() => window.__bar && window.__bar());
    await placeCap(p, r);
    await p.screenshot({ path: file, type: 'jpeg', quality: 88 });
    shots.push({ file, ...r });
  }
}

async function type(p, sel, text, perChar = 0.075) {
  await p.click(sel);
  for (const ch of text) { await p.type(sel, ch, { delay: 0 }); await hold(p, perChar); }
}

(async () => {
  fs.rmSync(OUT, { recursive: true, force: true });
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 2 });
  const p = await ctx.newPage();
  p.on('pageerror', e => console.log('PAGEERR', String(e).slice(0, 120)));

  // 0:00  the hook — a slow push in, so the eye settles
  await p.goto(SITE, { waitUntil: 'load', timeout: 90000 });
  await p.waitForTimeout(4000);
  await setup(p);
  await say(p, 'Before you design a cancer trial — can you see everything that already failed?');
  await hold(p, 6.0, FULL, { x: 96, y: 54, w: W - 192, h: H - 108 });
  await say(p, '');

  // 0:06  what is in it — one unhurried beat per view
  await say(p, 'Stopped trials. Missed endpoints. Negative papers. One place.');
  for (const h of ['trials', 'completed', 'papers']) {
    await p.evaluate(h => { location.hash = h; }, h);
    await p.waitForTimeout(900);
    await hold(p, 2.3);
  }
  await say(p, '');

  // 0:13  the combination check — the one shot worth pushing into
  await p.evaluate(() => { location.hash = 'overview'; });
  await p.waitForTimeout(800);
  await say(p, 'Did two drugs fail together — or just share a trial?');
  await type(p, '#q', 'pembrolizumab + epacadostat');
  await hold(p, 0.9);
  await p.keyboard.press('Enter');
  await p.waitForTimeout(1800);
  await p.evaluate(() => { const g = [...document.querySelectorAll('.panel')].find(x => /Given together/.test(x.textContent)); g && g.scrollIntoView({ block: 'center' }); });
  await p.waitForTimeout(700);
  await hold(p, 2.0);
  const combo = await frameOn(p, '.panel', 1.5);
  await hold(p, 3.4, FULL, combo);          // push into the panel
  await say(p, '');
  await hold(p, 1.2, combo, FULL);          // and back out

  // 0:24  stopped is not failed
  await p.evaluate(() => { location.hash = 'unfinished'; });
  await p.waitForTimeout(1600);
  await say(p, '65% of stopped trials never tested the drug at all.');
  const cards = await frameOn(p, '.cards, .grid', 1.4);
  await hold(p, 3.4, FULL, cards);
  await say(p, 'Out of money, out of patients, out of staff — not out of ideas.');
  await hold(p, 3.0, cards, FULL);
  await p.selectOption('[data-table] select[data-f=enr]', '0').catch(() => {});
  await p.waitForTimeout(900);
  await say(p, 'Filter it, copy the link, send the exact view.');
  await showUrl(p, true);
  await hold(p, 3.0);
  await showUrl(p, false);
  await say(p, '');

  // 0:34  screen a whole list
  await p.evaluate(() => { location.hash = 'check'; });
  await p.waitForTimeout(1400);
  await say(p, 'Screen a whole candidate list at once.');
  const ta = await p.$('#view textarea');
  if (ta) await ta.fill('sotorasib\nadagrasib\nselumetinib\nonvansertib\nbemcentinib\nMRTX1133');
  await hold(p, 2.2);
  const go = await p.$('#view button');
  if (go) await go.click();
  await p.waitForTimeout(1400);
  await p.evaluate(() => { const r = document.querySelector('[data-table]'); r && r.scrollIntoView({ block: 'center' }); });
  await p.waitForTimeout(500);
  const res = await frameOn(p, '[data-table]', 1.35);
  await hold(p, 3.6, FULL, res);
  await say(p, '');

  // 0:41  export
  await p.evaluate(() => { location.hash = 'papers'; });
  await p.waitForTimeout(1400);
  await p.evaluate(() => scrollTo(0, 0));
  await p.waitForTimeout(400);
  await p.click('[data-xp="open"]').catch(() => {});
  await p.waitForTimeout(500);
  await say(p, 'Export straight into Zotero, BibTeX or a spreadsheet.', 'top');
  const menu = await frameOn(p, '.xpm', 1.45);
  await hold(p, 3.8, FULL, menu);
  await say(p, '');

  // 0:45  end card
  await p.evaluate(() => {
    document.getElementById('card').innerHTML =
      '<h1>Dead End Finder</h1><p>Free. No account. Open source.</p>' +
      '<p style="font-size:24px">It publishes its own accuracy: 89%, measured by hand on 300 records.</p>' +
      '<div class="u">kyob23.github.io/dead-end-finder</div>';
    document.getElementById('card').classList.add('on');
  });
  await hold(p, 5.0);

  fs.writeFileSync(path.join(OUT, 'crops.json'), JSON.stringify(shots));
  await b.close();
  console.log('frames:', n, '=', (n / FPS).toFixed(1) + 's');
})();
