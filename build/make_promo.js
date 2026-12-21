// A 40-second screen recording of the live site. Every number on screen is read from the real
// page: nothing here is a mock-up, which is the point for a tool whose credibility rests on
// being accurate about itself. Captions are burned in because LinkedIn plays on mute.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const SITE = process.env.SITE || 'https://kyob23.github.io/dead-end-finder/';
const OUT = '/home/claude/dead-end-finder/build/frames';
const FPS = 25;
let n = 0;

const CSS = `
#cap { position:fixed; left:0; right:0; bottom:54px; z-index:99999; display:flex; justify-content:center;
       pointer-events:none; opacity:0; transition:opacity .35s ease; }
#cap span { max-width:1500px; margin:0 44px; padding:18px 30px; border-radius:14px;
       background:rgba(16,18,22,.93); color:#fff; font:600 34px/1.3 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
       text-align:center; letter-spacing:-.01em; box-shadow:0 10px 40px rgba(0,0,0,.35); }
#cap.on { opacity:1; }
#cap.top { bottom:auto; top:86px; }   /* for scenes whose UI lives at the foot of the page */
#url { position:fixed; left:50%; transform:translateX(-50%); top:18px; z-index:99998; opacity:0;
       transition:opacity .3s ease; background:rgba(16,18,22,.94); color:#9fe3c9; border-radius:10px;
       padding:10px 18px; font:600 22px/1 ui-monospace,monospace; pointer-events:none; }
#url.on { opacity:1; }
#card { position:fixed; inset:0; z-index:100000; background:#0d0f13; color:#fff; display:flex;
        flex-direction:column; align-items:center; justify-content:center; gap:18px; opacity:0;
        pointer-events:none;   /* invisible is not the same as out of the way */
        transition:opacity .4s ease; font-family:ui-sans-serif,system-ui,-apple-system,sans-serif; }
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

async function hold(p, seconds) {
  const frames = Math.round(seconds * FPS);
  for (let i = 0; i < frames; i++) {
    await p.evaluate(() => window.__bar && window.__bar());
    await p.screenshot({ path: path.join(OUT, String(n++).padStart(5, '0') + '.jpg'), type: 'jpeg', quality: 92 });
  }
}

async function type(p, sel, text, perChar = 0.055) {
  await p.click(sel);
  for (const ch of text) {
    await p.type(sel, ch, { delay: 0 });
    await hold(p, perChar);
  }
}

(async () => {
  fs.rmSync(OUT, { recursive: true, force: true });
  fs.mkdirSync(OUT, { recursive: true });
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  p.on('pageerror', e => console.log('PAGEERR', String(e).slice(0, 120)));

  // 0:00-0:05  the hook, on the overview
  await p.goto(SITE, { waitUntil: 'load', timeout: 90000 });
  await p.waitForTimeout(3500);
  await setup(p);
  await say(p, 'Before you design a cancer trial — can you see everything that already failed?');
  await hold(p, 4.6);

  // 0:05-0:12  what is in it
  await say(p, 'Stopped trials. Missed endpoints. Negative papers. One place.');
  for (const h of ['trials', 'completed', 'papers']) {
    await p.evaluate(h => { location.hash = h; }, h);
    await p.waitForTimeout(700);
    await hold(p, 1.5);
  }
  await say(p, '');

  // 0:12-0:21  the combination check
  await p.evaluate(() => { location.hash = 'overview'; });
  await p.waitForTimeout(600);
  await say(p, 'Did two drugs fail together — or just share a trial?');
  await type(p, '#q', 'pembrolizumab + epacadostat');
  await hold(p, 0.6);
  await p.keyboard.press('Enter');
  await p.waitForTimeout(1400);
  await p.evaluate(() => { const g = [...document.querySelectorAll('.panel')].find(x => /Given together/.test(x.textContent)); g && g.scrollIntoView({ block: 'center' }); });
  await hold(p, 3.4);
  await say(p, '');

  // 0:21-0:28  stopped is not failed
  await p.evaluate(() => { location.hash = 'unfinished'; });
  await p.waitForTimeout(1300);
  await say(p, '65% of stopped trials never tested the drug at all.');
  await hold(p, 2.2);
  await p.selectOption('[data-table] select[data-f=enr]', '0').catch(() => {});
  await p.waitForTimeout(700);
  await say(p, 'Out of money, out of patients, out of staff — not out of ideas.');
  await hold(p, 2.6);
  await say(p, 'Filter it, copy the link, send the exact view.');
  await showUrl(p, true);
  await hold(p, 2.4);
  await showUrl(p, false);
  await say(p, '');

  // 0:28-0:36  batch screen and export
  await p.evaluate(() => { location.hash = 'check'; });
  await p.waitForTimeout(1200);
  await say(p, 'Screen a whole candidate list at once.');
  const ta = await p.$('#view textarea');
  if (ta) { await ta.fill('sotorasib\nadagrasib\nselumetinib\nonvansertib\nbemcentinib\nMRTX1133'); }
  await hold(p, 1.6);
  const go = await p.$('#view button');
  if (go) await go.click();
  await p.waitForTimeout(1200);
  await p.evaluate(() => { const r = document.querySelector('[data-table]'); r && r.scrollIntoView({ block: 'center' }); });
  await p.waitForTimeout(400);
  await hold(p, 2.2);
  await p.evaluate(() => { location.hash = 'papers'; });
  await p.waitForTimeout(1200);
  await p.evaluate(() => scrollTo(0, 0));          // the menu must open in view, not under the caption
  await p.waitForTimeout(300);
  await p.click('[data-xp="open"]').catch(() => {});
  await p.waitForTimeout(400);
  await say(p, 'Export straight into Zotero, BibTeX or a spreadsheet.', 'top');
  await hold(p, 2.6);
  await say(p, '');

  // 0:36-0:40  end card
  await p.evaluate(() => {
    document.getElementById('card').innerHTML =
      '<h1>Dead End Finder</h1><p>Free. No account. Open source.</p>' +
      '<p style="font-size:24px">It publishes its own accuracy: 89%, measured by hand on 300 records.</p>' +
      '<div class="u">kyob23.github.io/dead-end-finder</div>';
    document.getElementById('card').classList.add('on');
  });
  await hold(p, 4.2);

  await b.close();
  console.log('frames:', n, '=', (n / FPS).toFixed(1) + 's');
})();
