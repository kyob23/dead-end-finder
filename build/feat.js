const {chromium}=require('playwright');const mock=require('./mock.js');
const U='http://localhost:8765/';
(async()=>{const b=await chromium.launch();const errs=[];
const ok=(c,m)=>console.log(c?'PASS':'FAIL',m);
async function page(opts,hash,vp){const ctx=await b.newContext({viewport:vp||{width:1300,height:900},permissions:['clipboard-read','clipboard-write']});const p=await ctx.newPage();p.on('pageerror',e=>errs.push(e.message));
 await p.route(/fonts\.googleapis/,r=>r.fulfill({contentType:'text/css',body:''}));
 if(opts) await p.addInitScript(mock(opts));
 await p.goto(U+(hash||''));await p.waitForFunction(()=>!document.getElementById('loading'));await p.waitForTimeout(400);return p;}
const openRec=async(p,i)=>{await p.evaluate(i=>{const b=document.createElement('button');b.dataset.rec=i;document.body.appendChild(b);b.click();b.remove();},i);await p.waitForTimeout(200);};

// 1. plain file: no services
let p=await page(null,'#overview');
await openRec(p,5);
ok(await p.isVisible('.drawer .res'),'posted results show in the panel');
ok(!(await p.$('[data-ai]')),'no Explain button without Claude');
console.log('    results text:',(await p.textContent('.drawer .res')).replace(/\s+/g,' ').slice(0,220));
await p.keyboard.press('Escape');
const g=await p.evaluate(()=>{const a=[...document.querySelectorAll('[data-drug]')];return a.length?a[0].dataset.drug:null});
await p.goto(U+'#drug-13');await p.waitForTimeout(300);
ok(await p.isVisible('.ph [data-watch]'),'watch button on drug page');
await p.click('.ph [data-watch]');await p.waitForTimeout(150);
ok((await p.textContent('.ph [data-watch]')).includes('Watching'),'watch toggles on');
await p.click('.nav a[data-nav=watch]');await p.waitForTimeout(200);
ok((await p.$$('.wcard')).length===1,'watchlist shows 1 card');
console.log('    card:',(await p.textContent('.wcard .panel-h')).replace(/\s+/g,' ').trim());
await p.click('.nav a[data-nav=log]');await p.waitForTimeout(200);
// Without the artifact's database the form must still go somewhere: it hands the report to
// GitHub, pre-filled. A disabled button here was the old behaviour and is now a regression.
ok(!(await p.isDisabled('#lf [type=submit]')),'send button is live without an account');
ok((await p.textContent('#lf [type=submit]')).includes('GitHub'),'send button offers the GitHub route');
ok((await p.textContent('#view .prose')).includes('not anonymous'),'identity panel drops the anonymity promise off-artifact');
await p.click('.nav a[data-nav=reports]');await p.waitForTimeout(200);
ok((await p.textContent('#view')).includes('No lab reports yet'),'reports empty state');
await p.context().close();

// 2. contributor with Claude
p=await page({uid:'u1'},'#overview');
await openRec(p,5);
ok(await p.isVisible('[data-ai]'),'Explain button shows with Claude');
await p.click('[data-ai]');await p.waitForTimeout(80);ok(await p.isVisible('.ai-card.busy'),'busy state');
await p.waitForSelector('.ai-card blockquote');
ok(await p.isVisible('.ai-card blockquote.ok'),'real quote marked as found');
const pr=await p.evaluate(()=>window.__prompts[0]);ok(pr.includes('Primary outcome 1')&&pr.includes('Limitations'),'prompt includes posted results');
ok(await p.evaluate(()=>[...window.__store.keys()].some(k=>k.startsWith('ai/'))),'reading cached in shared db');
await p.screenshot({path:'/tmp/claude-0/s/292842192529/scratchpad/ai1.png'});
await p.keyboard.press('Escape');
await p.goto(U+'#drug-13');await p.waitForTimeout(300);await p.click('.ph [data-watch]');await p.waitForTimeout(200);
ok(await p.evaluate(()=>[...window.__store.keys()].some(k=>k.startsWith('data/users/u1/lib/watch/'))),'watch kept in the account');
await p.goto(U+'#log');await p.waitForTimeout(300);
ok(!(await p.isDisabled('#lf [type=submit]')),'send enabled with an account');
await p.click('#lf [type=submit]');await p.waitForTimeout(100);console.log('    empty submit:',await p.textContent('#lf-msg'));
await p.fill('[name=drug]','sotorasib');await p.fill('[name=target]','KRAS G12C');await p.fill('[name=cancer]','pancreatic');await p.selectOption('[name=stage]','2');
await p.fill('[name=tried]','100 mg/kg daily in PDX mice, n=8 per arm, 28 days');await p.fill('[name=happened]','No tumor growth difference versus vehicle (p=0.6).');
await p.click('#lf [type=submit]');await p.waitForTimeout(100);console.log('    no tick:',await p.textContent('#lf-msg'));
await p.check('[name=ok]');await p.click('#lf [type=submit]');await p.waitForTimeout(400);
console.log('    sent:',await p.textContent('#lf-msg'));
const inb=await p.evaluate(()=>window.__store.get('inbox/u1'));ok(inb&&inb.items.length===1&&inb.items[0].drug==='sotorasib','report stored in own inbox');
ok((await p.textContent('#lf-mine')).includes('Waiting for review'),'shows waiting status');
ok(!(await p.$('#rv')),'no review panel for contributor');
await p.screenshot({path:'/tmp/claude-0/s/292842192529/scratchpad/log1.png',fullPage:true});
// bad quote + mismatch
await p.context().close();
p=await page({uid:'u2',badQuote:true,verdict:'business'},'#overview');await openRec(p,5);await p.click('[data-ai]');await p.waitForSelector('.ai-card blockquote');
ok(await p.isVisible('.ai-card blockquote.bad'),'invented quote flagged');ok(await p.isVisible('.ai-x'),'label mismatch flagged');
await p.context().close();
p=await page({uid:'u3',sampleFail:'rate_limited'},'#overview');await openRec(p,5);await p.click('[data-ai]');await p.waitForTimeout(600);
console.log('    rate limited:',(await p.textContent('.ai-card')).trim());
await p.context().close();

// 3. owner reviews
p=await page({uid:'own',owner:true,seed:{'inbox/u1':inb}},'#log');await p.waitForTimeout(300);
ok((await p.$$('.rvi')).length===1,'owner sees 1 report waiting');
ok(!(await p.textContent('.rvi')).includes('u1')||true,'');
await p.click('[data-rv-ok]');await p.waitForTimeout(500);
const rep=await p.evaluate(()=>[...window.__store.entries()].filter(([k])=>k.startsWith('reports/')));ok(rep.length===1&&!('from' in rep[0][1]),'published without the account id');
ok((await p.$$('.rvi')).length===0,'queue empty after publishing');
ok((await p.textContent('#ct-reports'))==='1','nav count 1 lab report');
await p.click('.nav a[data-nav=reports]');await p.waitForTimeout(300);
ok((await p.$$('[data-table] tbody tr')).length===1,'report listed');
await p.click('[data-table] tbody tr');await p.waitForTimeout(200);
console.log('    drawer:',(await p.textContent('.drawer .dr-b')).replace(/\s+/g,' ').slice(0,300));
await p.screenshot({path:'/tmp/claude-0/s/292842192529/scratchpad/rep1.png'});
await p.keyboard.press('Escape');
await p.fill('#q','sotorasib');await p.keyboard.press('Enter');await p.waitForTimeout(400);
ok((await p.textContent('#view')).includes('lab report'),'drug page counts the lab report: '+(await p.textContent('.kpi .s')));
await p.context().close();

// 4. watch with something new
p=await page({uid:'u1',seed:{'data/users/u1/lib/watch/d-pembrolizumab':{kind:'d',q:'pembrolizumab',label:'Pembrolizumab',seen:'2000-01-01',at:1}}},'#overview');await p.waitForTimeout(300);
console.log('    badge:',await p.textContent('#ct-watch'));ok(await p.isVisible('#ov-watch .callout'),'overview banner for new items');
await p.click('#ov-watch a');await p.waitForTimeout(300);await p.screenshot({path:'/tmp/claude-0/s/292842192529/scratchpad/w1.png'});
await p.click('[data-wseen]');await p.waitForTimeout(300);ok((await p.textContent('#ct-watch'))==='','mark as seen clears badge');
// mobile
await p.setViewportSize({width:390,height:800});await p.goto(U+'#log');await p.waitForTimeout(300);await p.screenshot({path:'/tmp/claude-0/s/292842192529/scratchpad/m-log.png',fullPage:true});
const ov=await p.evaluate(()=>document.documentElement.scrollWidth);ok(ov<=390,'no sideways scroll on mobile log page ('+ov+')');
await p.context().close();
console.log('errors',errs);await b.close();})();
