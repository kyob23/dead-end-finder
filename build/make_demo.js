// A calm walkthrough of the live site, driven by a visible cursor.
//
// Everything that moves is eased and nothing cuts: the cursor travels to a target before it
// clicks, scrolling is animated rather than jumped, and the page is allowed to settle before the
// next move starts. Captured at 2x so the gentle push-ins are crops of a 3840x2160 render.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const SITE = process.env.SITE || 'https://kyob23.github.io/dead-end-finder/';
const OUT = '/home/claude/dead-end-finder/build/dframes';
const W = 1920, H = 1080, FPS = 25;
let n = 0;
const shots = [];
let cur = { x: 960, y: 620 };          // where the cursor is now, in CSS pixels

const CSS = `
#cur { position:fixed; left:0; top:0; z-index:100001; pointer-events:none; width:30px; height:30px;
       margin:-2px 0 0 -2px; opacity:0; transition:opacity .6s ease;
       filter:drop-shadow(0 3px 6px rgba(0,0,0,.45)); }
#cur.on { opacity:1; }
#ring { position:fixed; left:0; top:0; z-index:100000; pointer-events:none; width:16px; height:16px;
        margin:-8px 0 0 -8px; border-radius:50%; background:rgba(40,110,240,.35);
        border:2px solid rgba(40,110,240,.75); opacity:0; transform:scale(.4); }
#cap { position:fixed; left:0; width:100%; bottom:60px; z-index:99999; display:flex; justify-content:center;
       pointer-events:none; opacity:0; transition:opacity .85s ease; }
#cap span { max-width:1440px; padding:17px 30px; border-radius:13px; background:rgba(14,16,20,.92);
       color:#fff; font:600 33px/1.3 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
       text-align:center; letter-spacing:-.01em; box-shadow:0 12px 44px rgba(0,0,0,.34); }
#cap.on { opacity:1; }
#card { position:fixed; inset:0; z-index:100002; background:#0d0f13; color:#fff; display:flex;
        flex-direction:column; align-items:center; justify-content:center; gap:20px; opacity:0;
        pointer-events:none; transition:opacity .9s ease;
        font-family:ui-sans-serif,system-ui,-apple-system,sans-serif; }
#card.on { opacity:1; }
#card h1 { margin:0; font-size:64px; letter-spacing:-.02em; }
#card p { margin:0; font-size:29px; color:#aab2c0; }
#card .u { font:500 27px/1 ui-monospace,monospace; color:#7fd1b9; margin-top:8px; }
html { scroll-behavior:auto !important; }
`;

const ARROW = `<svg viewBox="0 0 24 24" width="30" height="30" xmlns="http://www.w3.org/2000/svg">
<path d="M5.5 2.2 L5.5 20.4 L10.2 15.8 L13.1 22.2 L16.4 20.7 L13.5 14.4 L19.8 14.1 Z"
 fill="#fff" stroke="#14161a" stroke-width="1.4" stroke-linejoin="round"/></svg>`;

async function setup(p) {
  await p.addStyleTag({ content: CSS });
  await p.evaluate(([arrow, c]) => {
    const mk = (id, html) => { const d = document.createElement('div'); d.id = id;
                               if (html) d.innerHTML = html; document.body.appendChild(d); return d; };
    mk('ring'); const cu = mk('cur', arrow); mk('cap', '<span></span>'); mk('card');
    cu.style.transform = `translate(${c.x}px, ${c.y}px)`;
    document.getElementById('ring').style.transform = `translate(${c.x}px, ${c.y}px) scale(.4)`;
  }, [ARROW, cur]);
}

const ease = t => t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
const lerp = (a, b, t) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t,
                             w: a.w + (b.w - a.w) * t, h: a.h + (b.h - a.h) * t });
const FULL = { x: 0, y: 0, w: W, h: H };

const setCur = (p, x, y) => p.evaluate(([x, y]) => {
  const c = document.getElementById('cur'); if (c) c.style.transform = `translate(${x}px, ${y}px)`;
}, [x, y]);

const showCur = (p, on) => p.evaluate(on => document.getElementById('cur').classList.toggle('on', on), on);
const say = (p, t, where) => p.evaluate(([t, where]) => {
  const c = document.getElementById('cap');
  c.querySelector('span').textContent = t || '';
  c.classList.toggle('on', !!t);
  c.dataset.at = where || 'bottom';
}, [t, where || '']);

// captions and the cursor both live in page coordinates, so a crop must carry them with it
const placeCap = (p, r) => p.evaluate(r => {
  const k = r.w / 1920, c = document.getElementById('cap');
  c.style.left = r.x + 'px'; c.style.width = r.w + 'px';
  c.style.bottom = 'auto';
  c.style.top = (c.dataset.at === 'top' ? r.y + 30 * k : r.y + r.h - 128 * k) + 'px';
  const sp = c.querySelector('span');
  sp.style.fontSize = (33 * k) + 'px';
  sp.style.padding = (17 * k) + 'px ' + (30 * k) + 'px';
  sp.style.maxWidth = (1440 * k) + 'px';
  sp.style.borderRadius = (13 * k) + 'px';
}, r);

async function shoot(p, r) {
  const file = path.join(OUT, String(n++).padStart(5, '0') + '.jpg');
  await placeCap(p, r);
  await p.screenshot({ path: file, type: 'jpeg', quality: 88 });
  shots.push({ file, ...r });
}

async function hold(p, seconds, from, to) {
  const frames = Math.max(1, Math.round(seconds * FPS));
  for (let i = 0; i < frames; i++)
    await shoot(p, (from && to) ? lerp(from, to, ease(frames === 1 ? 1 : i / (frames - 1))) : (from || FULL));
}

// the cursor travels to a point and the frames are captured on the way: no teleporting
async function moveTo(p, x, y, seconds = 1.1, rect) {
  const frames = Math.max(1, Math.round(seconds * FPS));
  const from = { ...cur };
  for (let i = 1; i <= frames; i++) {
    const t = ease(i / frames);
    const nx = from.x + (x - from.x) * t, ny = from.y + (y - from.y) * t;
    await setCur(p, nx, ny);
    await shoot(p, rect || FULL);
  }
  cur = { x, y };
}

async function centerOf(p, sel) {
  const r = await p.evaluate(sel => {
    const el = document.querySelector(sel); if (!el) return null;
    const b = el.getBoundingClientRect();
    return { x: b.left + b.width / 2, y: b.top + b.height / 2 };
  }, sel);
  if (!r) throw new Error('no element for ' + sel);
  return r;
}

// a click the viewer can see happen: the ring pulses where the cursor is, then the real click fires
async function clickAt(p, sel, { travel = 1.1, settle = 0.9, rect } = {}) {
  const c = await centerOf(p, sel);
  await moveTo(p, c.x, c.y, travel, rect);
  await hold(p, 0.35, rect);
  await p.evaluate(([x, y]) => {
    const r = document.getElementById('ring');
    r.style.transition = 'none'; r.style.opacity = '1';
    r.style.transform = `translate(${x}px, ${y}px) scale(.4)`;
    void r.offsetWidth;
    r.style.transition = 'transform .45s ease-out, opacity .45s ease-out';
    r.style.opacity = '0'; r.style.transform = `translate(${x}px, ${y}px) scale(2.6)`;
  }, [c.x, c.y]);
  await hold(p, 0.5, rect);
  await p.click(sel, { timeout: 15000 });
  if (settle) await hold(p, settle, rect);
}

// scrolling is animated frame by frame, because a jump is the thing that makes these look cheap
async function glideTo(p, sel, seconds = 1.6, block = 0.42) {
  const target = await p.evaluate(([sel, block]) => {
    const el = document.querySelector(sel); if (!el) return null;
    const b = el.getBoundingClientRect();
    const want = scrollY + b.top - innerHeight * block;
    return Math.max(0, Math.min(document.body.scrollHeight - innerHeight, want));
  }, [sel, block]);
  if (target == null) return;
  const from = await p.evaluate(() => scrollY);
  const frames = Math.max(1, Math.round(seconds * FPS));
  for (let i = 1; i <= frames; i++) {
    await p.evaluate(y => scrollTo(0, y), from + (target - from) * ease(i / frames));
    await shoot(p, FULL);
  }
}

async function typeIn(p, sel, text) {
  for (const ch of text) {
    await p.type(sel, ch, { delay: 0 });
    await hold(p, 0.055 + Math.random() * 0.055);     // uneven, the way a person types
  }
}

// a gentle framing: never tighter than 1.25x, so the motion is a drift rather than a lurch
async function easyFrame(p, sel, zoom = 1.18) {
  const c = await centerOf(p, sel).catch(() => null);
  if (!c) return FULL;
  const w = W / zoom, h = w * H / W;
  return { x: Math.max(0, Math.min(W - w, c.x - w / 2)),
           y: Math.max(0, Math.min(H - h, c.y - h / 2)), w, h };
}

(async () => {
  fs.rmSync(OUT, { recursive: true, force: true });
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 2 });
  const p = await ctx.newPage();
  p.on('pageerror', e => console.log('PAGEERR', String(e).slice(0, 120)));

  await p.goto(SITE, { waitUntil: 'load', timeout: 90000 });
  await p.waitForTimeout(4500);
  await setup(p);

  // 1. settle, then the cursor arrives
  await say(p, 'Everything that has already failed in cancer research, in one place.');
  await hold(p, 2.4);
  await showCur(p, true);
  await hold(p, 1.0);
  await say(p, '');
  await hold(p, 0.7);

  // 2. ask about a combination
  await clickAt(p, '#q', { travel: 1.3, settle: 0.6 });
  await typeIn(p, '#q', 'pembrolizumab + epacadostat');
  await hold(p, 0.9);
  await p.keyboard.press('Enter');
  await hold(p, 1.4);
  await moveTo(p, 1150, 560, 1.3);        // hand comes off the keyboard, back into the page
  await hold(p, 0.5);

  await say(p, 'Did these two fail together — or just share a trial?');
  await glideTo(p, '.panel', 1.9);
  await hold(p, 2.6);
  const combo = await easyFrame(p, '.panel', 1.22);
  await hold(p, 3.6, FULL, combo);
  await hold(p, 1.6, combo, combo);
  await say(p, '');
  await hold(p, 1.4, combo, FULL);

  // 3. stopped is not failed
  await p.evaluate(() => scrollTo(0, 0));
  await hold(p, 0.6);
  await clickAt(p, '.nav a[data-nav=unfinished]', { travel: 1.4, settle: 1.6 });
  await say(p, '9,810 trials stopped for reasons that had nothing to do with the drug.');
  await hold(p, 3.4);
  await say(p, 'Out of money, out of patients, out of staff — not out of ideas.');
  await hold(p, 3.4);
  await say(p, '');
  await hold(p, 0.8);

  // 4. screen a list
  await clickAt(p, '.nav a[data-nav=check]', { travel: 1.4, settle: 1.4 });
  await say(p, 'Screen a whole candidate list at once.');
  await clickAt(p, '#view textarea', { travel: 1.1, settle: 0.5 });
  await typeIn(p, '#view textarea', 'sotorasib\nadagrasib\nselumetinib\nonvansertib');
  await hold(p, 1.0);
  await clickAt(p, '#view button', { travel: 1.0, settle: 1.8 });
  await glideTo(p, '.kpis', 1.7, 0.28);        // the verdict row, not the raw table
  await hold(p, 3.2);
  await say(p, '');
  await hold(p, 0.8);

  // 5. take it away
  await p.evaluate(() => scrollTo(0, 0));
  await hold(p, 0.6);
  await clickAt(p, '.nav a[data-nav=papers]', { travel: 1.4, settle: 1.5 });
  await say(p, 'Then take it with you.', 'top');
  await clickAt(p, '[data-xp="open"]', { travel: 1.5, settle: 0.9 });
  const menu = await easyFrame(p, '.xpm', 1.25);
  const ai = await centerOf(p, '[data-xp="ai"]');
  await moveTo(p, ai.x, ai.y, 1.2);           // rest on Copy for AI rather than clicking it
  await hold(p, 1.0);
  await hold(p, 2.6, FULL, menu);
  await hold(p, 2.2, menu, menu);
  await say(p, '');
  await hold(p, 1.2, menu, FULL);

  // 6. end card
  await showCur(p, false);
  await p.evaluate(() => {
    document.getElementById('card').innerHTML =
      '<h1>Dead End Finder</h1><p>Free. No account. Open source.</p>' +
      '<p style="font-size:24px">16,095 records · 7,132 drugs · accuracy published: 89%</p>' +
      '<div class="u">kyob23.github.io/dead-end-finder</div>';
    document.getElementById('card').classList.add('on');
  });
  await hold(p, 5.2);

  fs.writeFileSync(path.join(OUT, 'crops.json'), JSON.stringify(shots));
  await b.close();
  console.log('frames:', n, '=', (n / FPS).toFixed(1) + 's');
})();
