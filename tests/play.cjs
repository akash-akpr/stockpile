// Plays Stockpile end to end in headless Chrome and checks scoring, name
// matching, the end screen and layout (no sideways scroll on phones; the play
// screen fits phones upright, on their side and with the keyboard up, tablets and laptops). Prints one PASS/FAIL/WARN line per check
// and a final "FAILS n of m" line; exits 1 if anything failed.
//
// The public page (index.html) carries no answers: it fetches each run's rounds from /api/day/ and
// /api/vault/. Here every browser context answers those with the real Worker code
// (worker/src/puzzle.js) over dist/keys/, and answer data is read from dev.html (the full key).
//
// Usage, from the repo root after `make`:
//   python3 -m http.server 8791 -d dist &
//   NODE_PATH=/tmp/pw/node_modules node tests/play.cjs [url]
// Playwright must be installed outside the repo (e.g. npm i playwright in /tmp/pw).
// Set CHROME=/path/to/chrome to use an installed Chrome instead of Playwright's;
// on a Mac it uses /Applications/Google Chrome.app by default.
// Screenshots go to $SHOTS (default /tmp/shots), never the repo.
let chromium;try{({chromium}=require('playwright'))}catch(e){({chromium}=require('playwright-core'))}
const fs=require('fs'),path=require('path');
const DIST=path.resolve(__dirname,'../dist');
const URL=process.argv[2]||'http://127.0.0.1:8791/';
const MAC='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const CH=process.env.CHROME||(process.platform==='darwin'&&fs.existsSync(MAC)?MAC:undefined);
const SHOTS=process.env.SHOTS||'/tmp/shots';fs.mkdirSync(SHOTS,{recursive:true});
const res=[];
const ok=(n,c,d='')=>{res.push([c?'PASS':'FAIL',n,d]);if(!c)console.log('FAIL',n,d)};
const warn=(n,c,d='')=>{res.push([c?'PASS':'WARN',n,d]);if(!c)console.log('WARN',n,d)};
const money=s=>Number(String(s).replace('−','-').replace(/[$,+\s]/g,''));
const pay=it=>Math.max(-2500,Math.round(2500*it.r*it.l));
const strip=s=>s.toLowerCase().replace(/[^a-z0-9]/g,'');
const lev=(a,b)=>{const d=Array.from({length:b.length+1},(_,j)=>j);for(let i=1;i<=a.length;i++){let p=d[0];d[0]=i;for(let j=1;j<=b.length;j++){const t=d[j];d[j]=Math.min(d[j]+1,d[j-1]+1,p+(a[i-1]===b[j-1]?0:1));p=t}}return d[b.length]};
// A name from another round that the matcher could fairly take for one of this round's (a typo or prefix away), so not a cross-round leak.
const near=(o,items)=>{const x=strip(o);return items.some(it=>[it.n,...it.a].map(strip).some(k=>k.startsWith(x)||x.startsWith(k)||(x.length>=5&&lev(x,k)<=2)))};
// Today's daily set (category indexes into RAW, in play order), read straight from the frozen
// schedule the page ships (DATA.schedule, written by scripts/schedule.py), not a copy of its logic.
const daySet=dayArg=>{const d=new Date(),day=dayArg||d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
 const at=new Map(RAW.map((p,k)=>[p.id,k]));return {day,set:(DATA.schedule[day]||[]).map(id=>at.get(id))}};
// A Vault run's categories, mirroring vaultSet() in src/index.html: 5 drawn at random from seed among
// categories with 8+ answers priced in period k, at most one per `group`.
const vaultMirror=(k,seed)=>{const rng=a=>()=>{a|=0;a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
 const g=rng(seed),grp=n=>RAW[n].group||'',ok=n=>RAW[n].items.filter(it=>it[3][k]).length>=8;
 let pool=RAW.map((_,n)=>n).filter(ok);const set=[];
 while(set.length<5&&pool.length){const n=pool[Math.floor(g()*pool.length)],gn=grp(n);set.push(n);pool=pool.filter(x=>x!==n&&!(gn&&grp(x)===gn))}
 if(set.length<5)set.push(...RAW.map((_,n)=>n).filter(n=>!set.includes(n)&&ok(n)).slice(0,5-set.length));
 return set};

(async()=>{
 const b=await chromium.launch(CH?{executablePath:CH,headless:true}:{headless:true});
 // /api/day/ and /api/vault/ answered by the Worker's own code. SEED pins the next Vault deal; DOWN makes them fail.
 const puzzle=await import(path.resolve(__dirname,'../worker/src/puzzle.js'));
 const KEYS={get:async k=>{const f=path.join(DIST,k);if(!f.startsWith(DIST+path.sep)||!fs.existsSync(f))return null;const t=fs.readFileSync(f,'utf8');return {body:t,json:async()=>JSON.parse(t)}}};
 let SEED,DOWN=false,APICALLS=[],DAYDELAY=0,VAULTDELAY=0;
 const api=async r=>{APICALLS.push(r.request().url());if(DOWN)return r.fulfill({status:503,body:'down'});
  const wait=r.request().url().includes('/api/day/')?DAYDELAY:VAULTDELAY;if(wait)await new Promise(z=>setTimeout(z,wait));
  const out=await puzzle.handle(new Request(r.request().url()),{KEYS},Date.now(),SEED);r.fulfill({status:out.status,headers:Object.fromEntries(out.headers),body:await out.text()})};
 const newContext=b.newContext.bind(b);b.newContext=async o=>{const c=await newContext(o);await c.route(/\/api\/(day|vault)\//,api);return c};
 // The full answer key, for working out what the public page should show.
 const dev=await (await b.newContext()).newPage();await dev.goto(URL.replace(/[^/]*$/,'')+'dev.html');
 const ctx=await b.newContext({viewport:{width:1280,height:900},permissions:['clipboard-read','clipboard-write']});
 const errs=[],reqs=[];let evs=0;
 const page=await ctx.newPage();
 page.on('console',m=>{if(m.type()==='error'&&!/favicon\.ico$/.test(m.location().url||''))errs.push(m.text()+' '+(m.location().url||''))});
 page.on('pageerror',e=>errs.push(String(e)));
 page.on('request',r=>{if(r.url().includes('/api/event'))evs++;if(!r.url().startsWith(URL)&&!r.url().startsWith('data:'))reqs.push(r.url())});
 await page.clock.install();
 await page.goto(URL);
 const periods=await page.evaluate(()=>DATA.periods.map(p=>[p.id,p.button,p.label,p.mode]));
 const daily=periods.filter(p=>p[3]==='daily'),vault=periods.filter(p=>p[3]==='vault');
 ok('one daily period ("Last 12 months") and some Vault periods',daily.length===1&&daily[0][2]==='Last 12 months'&&vault.length>0,JSON.stringify(periods));
 // Every name, alias, ticker and no-stock brand in the pool, normalised like the page (from dev.html's devNorm).
 // A prefix or typo the test types must not be one of these: that is another company's exact name, so a miss.
 const POOL=await (async()=>{const c=await b.newContext(),p=await c.newPage();await p.goto(URL.replace(/[^/]*$/,'')+'dev.html');
  const k=await p.evaluate(()=>{const s=new Set();RAW.forEach(c=>{c.items.forEach(it=>{[it[1],...it[2]].forEach(n=>s.add(devNorm(n)));s.add(it[0].toLowerCase())});(c.no_stock||[]).forEach(n=>s.add(devNorm(n)))});return [...s]});
  await c.close();return new Set(k)})();
 // The share link, read from the page so the test can't drift from it.
 const GAME_URL=await page.evaluate('GAME_URL'),reURL=GAME_URL.replace(/[.*+?^${}()|[\]\\/]/g,'\\$&');
 ok(`share link is the live site (${GAME_URL})`,/^https:\/\/[^/]+\/$/.test(GAME_URL));
 const {day,set}=await dev.evaluate(`(${daySet})()`);
 ok(`intro shows today's date ${day}`,(await page.textContent('#stage')).includes(`Today's set · ${day}`));
 // Rotation over the next 120 days: page matches the mirror, 5 distinct categories a day,
// and (when the pool has room) no category again within 7 days. Over every scheduled day from today.
 const rot=await dev.evaluate(`(()=>{const ds=${daySet};const out=[];const t0=Date.UTC(...'${day}'.split('-').map((v,i)=>i==1?v-1:+v));
  for(let i=0;i<400;i++){const d=new Date(t0+i*864e5).toISOString().slice(0,10);if(!DATA.schedule[d])break;out.push([d,dailySet(d),ds(d).set])}return [out,RAW.length]})()`);
 const [days,poolN]=rot;
 ok(`schedule: at least 30 days ahead (${days.length} from today)`,days.length>=30);
 ok('rotation: page dailySet follows the schedule on every scheduled day',days.every(([,a,b])=>a.join()===b.join()),days.find(([,a,b])=>a.join()!==b.join())?.[0]||'');
 {const fb=await dev.evaluate(()=>{const s=dailySet('2099-01-01'),g=s.map(k=>RAW[k].group||'').filter(Boolean);return [s.length,new Set(s).size,g.length===new Set(g).size,dailySet('2099-01-01').join()===s.join()]});
  ok('schedule: a day past its end still gets 5 distinct categories, one per group, the same each time',fb[0]===5&&fb[1]===5&&fb[2]&&fb[3],JSON.stringify(fb))}
 ok('rotation: 5 distinct categories every day',days.every(([,a])=>new Set(a).size===Math.min(5,poolN)));
 const grp=await dev.evaluate(()=>RAW.map(p=>p.group||''));
 const gbad=days.filter(([d,a])=>d>='2026-12-18'&&a.some((k,i)=>grp[k]&&a.findIndex(x=>grp[x]===grp[k])!==i)).map(([d])=>d);
 ok('rotation: at most one category per group a day (from 2026-12-18)',!gbad.length,gbad.slice(0,5).join(', '));
 if(poolN>=40){const bad=[];days.forEach(([d,a],i)=>{for(let j=Math.max(0,i-7);j<i;j++)a.forEach(k=>{if(days[j][1].includes(k))bad.push(d+' '+RAW[k].id)})});
  ok('rotation: no category repeats within 7 days',!bad.length,bad.slice(0,5).join(', '));
  const seen=new Set(days.flatMap(x=>x[1]));ok(`rotation: every category plays in the scheduled days (${seen.size}/${poolN})`,seen.size===poolN)}
 ok('intro: Daily and Vault mode radios, Daily picked, no period picker',await page.locator('#modes button[role=radio]').count()===2&&await page.getAttribute('#modes button[data-k=daily]','aria-checked')==='true'&&await page.locator('#pers').count()===0);
 // The start screen's three short lines, and the How to play sheet behind the "i" beside the name.
 {ok('intro: three short rules',await page.locator('.intro .rules li').count()===3&&(await page.textContent('.intro .rules')).length<150);
  await page.click('#how');const t=(await page.textContent('#sheet')).replace(/\s+/g,' '),am=await page.$$eval('#sheet .row em',e=>e.map(x=>x.textContent));
  ok('how to play: example amounts',am.join()==='+$500,+$1,500,−$1,500',am.join());
  ok('how to play: loss limit, $0 rule, both modes',/most you can lose on one company is \$2,500/.test(t)&&/Hit \$0/.test(t)&&/Daily:/.test(t)&&/Vault:/.test(t),t);
  await page.keyboard.press('Escape');ok('how to play: Escape closes and focus returns to the button',await page.locator('#sheet').count()===0&&await page.evaluate(()=>document.activeElement.id)==='how')}
 // Vault draws: 5 distinct categories, at most one per group, each with 8+ answers in the period; seeds differ.
 {const v=await dev.evaluate(`(()=>{const vm=${vaultMirror};const out=[];for(const p of DATA.periods.filter(p=>p.mode==='vault'))for(let s=1;s<=60;s++)out.push([p.id,vm(p.id,s*2654435761>>>0)]);return out})()`);
  const grp=await dev.evaluate(()=>RAW.map(p=>p.group||'')),cnt=await dev.evaluate(()=>Object.fromEntries(DATA.periods.map(p=>[p.id,RAW.map(c=>c.items.filter(it=>it[3][p.id]).length)])));
  ok('vault: 5 distinct categories every draw',v.every(([,a])=>new Set(a).size===5));
  ok('vault: at most one category per group',v.every(([,a])=>a.every((k,i)=>!grp[k]||a.findIndex(x=>grp[x]===grp[k])===i)));
  ok('vault: every category has 8+ answers in its year',v.every(([p,a])=>a.every(k=>cnt[p][k]>=8)));
  ok('vault: draws vary',new Set(v.map(([p,a])=>p+a.join())).size>=v.length*0.9)}

 const todaySet=set;
 for(const [pid,btn,label,mode] of periods){
  await page.goto(URL);
  const V=mode==='vault';let set0=todaySet;
  if(V){
   await page.locator('#modes button[data-k=vault]').focus();await page.keyboard.press('Enter');
   ok(`${btn}: Vault picked after keyboard, period picker shown`,await page.getAttribute('#modes button[data-k=vault]','aria-checked')==='true'&&await page.locator('#pers button[role=radio]').count()===vault.length);
   await page.locator(`#pers button[data-k="${pid}"]`).focus();await page.keyboard.press('Enter');
   const sel=page.locator(`#pers button[data-k="${pid}"]`);
   ok(`${btn}: aria-checked after keyboard`,await sel.getAttribute('aria-checked')==='true'&&await page.locator('#pers button[aria-checked=true]').count()===1);
   warn(`${btn}: focus kept on selected period (keyboard users)`,await page.evaluate(()=>document.activeElement&&document.activeElement.dataset.k)===pid);
   // Pin the Worker's seed so the run's categories are known (the Worker deals Vault rounds).
   const r=([...pid].reduce((a,c)=>a*31+c.charCodeAt(0),7)%1000+1)/1001;
   SEED=Math.floor(r*4294967296);
   set0=await dev.evaluate(`(${vaultMirror})('${pid}',${SEED})`);
  }
  await page.click('#go');
  const set=set0;
  await page.waitForSelector('#q');SEED=undefined;
  const data=await dev.evaluate(([pid,set])=>set.map(k=>RAW[k]).map(p=>({q:p.q,L:(p.letter||'').toLowerCase(),items:p.items.filter(i=>i[3][pid]).map(i=>({t:i[0],n:i[1],a:i[2],r:i[3][pid][0],l:i[3][pid][1]}))})),[pid,set]);

  const exp=[];let bank=10000;
  for(let r=0;r<data.length;r++){
   const items=data[r].items;
   ok(`${btn} R${r+1} is ${V?'the drawn':"today's"} category`,(await page.textContent('h2')).trim().toLowerCase()===data[r].q.toLowerCase(),`${await page.textContent('h2')} vs ${data[r].q}`);
   const other=data.filter((_,k)=>k!==r).flatMap(d=>d.items.filter(o=>!items.some(x=>x.n===o.n||x.t===o.t||x.a.includes(o.n))&&!near(o.n,items)));
   const picked=[];
   const count=()=>page.locator('#chips .row').count();
   const tryIn=async txt=>{await page.fill('#q',txt);await page.keyboard.press('Enter');return page.textContent('#msg')};
   const pick=async(it,txt,label)=>{if(bank+pay(it)<=0)return;const c0=await count();const m=await tryIn(txt);const c1=await count();
    ok(`${btn} R${r+1} ${label} "${txt}" -> ${it.n}`,c1===c0+1&&m==='',m);if(c1===c0+1){picked.push(it);bank+=pay(it)}};
   if(items[0])await pick(items[0],items[0].n.toUpperCase(),'name caps');
   // Letter rounds only take what starts with the letter, so type a ticker that does.
   // One-letter tickers (M, F) aren't typing keys, so pick one with 2+ letters.
   const L=data[r].L,tk=items.find(x=>x!==items[0]&&x!==items[2]&&x.t.length>1&&(!L||x.t.toLowerCase().startsWith(L)));
   if(tk)await pick(tk,tk.t.toLowerCase(),'ticker');
   if(items[2]&&items[2].a[0])await pick(items[2],items[2].a[0],'alias');
   else if(items[2])await pick(items[2],items[2].n.toLowerCase(),'name');
   const ty=items.slice(3).find(i=>{const s=i.n.toLowerCase();return !picked.includes(i)&&strip(i.n).length>=9&&strip(s.slice(0,4)+s.slice(5))!==strip(s)&&!POOL.has(s.slice(0,4)+s.slice(5))&&bank+pay(i)>0});
   // A typo asks "Did you mean…?" and scores only on confirm: Enter on the empty box, or (every other round) a tap.
   if(ty){const s=ty.n.toLowerCase(),txt=s.slice(0,4)+s.slice(5),c0=await count(),m=await tryIn(txt),tap=r%2===1;
    ok(`${btn} R${r+1} 1-typo "${txt}" asks before scoring`,await count()===c0&&/^Did you mean .+\? Tap it or press Enter to count it\.$/.test(m),m);
    if(tap)await page.click('#msg .ask');else{await page.fill('#q','');await page.keyboard.press('Enter')}
    ok(`${btn} R${r+1} 1-typo confirmed by ${tap?'tap':'Enter'} -> ${ty.n}`,await count()===c0+1,await page.textContent('#msg'));
    if(await count()===c0+1){picked.push(ty);bank+=pay(ty)}
    if(tap)ok(`${btn} R${r+1} focus stays in the box after a tap`,await page.evaluate(()=>document.activeElement.id==='q'))}
   if(picked[0]){const c0=await count();const m=await tryIn(picked[0].n);ok(`${btn} R${r+1} duplicate rejected`,!!m&&await count()===c0,m)}
   if(L){const off=items.find(x=>!picked.includes(x)&&!x.t.toLowerCase().startsWith(L));
    if(off){const c0=await count();const m=await tryIn(off.t.toLowerCase());ok(`${btn} R${r+1} letter round rejects off-letter ticker ${off.t}`,await count()===c0&&/has to start with/.test(m),m)}}
   {const c0=await count();const m=await tryIn('zzqx notacompany');ok(`${btn} R${r+1} unknown rejected`,!!m&&await count()===c0,m)}
   let bad=0;
   for(const o of other.slice(0,60)){await page.fill('#q',o.n);await page.keyboard.press('Enter');if(await count()!==picked.length){bad++;console.log('cross-round name matched:',o.n)}}
   for(const o of other.slice(0,30)){await page.fill('#q',o.t);await page.keyboard.press('Enter');if(await count()!==picked.length){bad++;console.log('cross-round ticker matched:',o.t)}}
   ok(`${btn} R${r+1} other-round names/tickers rejected`,bad===0);
   const pf=items.find(it=>!picked.includes(it)&&strip(it.n).length>=6&&(()=>{const p=it.n.toLowerCase().replace(/[^a-z0-9 ]/g,'').slice(0,4);
     return p.trim().length===4&&!p.includes(' ')&&!POOL.has(p)&&items.filter(o=>o!==it&&[o.n,...o.a,o.t].some(x=>x.toLowerCase().replace(/[^a-z0-9 ]/g,'').startsWith(p))).length===0})());
   if(pf)await pick(pf,pf.n.toLowerCase().replace(/[^a-z0-9 ]/g,'').slice(0,4),'4-prefix');
   const rt=picked.map(pay).reduce((a,b)=>a+b,0);
   await page.clock.fastForward(31000);
   await page.waitForSelector('#nx');
   const sumTxt=await page.locator('.sum b').nth(1).textContent();
   ok(`${btn} R${r+1} round total`,Math.abs(money(sumTxt)-rt)<=picked.length*0.5+0.5,`${sumTxt} vs ${rt}`);
   const vals=await page.$$eval('.board > div',d=>d.map(x=>x.lastElementChild.textContent));
   ok(`${btn} R${r+1} board ranked best to worst`,vals.map(money).every((x,i,v)=>i===0||v[i-1]>=x),JSON.stringify(vals));
   ok(`${btn} R${r+1} board lists every answer`,vals.length===items.length,`${vals.length} vs ${items.length}`);
   ok(`${btn} R${r+1} picks highlighted`,await page.locator('.board > .row.mine').count()===picked.length);
   if(r===0&&pid===periods[0][0])await page.screenshot({path:`${SHOTS}/board_1280.png`,fullPage:true});
   exp.push(picked);
   await page.click('#nx');
  }
  await page.waitForSelector('.big');
  await page.clock.fastForward(2000);
  const total=await page.textContent('.big');
  const picksMade=await page.locator('.ledger .pk').count();
  const want=exp.flat().map(pay).reduce((a,b)=>a+b,10000);
  ok(`${btn} end total`,Math.abs(money(total)-want)<=exp.flat().length*.5+1,`${total} vs ${want}`);
  ok(`${btn} header bank matches end total`,(await page.textContent('#bank'))===total);
  const rec=await page.$$eval('.lgr .lgv em',e=>e.map(x=>x.textContent));
  ok(`${btn} round totals add up to end total`,Math.abs(rec.map(money).reduce((a,b)=>a+b,0)-(money(total)-10000))<=5,JSON.stringify(rec));
  ok(`${btn} old picks grid is gone`,await page.locator('.grid, .recap, #stage details').count()===0);
  const nAns=await page.$$eval('.lgr',s=>s.map(x=>x.querySelectorAll('.pk').length));
  ok(`${btn} round by round shows every pick`,JSON.stringify(nAns)===JSON.stringify(exp.map(p=>p.length)),JSON.stringify(nAns));
  ok(`${btn} money graph has a dot per guess`,await page.locator('.curve .gd').count()===exp.flat().length);
  const order=await page.$$eval('#stage h3',h=>h.map(x=>x.textContent));
  ok(`${btn} end screen order`,JSON.stringify(order)===JSON.stringify(['Where you landed','Your money by round','Round by round']),JSON.stringify(order));
  // "All N answers" opens that round's every answer, best to worst; a pick opens it with that pick picked out.
  let allOk=true,allMsg='';
  for(let k=0;k<data.length;k++){
   const link=page.locator('.lgr').nth(k).locator('.all');
   if((await link.textContent())!==`All ${data[k].items.length} answers →`){allOk=false;allMsg+=`R${k+1} label; `}
   await link.click();
   const v=await page.$$eval('#sheet .board > div',d=>d.map(x=>x.lastElementChild.textContent));
   const head=await page.textContent('#shq');
   if(v.length!==data[k].items.length||!v.map(money).every((x,i,a)=>i===0||a[i-1]>=x)||head.toLowerCase()!==data[k].q.toLowerCase())allOk=false,allMsg+=`R${k+1} list ${v.length}; `;
   if(await page.locator('#sheet .row.mine').count()!==exp[k].length)allOk=false,allMsg+=`R${k+1} marks; `;
   await page.keyboard.press('Escape');
   if(await page.locator('#sheet').count())allOk=false,allMsg+=`R${k+1} Escape; `;
  }
  ok(`${btn} "All N answers" pages list every answer, ranked`,allOk,allMsg);
  {const pk=page.locator('.lgr .pk').first();
   if(await pk.count()){const tk=(await pk.textContent()).split(' ')[0];await pk.click();
    const foc=await page.$$eval('#sheet .row.foc .tk',e=>e.map(x=>x.textContent));
    ok(`${btn} tapping a pick opens its round with that pick picked out`,JSON.stringify(foc)===JSON.stringify([tk])&&/ranked #\d+ of \d+/.test(await page.textContent('#sheet')),JSON.stringify(foc));
    if(pid===periods[0][0]){await page.waitForTimeout(400);await page.screenshot({path:`${SHOTS}/sheet_1280.png`})}
    ok(`${btn} page behind is inert while the answers are open`,await page.evaluate(()=>document.querySelector('main').inert));
    await page.click('#shx');
    ok(`${btn} back closes the page and returns focus`,await page.locator('#sheet').count()===0&&await page.evaluate(()=>document.activeElement.classList.contains('pk')));
    await page.locator('.curve .gd').last().click();
    ok(`${btn} tapping a graph dot opens its round`,await page.locator('#sheet .row.foc').count()===1);
    await page.click('#shx')}}
  await page.click('#share');
  const clip=await page.evaluate(()=>navigator.clipboard.readText());
  const lead=(await page.textContent('#lead')).trim(),beat=(lead.match(/^Beat (\d+)%/)||[])[1],who=/simulated/.test(lead)?'simulated players':'players';
  const where=V?`in the Stockpile Vault (${label})`:'on Stockpile today';
  // The line ends with a share link that carries the result as numbers: /r/<d|v>/<period>/<day>/<total>/<beat><s|r>/<rounds>.
  const link=(clip.match(/ Your turn: (\S+)$/)||[])[1]||'',lm=link.match(new RegExp('^'+reURL+'r/([dv])/([a-z0-9]+)/(\\d{8})/(\\d+)/(\\d+)([sr])/(-?\\d+(?:_-?\\d+)*)$'))||[];
  const wantClip=money(total)>0?`I turned $10,000 into ${total} ${where}. Beat ${beat}% of ${who}. Your turn: ${link}`:null;
  ok(`${btn} copy text is the one-line result`,wantClip?clip===wantClip:clip.startsWith(`I lost all $10,000 ${where}: out of money in round `)&&clip.endsWith(`. Your turn: ${link}`),clip);
  const rs=(lm[7]||'').split('_').map(Number);
  ok(`${btn} share link carries this result and nothing else`,lm.length===8&&lm[1]===(V?'v':'d')&&lm[2]===pid&&lm[3]===day.replace(/-/g,'')&&+lm[4]===money(total)
    &&(money(total)>0?+lm[5]===+beat&&lm[6]===(who==='players'?'r':'s')&&rs.length===5&&Math.abs(10000+rs.reduce((a,v)=>a+v,0)-money(total))<=5:true),link);
  ok(`${btn} copy text names no company`,!data.some(d=>d.items.some(it=>clip.includes(it.n)||new RegExp('\\b'+it.t+'\\b').test(clip.replace(/Stockpile/,'').replace(/https:\S+/,'')))),clip);
  ok(`${btn} end screen leads with the comparison`,(V?/^Beat \d+% of .* on this set$/:/^Beat \d+% of .* today$/).test((await page.textContent('#lead')).trim()));
  ok(`${btn} end screen names the mode and period`,(await page.textContent('.end .side .k')).startsWith(`${V?'Vault':day} · ${label} · `));
  ok(`${btn} public page promises no real-player ranking`,!/real players/i.test(await page.textContent('#cmp')));
  ok(`${btn} toast shown`,await page.locator('#toast.on').count()===1);
  ok(`${btn} no share bar on a wide screen`,await page.evaluate(()=>getComputedStyle(document.querySelector('.sbar')).display==='none'));
  if(pid===periods[0][0])await page.screenshot({path:`${SHOTS}/end_1280.png`,fullPage:true});
  await page.click('#again');
  await page.clock.fastForward(2000);
  ok(`${btn} play again resets to $10,000`,(await page.textContent('#bank'))==='$10,000'&&await page.locator('#go').count()===1);
  if(V)ok(`${btn} play again stays in the Vault`,await page.locator('#pers').count()===1);
  // Daily: opening the game again today goes straight to the saved result (this device only); a Vault run is never saved.
  await page.goto(URL);await page.clock.fastForward(2000);
  if(V)ok(`${btn} reload after a Vault run shows the start screen`,await page.locator('#go').count()===1);
  else{ok(`${btn} reload today reopens the saved result`,await page.locator('#go').count()===0&&(await page.textContent('.big'))===total&&(await page.textContent('#bank'))===total&&await page.locator('#back').count()===1,await page.textContent('#stage'));
   ok(`${btn} reopened result keeps every pick`,await page.locator('.ledger .pk').count()===picksMade,`${await page.locator('.ledger .pk').count()} vs ${picksMade}`);
   ok(`${btn} once today's Daily is done, the second button offers the Vault`,(await page.textContent('#again')).trim()==='Play the Vault');
   await page.click('#again');
   ok(`${btn} Play the Vault opens the Vault start screen`,await page.getAttribute('#modes button[data-k=vault]','aria-checked')==='true'&&(await page.textContent('#go')).trim()==='Start with $10,000');
   await page.click('#modes button[data-k=daily]');
   ok(`${btn} Daily start button reads View results once played`,(await page.textContent('#go')).trim()==='View results');
   await page.click('#go');
   ok(`${btn} View results reopens the saved result`,await page.locator('#q').count()===0&&(await page.textContent('.big'))===total&&await page.locator('#back').count()===1);
   await page.evaluate(()=>localStorage.removeItem('hr_daily'));await page.click('#again');await page.click('#modes button[data-k=daily]');
   ok(`${btn} with no save the Daily start button starts a run`,(await page.textContent('#go')).trim()==='Start with $10,000');
   await page.evaluate(()=>localStorage.removeItem('hr_daily'))}
 }
 // Cross-pool names: a guess that is exactly another company's name, alias or ticker (or a no-stock brand)
 // anywhere in the pool must never score, or be offered, as a different company in any category.
 {const c=await b.newContext();const p=await c.newPage();await p.goto(URL.replace(/[^/]*$/,'')+'dev.html');
  const bad=await p.evaluate(()=>{const own=new Map(),add=(k,t)=>{if(k){if(!own.has(k))own.set(k,new Set());own.get(k).add(t)}};
   RAW.forEach(c=>{c.items.forEach(it=>{[it[1],...it[2]].forEach(n=>add(devNorm(n),it[0]));if(it[0].length>1)add(it[0].toLowerCase(),it[0])});(c.no_stock||[]).forEach(n=>add(devNorm(n),''))});
   const out=[];let n=0;RAW.forEach((c,k)=>{const L=(c.letter||'').toLowerCase();
    for(const [q,ts] of own){if(L&&!q.startsWith(L))continue;const m=devMatch(k,q),hit=m&&(m.t||m.ask);n++;if(hit&&!ts.has(hit))out.push(`${c.id}: "${q}" -> ${hit}`)}});return {n,out}});
  ok(`cross-pool: no exact name from elsewhere scores a different company (${bad.n} guesses)`,bad.out.length===0,bad.out.slice(0,8).join('; '));
  // The review's examples, in rounds where the real company isn't an answer.
  const ex=await p.evaluate(()=>[['food','apple'],['stores','vicks'],['car-brands','lodge']].map(([id,q])=>{const k=RAW.findIndex(c=>c.id===id);return [id,q,k<0?'no category':devMatch(k,q)]}));
  // "lodge" is a no-stock brand (Kitchen), so it says so in any round; it must never be offered as Dodge.
  ok('cross-pool: "apple" isn\'t Applebee\'s, "vicks" isn\'t Dick\'s, "lodge" isn\'t Dodge',ex.every(x=>x[2]===null||(x[2].ns&&!x[2].t&&!x[2].ask)),JSON.stringify(ex));
  // A no-stock brand from another round says it isn't a stock in the game instead of "not on our list".
  const nb=await p.evaluate(()=>{const k=RAW.findIndex(c=>c.id==='sin-stocks');return [devMatch(k,'cold stone'),devMatch(k,'apple')]});
  ok('no-stock brand from another round gets the no-stock message',JSON.stringify(nb)==='[{"ns":"Cold Stone"},null]',JSON.stringify(nb));
  await c.close()}
 // No-stock brands say why, in their own round and any other, and the end-of-round screen lists them once each.
 {const c=await b.newContext({viewport:{width:375,height:800}});const p=await c.newPage();await p.goto(URL.replace(/[^/]*$/,'')+'dev.html');
  const r=await p.evaluate(()=>{const all=[...new Set(RAW.flatMap(c=>c.no_stock||[]))],cat=b=>RAW.findIndex(c=>!c.letter&&(c.no_stock||[]).includes(b)),P=DATA.periods[0].id;
   const bare=all.filter(b=>/isn't a stock in the game, so/.test(devPlay(cat(b),P,b).msg)),far=RAW.findIndex(c=>c.id==='sin-stocks');
   return {n:all.length,bare,own:devPlay(cat('Chick-fil-A'),P,'chick fil a').msg,other:devPlay(far,P,'skechers').msg,
    old:devPlay(cat('Skechers'),'2022','skechers').msg,dallas:devPlay(cat('Dallas Cowboys'),P,'dallas cowboys').msg}});
  ok(`no-stock brands: every one says why (${r.n})`,r.n>900&&!r.bare.length,r.bare.slice(0,8).join(', '));
  ok('no-stock brands: the reason shows in its own round and in others',/^Chick-fil-A is private/.test(r.own)&&/^Skechers was a stock until 2025, when/.test(r.other)&&/^The Dallas Cowboys are private/.test(r.dallas),JSON.stringify(r));
  ok("no-stock brands: a year when it was still a stock says why it doesn't count",/until 2025.*Only stocks that still trade today count$/.test(r.old)&&!/still trade/.test(r.other),r.old);
  const e=await p.evaluate(()=>{document.getElementById('dev').remove();const far=RAW.findIndex(c=>c.id==='sin-stocks');devPlay(far,DATA.periods[0].id,'skechers');
   const say=q=>{document.getElementById('q').value=q;document.getElementById('f').requestSubmit()};say('Skechers');say('Dallas Cowboys');say('zzzzzz');devEnd();
   return {li:[...document.querySelectorAll('.nos li')].map(x=>x.textContent),wide:document.documentElement.scrollWidth}});
  ok('no-stock brands: the end-of-round screen lists each once',e.li.length===2&&/^Skechers/.test(e.li[0])&&/Cowboys/.test(e.li[1])&&e.wide<=375,JSON.stringify(e));
  await p.screenshot({path:SHOTS+'/nostock-round.png',fullPage:true});
  await p.evaluate(()=>{devPlay(RAW.findIndex(c=>c.id==='style'),'2022','skechers')});await p.screenshot({path:SHOTS+'/nostock-play.png'});
  await c.close()}
 // Examples a rule gives away ("like CAKE or LUV") never score, by any of their names, a typo or in any period, and aren't on the answer list.
 {const c=await b.newContext({viewport:{width:375,height:800}});const p=await c.newPage();await p.goto(URL.replace(/[^/]*$/,'')+'dev.html');
  const r=await p.evaluate(()=>{const bad=[],k=id=>RAW.findIndex(c=>c.id===id),P=DATA.periods[0].id;let n=0;
   const say=(j,pid,q,want)=>{n++;const m=devPlay(j,pid,q);document.getElementById('f').requestSubmit();
    if(document.querySelector('#chips .row')||!want.some(l=>m.msg===l+" is the example, so it can't count. Name another one"))bad.push(`${RAW[j].id}/${pid}: "${q}" -> ${m.msg||m.chip}`)};
   RAW.forEach((c,j)=>(c.ex||[]).forEach(([l,t,names])=>{const ls=c.ex.map(x=>x[0]);
    DATA.periods.forEach(d=>[l,...names].forEach(q=>say(j,d.id,q,[l])));
    if(l.length>=6)say(j,P,l.slice(0,3)+l.slice(4),ls);
    if(!c.letter&&c.items.some(i=>i[0]===t))bad.push(c.id+': '+t+' is still on the answer list')}));
   const hit=(id,q)=>{const m=devPlay(k(id),P,q);return !!m.chip&&!m.msg};
   return {n,bad,cats:RAW.filter(c=>c.ex).length,love:hit('word-tickers','LOVE'),capn:hit('letter-c',"cap'n crunch"),smart:hit('letter-s','smartwater'),luv:hit('travel','LUV')}});
  ok(`examples: none scores in its own round (${r.n} guesses, ${r.cats} categories)`,r.cats>=11&&!r.bad.length,r.bad.slice(0,8).join('; '));
  ok("examples: other answers still score (LOVE, Cap'n Crunch, Smartwater, and LUV in the travel round)",r.love&&r.capn&&r.smart&&r.luv,JSON.stringify(r));
  await p.evaluate(()=>{document.getElementById('dev').remove();devPlay(RAW.findIndex(c=>c.id==='word-tickers'),DATA.periods[0].id,'luv')});
  await p.screenshot({path:SHOTS+'/example-play.png'});
  // Rounds published before examples were left out have no "ex": they still play.
  const old=await p.evaluate(()=>{const k=RAW.findIndex(c=>c.id==='word-tickers'),x=RAW[k].ex;delete RAW[k].ex;
   const m=devPlay(k,DATA.periods[0].id,'LOVE'),none=devPlay(k,DATA.periods[0].id,'zzzzzz');RAW[k].ex=x;return [!!m.chip&&!m.msg,/isn't on our list/.test(none.msg)]});
  ok('examples: a round without the examples field still plays',old.every(Boolean),JSON.stringify(old));
  await c.close()}
 // Letter rounds ("Starts with C"), played on the first day from today whose set has one, via dev.html?day=.
 {const c=await b.newContext({viewport:{width:1280,height:900}});const p=await c.newPage();await p.clock.install();await p.goto(URL);
  const found=await dev.evaluate(`(()=>{const ms=new Date().setHours(12);for(let i=0;i<60;i++){const d=new Date(ms+i*864e5),s=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
    const st=(${daySet})(s).set,r=st.findIndex(k=>RAW[k].letter);if(r>=0)return {day:s,r,k:st[r]}}return null})()`);
  ok('letter rounds: one comes up in the next 60 days',!!found);
  if(found){
   const info=await dev.evaluate(k=>{const P=RAW[k],L=P.letter.toLowerCase(),pid=DATA.periods[0].id,its=P.items.filter(i=>i[3][pid]);
     const brand=its.find(i=>/\(/.test(i[1])),off=its.find(i=>!i[0].toLowerCase().startsWith(L));
     return {L:P.letter,q:P.q,brand:brand&&[brand[1].replace(/\s*\(.*/,''),brand[1]],off:off&&off[0],n:its.length}},found.k);
   await p.goto(URL.replace(/[^/]*$/,'')+'dev.html?day='+found.day);await p.click('#go');
   for(let r=0;r<found.r;r++){await p.clock.fastForward(31000);await p.click('#nx')}
   await p.waitForSelector('#q');
   ok(`letter round ${found.day}: "${info.q}" is shown`,(await p.textContent('h2')).trim()===info.q);
   ok('letter round: placeholder names the letter',(await p.getAttribute('#q','placeholder'))===info.L+'… brand or company');
   const tryIn=async t=>{await p.fill('#q',t);await p.press('#q','Enter');return [await p.textContent('#msg'),await p.locator('#chips .row').count()]};
   if(info.off){const [m,n]=await tryIn(info.off.toLowerCase());ok(`letter round: off-letter ticker ${info.off} rejected`,n===0&&m===`This round it has to start with ${info.L}`,m)}
   if(info.brand){const [m,n]=await tryIn(info.brand[0]);ok(`letter round: brand "${info.brand[0]}" counts as ${info.brand[1]}`,n===1&&m==='',m)}
   ok('letter round: big answer list (40+)',info.n>=40,String(info.n))}
  await c.close()}
 ok('no console or page errors',errs.length===0,errs.join(' | '));
 ok('no external requests',reqs.length===0,reqs.join(', '));
 ok('no usage events sent off the live site',evs===0,String(evs));

 // Layout: no horizontal overflow at 375 and 320 px on each screen.
 for(const w of [375,320]){
  const c=await b.newContext({viewport:{width:w,height:800}});const p=await c.newPage();
  await p.clock.install();await p.goto(URL);
  const chk=async tag=>{const o=await p.evaluate(()=>{const d=document.documentElement;
    const bad=[...document.querySelectorAll('main *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&(r.right>innerWidth+1||r.left<-1)}).map(e=>e.className||e.tagName).slice(0,5);
    return {sw:d.scrollWidth,iw:innerWidth,bad}});
   ok(`${w}px ${tag}: no horizontal overflow`,o.sw<=o.iw&&o.bad.length===0,JSON.stringify(o))};
  await chk('intro');await p.screenshot({path:`${SHOTS}/intro_${w}.png`});
  await p.click('#modes button[data-k=vault]');await chk('vault intro');await p.screenshot({path:`${SHOTS}/intro_vault_${w}.png`});
  await p.click('#how');await p.waitForTimeout(400);ok(`how to play: nothing runs off the side at ${w}px`,await p.evaluate(()=>{const s=document.getElementById('sheet');return s.scrollWidth<=s.clientWidth}));await p.screenshot({path:`${SHOTS}/how_${w}.png`});await p.click('#shx');
  await p.click('#modes button[data-k=daily]');
  await p.click('#go');
  for(const n of await dev.evaluate(`RAW[(${daySet})().set[0]].items.slice(0,6).map(i=>i[1])`)){await p.fill('#q',n);await p.press('#q','Enter')}
  await chk('mid-round');await p.screenshot({path:`${SHOTS}/round_${w}.png`});
  // Price line on each guess, typed back to back: only the newest row still traces, older ones are finished.
  const sp=await p.$$eval('#chips .row',r=>r.map(x=>[!!x.querySelector('svg.spark polyline'),x.classList.contains('tr')]));
  ok(`${w}px every guess draws a price line`,sp.length>0&&sp.every(x=>x[0]),JSON.stringify(sp));
  ok(`${w}px fast typing: one trace at a time`,sp.length>0&&sp[0][1]&&sp.slice(1).every(x=>!x[1]),JSON.stringify(sp));
  await p.clock.fastForward(31000);await p.waitForSelector('#nx');
  await chk('round end');await p.screenshot({path:`${SHOTS}/board_${w}.png`});
  for(let r=0;r<4;r++){await p.click('#nx');await p.clock.fastForward(31000);await p.waitForSelector('#nx')}
  await p.click('#nx');await p.waitForSelector('.big');
  await chk('end');await p.screenshot({path:`${SHOTS}/end_${w}.png`,fullPage:true});
  // Share bar: pinned on screen with the total, the side Share button hidden, and the
  // end of the ledger still reachable above the bar.
  {const sb=await p.evaluate(()=>{const b=document.querySelector('.sbar');b.getAnimations().forEach(a=>a.finish());const r=b.getBoundingClientRect();
    return b&&{shown:getComputedStyle(b).display!=='none',top:Math.round(r.top),bottom:Math.round(r.bottom),h:innerHeight,txt:b.textContent,side:getComputedStyle(document.getElementById('share')).display}});
   ok(`${w}px share bar pinned to the bottom with the total`,sb&&sb.shown&&sb.bottom===sb.h&&sb.top>sb.h-140&&sb.txt.includes((await p.textContent('#total')).trim())&&sb.side==='none',JSON.stringify(sb));
   await p.evaluate(()=>window.scrollTo(0,document.documentElement.scrollHeight));
   const cl=await p.evaluate(()=>({last:Math.round(document.querySelector('.lgf').getBoundingClientRect().bottom),again:Math.round(document.getElementById('again').getBoundingClientRect().bottom),bar:Math.round(document.querySelector('.sbar').getBoundingClientRect().top)}));
   ok(`${w}px scrolled to the end, the ledger and Play again clear the share bar`,cl.last<=cl.bar&&cl.again<=cl.bar,JSON.stringify(cl));
   await p.screenshot({path:`${SHOTS}/end_bar_${w}.png`})}
  const lab=await p.evaluate(()=>{const y=document.querySelector('.dist .you').getBoundingClientRect(),h=[...document.querySelectorAll('#stage h3')].find(x=>x.textContent==='Where you landed').getBoundingClientRect();const d=document.querySelector('.dist').getBoundingClientRect();return {labelTop:Math.round(Math.min(y.top,d.top-6-y.height)),headingBottom:Math.round(h.bottom),l:Math.round(y.left),r:Math.round(y.right),iw:innerWidth}});
  ok(`${w}px "You" label clear of the heading (even on the tallest bar) and on screen`,lab.labelTop>=lab.headingBottom&&lab.l>=0&&lab.r<=lab.iw,JSON.stringify(lab));
  // The median line stands where the axis numbers put it, and its label sits under it (nudged only at the edges).
  const md=await p.evaluate(()=>{const R=q=>document.querySelector(q).getBoundingClientRect(),n=x=>+x.textContent.replace(/[^\d]/g,''),d=R('.dist'),m=R('.dist .med'),l=R('.medl span'),[lo,hi]=[...document.querySelectorAll('#cmp .axis span')].map(n),med=n(document.querySelector('.medl span'));
   return {line:Math.round(m.left+m.width/2-d.left),want:Math.round((med-lo)/(hi-lo)*d.width),label:Math.round(l.left+l.width/2-d.left),w:Math.round(d.width),l:Math.round(l.left-d.left),r:Math.round(d.right-l.right)}});
  ok(`${w}px median line and label at the median's place on the axis`,Math.abs(md.line-md.want)<=2&&Math.abs(md.label-Math.min(md.w-56,Math.max(56,md.line)))<=2&&md.l>=-1&&md.r>=-1,JSON.stringify(md));
  await p.locator('.lgr .all').first().click();await p.waitForTimeout(400);
  const so=await p.evaluate(()=>{const s=document.getElementById('sheet').getBoundingClientRect();return {l:Math.round(s.left),r:Math.round(s.right),sw:document.getElementById('sheet').scrollWidth,cw:document.getElementById('sheet').clientWidth,iw:innerWidth}});
  ok(`${w}px every-answer page fills the screen without sideways scroll`,so.l===0&&so.r===so.iw&&so.sw<=so.cw,JSON.stringify(so));
  await p.screenshot({path:`${SHOTS}/sheet_${w}.png`});
  await c.close();
 }
 // Fit: on the play screen the timer and the input are both on screen without scrolling,
 // on a phone (upright, on its side, and with the keyboard up), a tablet and a laptop.
 for(const [w,h,tag] of [[390,844,'phone'],[390,480,'phone with keyboard'],[844,390,'phone on its side'],[768,1024,'tablet'],[1366,768,'laptop']]){
  const c=await b.newContext({viewport:{width:w,height:h}});const p=await c.newPage();
  await p.clock.install();await p.goto(URL);await p.click('#go');await p.waitForSelector('#q');
  const f=await p.evaluate(()=>{const t=document.getElementById('secs').getBoundingClientRect(),q=document.getElementById('q').getBoundingClientRect();
   return {timerTop:Math.round(t.top),inputBottom:Math.round(q.bottom),h:innerHeight,sw:document.documentElement.scrollWidth,w:innerWidth}});
  ok(`${w}x${h} ${tag}: timer and input both in view`,f.timerTop>=0&&f.inputBottom<=f.h&&f.sw<=f.w,JSON.stringify(f));
  await p.screenshot({path:`${SHOTS}/fit_${w}x${h}.png`});await c.close();
 }
 // Reduced motion: lines and amounts show finished at once, with no trace.
 {const c=await b.newContext({viewport:{width:375,height:800},reducedMotion:'reduce'});const p=await c.newPage();
  await p.goto(URL);await p.click('#go');
  for(const n of await dev.evaluate(`RAW[(${daySet})().set[0]].items.slice(0,3).map(i=>i[1])`)){await p.fill('#q',n);await p.press('#q','Enter')}
  const st=await p.$$eval('#chips .row',r=>r.map(x=>[getComputedStyle(x.querySelector('svg.spark')).clipPath,getComputedStyle(x.querySelector('em')).opacity]));
  ok('reduced motion: price lines and amounts shown finished',st.length>0&&st.every(([cp,o])=>cp==='none'&&o==='1'),JSON.stringify(st));
  await c.close()}
 // A stock that started trading partway through a period counts, from its first trading day, and says so;
 // in a period that ended before it was public it doesn't. Checked on the dev page and in the Worker's files.
 {const p=await (await b.newContext({viewport:{width:375,height:800}})).newPage();await p.goto(URL.replace(/[^/]*$/,'')+'dev.html');
  const r=await p.evaluate(()=>{const ids=DATA.periods.map(x=>x.id),out={};
   for(const k of ids){let n=-1,it;RAW.some((c,j)=>(it=c.items.find(i=>i[3][k]&&i[3][k][2]))&&(n=j,true));if(n<0)continue;
    const per=DATA.periods.find(x=>x.id===k),since=it[3][k][2];out[k]={name:it[1],since,inside:since>=per.start&&since<=per.end,...devPlay(n,k,it[1])}}
   let e;RAW.some((c,j)=>c.items.some(i=>{const k=ids.find(k=>!i[3][k]&&!i[6]&&i[5]>DATA.periods.find(x=>x.id===k).end);return k&&(e={name:i[1],...devPlay(j,k,i[1])})}));
   return {out,e}});
  const v=Object.entries(r.out);
  ok('partway listing: counts and shows its first trading day',v.length>0&&v.every(([,o])=>o.inside&&o.chip.includes('since '+new Date(o.since+'T12:00:00Z').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'}))),JSON.stringify(r.out));
  ok('partway listing: not public by the period end, so no score',!r.e||(!r.e.chip&&/wasn't public yet/.test(r.e.msg)),JSON.stringify(r.e));
  await p.screenshot({path:SHOTS+'/partway.png'});await p.context().close()}
 // The public page carries no answers, and its name hashes match the full key.
 {const c=await b.newContext();const p=await c.newPage();await p.goto(URL);
  const pub=await p.evaluate(()=>({keys:Object.keys(DATA).sort().join(),pool:DATA.pool,gen:DATA.gen}));
  ok('public page: no answer key, schedule or price paths inlined',pub.keys==='gen,notes,periods,pool',pub.keys);
  // DATA.notes (why a no-stock brand has no stock) names some owners that are stocks, whatever the day's rounds are.
  const html=(await (await fetch(URL)).text().catch(()=>'')).replace(/"notes":\{[^}]*\}/,'');
  const names=await dev.evaluate(()=>RAW.flatMap(c=>c.items.map(i=>i[1])).filter(n=>n.length>=8&&!/apple|^the /i.test(n)).slice(0,400));
  const seen=names.filter(n=>html.includes(n));
  ok(`public page: no company names in the HTML (${names.length} checked)`,html.length>0&&!seen.length,seen.slice(0,5).join(', '));
  const exp=await dev.evaluate(()=>{const own=new Map(),add=(k,t)=>{if(k){if(!own.has(k))own.set(k,new Set());own.get(k).add(t)}};
   RAW.forEach(p=>{p.items.forEach(it=>keys(it).forEach(k=>add(k,it[0])));(p.no_stock||[]).forEach(b=>add(devNorm(b),''))});
   const h=new Set();for(const [k,ts] of own){h.add(hash(k).toString(36));for(const t of ts)if(t)h.add(hash(k+'|'+t).toString(36));if(ts.size===1&&ts.has(''))h.add(hash(k+'|').toString(36))}
   const m=new Map();RAW.forEach(p=>p.items.forEach(it=>[it[1],...it[2]].forEach(n=>{const w=devNorm(n).split(' ');if(w.length>1&&w[0].length>=4){if(!m.has(w[0]))m.set(w[0],new Set());m.get(w[0]).add(it[0])}})));
   return [[...h].sort().join(' '),[...m].filter(([,v])=>v.size>=3).map(([w])=>w).sort()]});
  ok('public page: name hashes match the full key (build_page.py twin of norm/keys/hash)',exp[0]===pub.pool,`${exp[0].split(' ').length} vs ${pub.pool.split(' ').length}`);
  ok('public page: generic first words match the full key',JSON.stringify(exp[1])===JSON.stringify(pub.gen));
  await c.close()}
 // Worker down: the start button says so and stays usable; once it's back, the game starts. One fetch per day.
 {const c=await b.newContext({viewport:{width:375,height:800}});const p=await c.newPage();DOWN=true;await p.goto(URL);
  await p.click('#go');await p.waitForSelector('#lerr:not([hidden])',{timeout:5000}).catch(()=>{});
  ok('worker down: "couldn\'t load" shown, button reads Try again and is usable',await p.isVisible('#lerr')&&!(await p.isDisabled('#go'))&&(await p.textContent('#go')).includes('Try again'),await p.textContent('#lerr'));
  const bx=await p.$eval('#lerr',e=>{const r=e.getBoundingClientRect();return [r.top,r.bottom,innerHeight]});
  ok('worker down: the note is on screen at 375×800',bx[0]>=0&&bx[1]<=bx[2]+1,JSON.stringify(bx));
  ok('worker down: still on the start screen',await p.locator('#q').count()===0);
  DOWN=false;APICALLS=[];await p.click('#go');await p.waitForSelector('#q',{timeout:5000}).catch(()=>{});
  ok('worker back: the game starts',await p.locator('#q').count()===1&&!(await p.isVisible('#lerr').catch(()=>false)));
  ok('one /api/day request for the run',APICALLS.filter(u=>u.includes('/api/day/')).length===1,APICALLS.join(' '));
  await c.close()}
 // A returning player who finished today's Daily: the saved result loads in the background. If they pick the
 // Vault and start while it's still loading, the Vault run starts fresh, and the old result never pops up over it.
 {const c=await b.newContext({viewport:{width:1280,height:900}});const p=await c.newPage();await p.goto(URL);
  const save=()=>p.evaluate(()=>{const d=new Date(),day=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'),e=[[],[],[],[],[]];
   localStorage.setItem('hr_daily',JSON.stringify({day,per:DATA.periods.find(x=>x.mode==='daily').id,bank:12345,broke:-1,picks:e,amt:e,at:e}))});
  // The saved Daily's rounds land first (1 s), the Vault's later (2.5 s): the order that used to corrupt the run.
  await save();DAYDELAY=1000;VAULTDELAY=2500;await p.goto(URL);
  ok('returning player: start button reads Loading… while the saved result loads',(await p.textContent('#go')).includes('Loading'));
  await p.click('#modes button[data-k=vault]');await p.click('#go');await p.waitForSelector('#q',{timeout:8000}).catch(()=>{});
  await p.waitForTimeout(1500);VAULTDELAY=0;
  const k=await p.textContent('#stage .k').catch(()=>''),bank=await p.textContent('#bank');
  ok('returning player: Vault started mid-restore is round 1 with $10,000, no Daily result over it',/^Round 1 of 5 · Vault/.test(k.trim())&&bank.includes('10,000')&&await p.locator('#q').count()===1&&await p.locator('#total').count()===0,`${k} | ${bank}`);
  DAYDELAY=800;await p.goto(URL);await save();await p.goto(URL);await p.waitForSelector('#total',{timeout:8000}).catch(()=>{});
  ok('returning player, hands off: the saved result reopens by itself',(await p.textContent('#total').catch(()=>'')).includes('12,345'));
  // From the result, go to the Daily start screen and refresh: it stays there, offering the result.
  DAYDELAY=0;await p.click('#again');await p.click('#modes button[data-k=daily]');await p.reload();await p.waitForTimeout(500);
  ok('refresh: Daily start screen stays once played, with View results',await p.locator('#total').count()===0&&(await p.textContent('#go')).trim()==='View results'&&await p.getAttribute('#modes button[data-k=daily]','aria-checked')==='true');
  await p.click('#go');await p.waitForSelector('#total');await p.reload();await p.waitForSelector('#total',{timeout:5000}).catch(()=>{});
  ok('refresh: Daily result comes back',(await p.textContent('#total').catch(()=>'')).includes('12,345'));
  await c.close()}
 // Start in the Vault, then try to switch to Daily while its rounds load: the mode buttons are locked, so the
 // Vault run starts as a Vault run, and nothing is saved as today's Daily.
 {const c=await b.newContext({viewport:{width:1280,height:900}});const p=await c.newPage();await p.goto(URL);
  await p.click('#modes button[data-k=vault]');VAULTDELAY=1500;await p.click('#go');
  const locked=await p.isDisabled('#modes button[data-k=daily]');
  await p.click('#modes button[data-k=daily]',{force:true,timeout:1000}).catch(()=>{});
  await p.waitForSelector('#q',{timeout:8000}).catch(()=>{});VAULTDELAY=0;
  const st={k:await p.textContent('#stage .k').catch(()=>'')};
  ok('loading: mode buttons locked while Start loads',locked);
  ok('loading: a mode tap mid-load doesn\'t change the run (Vault stays Vault)',/^Round 1 of 5 · Vault/.test(st.k.trim()),JSON.stringify(st));
  await c.close()}
 // Refresh comes back to the screen it left, in the Vault and mid-Daily; opening the page afresh starts at the Daily.
 {const c=await b.newContext({viewport:{width:1280,height:900}});const p=await c.newPage();const er=[];p.on('pageerror',e=>er.push(String(e)));
  // The fake clock hides how the page was loaded (reload or not); hand the page the browser's real answer.
  await p.addInitScript(()=>{window.realNav=performance.getEntriesByType.bind(performance)});await p.clock.install();
  await p.addInitScript(()=>{performance.getEntriesByType=window.realNav});await p.goto(URL);
  const k=async()=>(await p.textContent('#stage .k')).trim(),bank=()=>p.textContent('#bank'),yr=vault[1][0];
  const names=async()=>{const q=await p.textContent('h2.q');return dev.evaluate(([q,y])=>{const its=RAW.find(c=>c.q===q).items.filter(i=>i[3][y]);return its.filter(i=>i[3][y][0]>0).concat(its).slice(0,2).map(i=>i[1])},[q,await p.locator('#stage .k').textContent().then(t=>/Vault/.test(t))?yr:daily[0][0]])};
  const guess=async()=>{for(const n of await names()){await p.fill('#q',n);await p.press('#q','Enter')}await p.clock.fastForward(1000)};
  await p.click('#modes button[data-k=vault]');await p.click(`#pers button[data-k="${yr}"]`);await p.reload();
  ok('refresh: Vault start screen keeps the Vault and its year',await p.getAttribute('#modes button[data-k=vault]','aria-checked')==='true'&&await p.getAttribute(`#pers button[data-k="${yr}"]`,'aria-checked')==='true');
  const mid=async tag=>{await p.click('#go');await p.waitForSelector('#q');await guess();await p.clock.fastForward(9000);
   const st=async()=>JSON.stringify([await k(),await p.textContent('h2.q'),await bank(),await p.$$eval('#chips .row',r=>r.map(x=>x.textContent))]);
   const a=await st(),n=await p.locator('#chips .row').count();APICALLS=[];await p.reload();await p.clock.fastForward(200);const z=await st(),s=+await p.textContent('#secs');
   ok(`refresh: ${tag} mid-round keeps the round, guesses and money`,n>0&&a===z,a+' vs '+z);
   ok(`refresh: ${tag} clock keeps running`,s>0&&s<=20,String(s));
   await p.clock.fastForward(31000);await p.waitForSelector('#nx');const r=await p.textContent('#stage');await p.reload();
   ok(`refresh: ${tag} round recap comes back`,await p.locator('#nx').count()===1&&await p.textContent('#stage')===r)};
  await mid('Vault');
  for(let r=0;r<4;r++){await p.click('#nx');await p.clock.fastForward(31000);await p.waitForSelector('#nx')}
  await p.click('#nx');await p.waitForSelector('#total');await p.clock.fastForward(2000);
  const e=await p.textContent('#stage'),eb=await bank();await p.reload();
  ok('refresh: Vault result comes back the same, with no Daily note',await p.locator('#total').count()===1&&await p.textContent('#stage')===e&&await bank()===eb&&await p.locator('#back').count()===0);
  await p.click('#again');ok('refresh: Play again after a restored result works',await p.locator('#pers').count()===1&&await bank()==='$10,000');
  await p.click('#modes button[data-k=daily]');await mid('Daily');
  await p.click('#nx');await p.waitForSelector('#q');await p.evaluate(()=>{const o=JSON.parse(sessionStorage.getItem('hr_here'));o.t0-=60000;sessionStorage.setItem('hr_here',JSON.stringify(o))});await p.reload();
  ok('refresh: a round whose time ran out while away goes to its recap',/^Round 2 of 5/.test(await k())&&await p.locator('#nx').count()===1);
  await p.evaluate(()=>sessionStorage.setItem('hr_here','{"at":"play","mode":"vault","vper":"'+DATA.periods.find(x=>x.mode==='vault').id+'"}'));await p.reload();
  ok('refresh: a broken save falls back to the Daily start screen',await p.locator('#go').count()===1&&await p.getAttribute('#modes button[data-k=daily]','aria-checked')==='true');
  await p.click('#modes button[data-k=vault]');await p.goto('about:blank');await p.goto(URL);
  ok('opening the page afresh starts at the Daily',await p.getAttribute('#modes button[data-k=daily]','aria-checked')==='true');
  ok('refresh: no page errors',er.length===0,er.join(' | '));
  await c.close()}
 // Finished runs, as the live site sends them. The page is served under the real address from local files and
 // sendBeacon is replaced by a recorder before the page loads, so nothing leaves this machine.
 {const runs=await import(path.resolve(__dirname,'../worker/src/runs.js')),site='https://stockpilegame.app/';let served=[],lose=false,hist={runs:[],best:[],worst:[]},asked=[];
  const c=await b.newContext({viewport:{width:1280,height:900}});
  await c.route(/.*/,async r=>{const u=r.request().url();if(u===site)return r.fulfill({status:200,contentType:'text/html',body:fs.readFileSync(path.join(DIST,'index.html'),'utf8')});
   if(u===site+'api/runs'){asked.push(r.request().postData());return hist===null?r.fulfill({status:503,body:''}):r.fulfill({status:200,contentType:'application/json',body:JSON.stringify(hist)})}
   if(!/\/api\/(day|vault)\//.test(u))return r.abort();
   const j=await (await puzzle.handle(new Request(u),{KEYS})).json();if(lose)j.rounds[0].letter='',j.rounds[0].items.push(...[0,1,2,3].map(k=>['ZZ'+k,'Zzloser'+k,[],-1,3,'']));
   served=j.rounds;r.fulfill({status:200,contentType:'application/json',body:JSON.stringify(j)})});
  await c.addInitScript(()=>{const k='test_sent';navigator.sendBeacon=(u,d)=>{localStorage.setItem(k,JSON.stringify([...JSON.parse(localStorage.getItem(k)||'[]'),[u,d]]));return true}});
  const p=await c.newPage();await p.clock.install();await p.goto(site);
  const sent=async()=>(await p.evaluate(()=>JSON.parse(localStorage.getItem('test_sent')||'[]'))).filter(x=>x[0]==='/api/run').map(x=>x[1]);
  const play=async()=>{await p.click('#go');for(let r=0;r<5;r++){await p.waitForSelector('#q');
    for(const n of served[r].items.filter(it=>it[3]>0).slice(0,2).map(it=>it[0])){await p.fill('#q',n);await p.press('#q','Enter')}
    await p.clock.fastForward(31000);await p.click('#nx')}await p.waitForSelector('#total')};
  await play();let out=await sent();const day=out[0]&&runs.parse(out[0]),bank=money(await p.textContent('#total'));
  ok('finished Daily: sent once and the Worker accepts it',out.length===1&&!!day&&day.mode==='d',out.join(' ').slice(0,300));
  const shown=await p.$$eval('.pk',e=>e.map(x=>x.textContent)),kept=day?JSON.parse(day.rounds).flatMap(r=>r[1]):[];
  ok('finished Daily: total and every pick match the result screen',!!day&&day.bank===bank&&kept.length>0&&kept.length===shown.length&&kept.every((k,j)=>shown[j].startsWith(k[0]+' ')&&money(shown[j].slice(k[0].length+1))===k[4]),JSON.stringify([shown,kept]).slice(0,400));
  await p.reload();await p.waitForSelector('#total');
  ok('finished Daily: reopening the result sends nothing',(await sent()).length===1);
  await p.click('#again');await play();out=await sent();const v=out[1]&&runs.parse(out[1]);
  ok('finished Vault run: sent once and the Worker accepts it',out.length===2&&!!v&&v.mode==='v'&&v.player===day.player&&v.game!==day.game&&v.bank===money(await p.textContent('#total')),String(out[1]).slice(0,300));
  // Four total losses at the full stake: the run ends in round 1.
  lose=true;await p.click('#again');await p.click('#go');await p.waitForSelector('#q');
  for(let k=0;k<4;k++){await p.fill('#q','ZZ'+k);await p.press('#q','Enter')}
  await p.clock.fastForward(2000);await p.waitForSelector('#total');out=await sent();const bust=out[2]&&runs.parse(out[2]);
  ok('out of money: the short run is accepted',out.length===3&&!!bust&&bust.broke===1&&bust.bank===0&&JSON.parse(bust.rounds).length===1,String(out[2]).slice(0,300));
  // Your stats: the sheet on the result and start screens, from a made-up history.
  const ago=n=>p.evaluate(n=>{const d=new Date();d.setDate(d.getDate()-n);return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')},n);
  const D=[];for(let n=0;n<9;n++)D.push(await ago(n));const text=()=>p.textContent('#st');
  await p.click('#stats');await p.waitForFunction(()=>/No finished games yet/.test(document.getElementById('st').textContent));
  ok('stats: asks with this browser\'s player ID, in the body',asked.length===1&&JSON.parse(asked[0]).u===day.player&&/^[0-9a-f]{16}$/.test(day.player),asked.join());
  await p.keyboard.press('Escape');ok('stats: Escape closes it and focus returns to the button',await p.locator('#sheet').count()===0&&await p.evaluate(()=>document.activeElement.id)==='stats');
  hist=null;await p.click('#stats');await p.waitForSelector('#stry');ok('stats: a failed fetch says so',/Couldn't load your stats/.test(await text()));
  // Daily today and the 2 days before, a gap, then 4 in a row: streak 3 now, 4 longest. The best Daily went on day 5.
  const R=(mode,n,bank,x)=>({mode,day:D[n],per:mode==='d'?'12m':'2024',bank,broke:0,partial:0,...x});
  hist={runs:[R('v',0,8000),R('d',0,10916),R('v',0,18250),R('d',1,0,{broke:3}),R('d',2,12000),R('d',4,9000,{partial:1}),R('d',5,132410),R('d',6,7000),R('d',7,11000),R('v',8,17000),R('v',8,9999),R('v',8,9998)],
   best:[{tk:'X',name:'<img src=x onerror=alert(1)>',ret:.3,lev:3,amt:900,mode:'v',day:D[8],per:'2024'}],
   worst:[{tk:'LYFT',name:'Lyft',ret:-.44,lev:1,amt:-1109,mode:'d',day:D[0],per:'12m'}]};
  await p.click('#stry');await p.waitForSelector('.band b');const t=await text(),heads=await p.$$eval('.band>.k',e=>e.map(x=>x.textContent.split(' · ')[0])),nums=await p.$$eval('.band b',e=>e.map(x=>x.textContent));
  ok('stats: five bands, best runs first',JSON.stringify(heads)==='["Best Daily","Best Vault run","Daily streak","Best answer","Worst answer"]',JSON.stringify(heads));
  ok('stats: the right numbers',JSON.stringify(nums)==='["$132,410","$18,250","3 days","+$900","−$1,109"]'&&/longest 4/.test(t),JSON.stringify(nums)+t);
  ok('stats: names are escaped',await p.locator('#st img').count()===0&&t.includes('<img src=x'));
  ok('stats: missing picks are said',/1 early game that is missing some picks/.test(t));
  for(const [w,h] of [[320,640],[375,812],[1280,900]]){await p.setViewportSize({width:w,height:h});await p.waitForTimeout(400);
   const o=await p.evaluate(()=>{const s=document.getElementById('sheet'),w=s.getBoundingClientRect();return {scroll:s.scrollWidth-s.clientWidth,out:[...s.querySelectorAll('#st *')].filter(e=>e.getBoundingClientRect().right>w.right+1).map(e=>e.className||e.tagName)}});
   ok(`stats: nothing runs off the side at ${w}px`,o.scroll<=0&&!o.out.length,JSON.stringify(o));await p.screenshot({path:path.join(SHOTS,`stats_${w}.png`)});
   await p.evaluate(()=>document.getElementById('sheet').scrollTo(0,1e6));await p.screenshot({path:path.join(SHOTS,`stats_${w}_end.png`)});await p.evaluate(()=>document.getElementById('sheet').scrollTo(0,0))}
  await p.click('#shx');await p.screenshot({path:path.join(SHOTS,'stats_button_end.png'),fullPage:true});await p.click('#again');await p.click('#stats');await p.waitForSelector('.band b');await p.click('#shx');
  ok('stats: opens and closes on the start screen, which still works',await p.locator('#sheet').count()===0&&await p.locator('#go').isEnabled());
  const seen=[];await p.click('#go');await p.waitForSelector('#q');seen.push(await p.isVisible('#stats'));await p.clock.fastForward(31000);await p.waitForSelector('#nx');seen.push(await p.isVisible('#stats'));
  ok('how to play: hidden in a recap, not left locked by the load',!await p.isVisible('#how')&&await p.locator('#how').isEnabled());
  ok('stats: the link is hidden during rounds and recaps',seen.join()==='false,false',seen.join());await p.reload();await p.goto(site);
  await p.setViewportSize({width:375,height:812});await p.screenshot({path:path.join(SHOTS,'stats_button_start.png'),fullPage:true});
  await c.close()}
 // After a monthly refresh, today's frozen day file still covers the old window: the date line and the rounds
 // follow the file's own period, not the page's.
 {const c=await b.newContext({viewport:{width:1280,height:900}});
  await c.route(/\/api\/day\//,async r=>{const out=await puzzle.handle(new Request(r.request().url()),{KEYS});const j=JSON.parse(await out.text());
   j.period={...j.period,start:'2025-11-01',end:'2026-10-31'};r.fulfill({status:200,headers:{'content-type':'application/json'},body:JSON.stringify(j)})});
  const p=await c.newPage();await p.goto(URL);await p.waitForFunction(()=>/Nov/.test(document.querySelector('.k.day').textContent),null,{timeout:5000}).catch(()=>{});
  const line=await p.textContent('.k.day');
  ok('stale day file: date line shows the file\'s own window (Nov 2025 – Oct 2026)',/Nov[^–]*2025\s*–\s*Oct[^–]*2026/.test(line),line);
  await p.click('#go');await p.waitForSelector('#q',{timeout:5000}).catch(()=>{});
  ok('stale day file: the run starts',await p.locator('#q').count()===1);
  await c.close()}
 await b.close();
 const fails=res.filter(r=>r[0]==='FAIL').length,warns=res.filter(r=>r[0]==='WARN').length;
 console.log(`FAILS ${fails} of ${res.length} checks, ${warns} warnings. Screenshots in ${SHOTS}`);
 process.exit(fails?1:0);
})().catch(e=>{console.error(e);process.exit(2)});
