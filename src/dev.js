// Dev tools for Stockpile. scripts/build_page.py pastes this file at the
// /*__DEV__*/ marker in src/index.html to make dist/dev.html, so it runs inside
// the game's block scope and drives the real game functions (play, roundEnd,
// end, submit). dist/index.html never contains it.
// Toggle the panel with the ` key or the DEV tab.
{
// Wide screens: docked sidebar, open. Narrow screens: a small DEV tab, shut.
const WIDE=matchMedia('(min-width:1100px)');
const D={day:'',open:WIDE.matches};
// Dev runs never save scores: the real-player comparison stays clean.
realScores=async()=>null;
// Dev runs save and reopen the Daily run like the real page (keyed by the dev date). The Saved row
// in the panel shows what's stored and clears it.
// Date override: a different date gives that day's 5 categories.
const realToday=today;today=()=>D.day||realToday();
try{const q=new URLSearchParams(location.search).get('day');if(/^\d{4}-\d{2}-\d{2}$/.test(q||''))D.day=q}catch(e){}
document.title='DEV · '+document.title;
// Test hook for tests/play.cjs: run the real match() on any category (index into RAW), as if it were the
// current round. Returns {t: ticker} for a company, {ns: brand} for a no-stock brand, {ask: ticker} for a
// "Did you mean" near miss, or null.
// {ex: name} for one of the rule's own examples, which don't count.
window.devMatch=(k,q)=>{const p=RAW[k],its=p.items,ex=p.ex||[],r=match(q,[...its.map(it=>[...keys(it)]),...exKeys(p)],(p.no_stock||[]).map(norm),[...its.map(it=>it[0]),...ex.map(x=>x[1])]);
  return !r?null:r.i>=its.length?{ex:ex[r.i-its.length][0]}:r.ns!==undefined?{ns:p.no_stock[r.ns]}:r.nb?{ns:r.nb}:r.ask?{ask:its[r.i][0]}:{t:its[r.i][0]}};
// Type `name` into category k alone, over period pid, as a player would: what the page said and showed.
window.devPlay=(k,pid,name)=>{setRounds(cut([k],pid),pid);S=fresh();S.phase='play';play();$('q').value=name;submit();clearInterval(timer);
  return {chip:$('chips').textContent,msg:$('msg').textContent}};
// End the round devPlay started, as the clock would.
window.devEnd=()=>{stopClock();roundEnd()};
window.devNorm=norm;

const css=document.createElement('style');
css.textContent=`#dev{position:fixed;right:12px;bottom:12px;z-index:99;width:min(380px,calc(100vw - 24px));max-height:calc(100vh - 24px);display:flex;flex-direction:column;background:#1d1f24;color:#e8e8e8;font:12px/1.4 ui-monospace,Menlo,Consolas,monospace;box-shadow:0 6px 24px rgba(0,0,0,.4);border:2px solid #ff3df5}
#dev.shut{width:auto}#dev.shut>:not(.dh){display:none}
#dev .dh{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;background:#ff3df5;color:#111;font-weight:800;cursor:pointer;user-select:none}
#dev .db{padding:8px;overflow:auto;display:grid;gap:8px}
#dev .dr{display:flex;flex-wrap:wrap;gap:4px;align-items:center}
#dev .dr>b{width:52px;color:#9aa0aa;font-weight:600}
#dev button,#dev input{font:inherit;min-height:26px;padding:0 8px;border:1px solid #4a4f59;border-radius:3px;background:#2b2e35;color:#e8e8e8;box-shadow:none;text-transform:none;letter-spacing:0;transform:none}
#dev button:hover{border-color:#ff3df5}#dev button.on{background:#ff3df5;color:#111}
#dev input{width:9.5em}#dev input[type=number]{width:7em}
#dev .ds{color:#9aa0aa}
#dev table{width:100%;border-collapse:collapse}
#dev td{padding:2px 4px;border-top:1px solid #33363d;vertical-align:top;white-space:nowrap}
#dev td.n{white-space:normal}#dev td.r{text-align:right}
#dev tr.it{cursor:pointer}#dev tr.it:hover td{background:#2f333b}
#dev tr.got td{color:#6b7079;text-decoration:line-through}
#dev .up{color:#5fd38d}#dev .dn{color:#ff6b6b}#dev .al{color:#8a909a;font-size:11px}
#dev h4{margin:4px 0 0;font:inherit;font-weight:800;color:#ff3df5}
@media (min-width:1100px){#dev:not(.shut){top:0;right:0;bottom:0;width:400px;max-height:none;border-width:0 0 0 2px}body.devside{padding-right:400px}}
@media print{#dev{display:none}}`;
document.head.appendChild(css);
const P=document.createElement('div');P.id='dev';P.setAttribute('aria-label','Dev tools');document.body.appendChild(P);

const stopClock=()=>clearInterval(timer);
// Make sure a run (period and categories, for the mode picked on the intro) is loaded before jumping past it.
const ensure=()=>{if(!PROMPTS.length||S.phase==='intro'){DAY=today();begin();S.phase='play'}};
const goRound=k=>{stopClock();ensure();S.phase='play';S.i=k;play()};
const goEnd=()=>{stopClock();ensure();S.phase='end';end()};
const restart=()=>{stopClock();S=fresh();shown=START;$('bank').textContent=fmt(START);intro()};
const pickItem=i=>{if(S.phase!=='play'||!$('q'))return;$('q').value=PROMPTS[S.i].items[i][1];submit();if($('q'))$('q').focus()};
const where=()=>S.phase==='intro'?'intro':S.phase==='end'?'results':$('q')?`round ${S.i+1} playing`:`round ${S.i+1} recap`;

function answers(){
  if(S.phase==='intro'||!PROMPTS[S.i])return '<p class="ds">Start a round (or jump to one) to see its answers.</p>';
  const p=PROMPTS[S.i],mine=S.picks[S.i]||[],playing=!!$('q');
  const rows=p.items.map((it,i)=>[it,i,pnl(it)]).sort((a,b)=>b[2]-a[2]).map(([it,i,v])=>
    `<tr class="${playing&&!mine.includes(i)?'it':''}${mine.includes(i)?' got':''}" data-i="${i}" title="${playing?'Click to play this answer':''}">
     <td>${esc(it[0])}</td><td class="n">${esc(it[1])}${it[5]?' <span class="al">stretch</span>':''}${it[2].length?`<br><span class="al">${esc(it[2].join(', '))}</span>`:''}</td>
     <td class="r ${it[3]>=0?'up':'dn'}">${pct(it[3])}</td><td class="r">${it[4]}×</td><td class="r ${v>=0?'up':'dn'}">${sfmt(v)}</td></tr>`).join('');
  const gone=p.gone.length?`<h4>No prices for ${esc(p.y)} (${p.gone.length})</h4><p class="ds">${p.gone.map(it=>esc(it[1])).join(', ')}</p>`:'';
  const ns=p.no_stock.length?`<h4>No-stock brands (${p.no_stock.length})</h4><p class="ds">${p.no_stock.map(esc).join(', ')}</p>`:'';
  return `<h4>R${S.i+1} ${esc(p.q)}: ${p.items.length} answers${playing?' · click one to play it':''}</h4>
   <table><tbody>${rows}</tbody></table>${gone}${ns}`}

function render(){
  const n=PROMPTS.length||ROUNDS,cur=S.phase==='intro'?-1:S.phase==='end'?n:S.i;
  P.className=D.open?'':'shut';document.body.classList.toggle('devside',D.open);
  P.innerHTML=`<div class="dh" id="dvT" role="button" tabindex="0" aria-expanded="${D.open}"><span>DEV</span><span>${esc(where())} · ${fmt(S.bank)} · \` to ${D.open?'hide':'show'}</span></div>
  <div class="db">
   <div class="dr"><b>Go to</b><button data-a="intro" class="${cur<0?'on':''}">Intro</button>${Array.from({length:n},(_,k)=>`<button data-a="r" data-k="${k}" class="${cur===k?'on':''}">R${k+1}</button>`).join('')}<button data-a="end" class="${cur===n?'on':''}">Results</button></div>
   <div class="dr"><b>Round</b><button data-a="stop">Stop clock</button><button data-a="up">Time's up</button><button data-a="best">Play best 3</button><button data-a="all">Play all</button></div>
   <div class="dr"><b>Money</b><input type="number" id="dvB" value="${Math.round(S.bank)}" step="500" aria-label="Set money"><button data-a="bank">Set</button><button data-a="zero">Set $1</button></div>
   <div class="dr"><b>Day</b><input type="date" id="dvD" value="${esc(DAY||today())}" aria-label="Play as date"><button data-a="day">Use</button><button data-a="now">Today</button></div>
   <div class="dr"><b>Saved</b><button data-a="unsave">Clear saved day</button><span class="ds">${(()=>{try{const o=JSON.parse(localStorage.getItem('hr_daily')||'null');return o?esc(o.day)+' · '+fmt(o.bank):'nothing'}catch(e){return 'nothing'}})()}</span></div>
   <div class="dr"><b>Run</b><button data-a="restart">Restart</button><span class="ds">${esc(DAY||today())}${D.day?' (override)':''} · ${esc(MODE)} · ${esc(PER)}</span></div>
   <div>${answers()}</div>
  </div>`}

P.addEventListener('click',e=>{
  if(e.target.closest('#dvT')){D.open=!D.open;render();return}
  const tr=e.target.closest('tr.it');if(tr){pickItem(+tr.dataset.i);return}
  const b=e.target.closest('button[data-a]');if(!b)return;const a=b.dataset.a;
  if(a==='intro')restart();
  else if(a==='r')goRound(+b.dataset.k);
  else if(a==='end')goEnd();
  else if(a==='stop'){stopClock();toast('Clock stopped')}
  else if(a==='up'&&$('q')){stopClock();roundEnd()}
  else if((a==='best'||a==='all')&&$('q')){const p=PROMPTS[S.i],mine=S.picks[S.i];
    const order=p.items.map((it,i)=>[i,pnl(it)]).sort((x,y)=>y[1]-x[1]).map(x=>x[0]).filter(i=>!mine.includes(i));
    for(const i of a==='best'?order.slice(0,3):order){if(S.phase!=='play'||!$('q'))break;pickItem(i)}}
  else if(a==='bank'||a==='zero'){const v=a==='zero'?1:Math.round(+$('dvB').value);if(Number.isFinite(v)){S.bank=v;tick()}}
  else if(a==='day'){const v=$('dvD').value;if(v){D.day=v;restart()}}
  else if(a==='now'){D.day='';restart()}
  else if(a==='unsave'){try{localStorage.removeItem('hr_daily')}catch(e){}toast('Saved day cleared')}
  if(a!=='r'&&a!=='end'&&a!=='intro')render();
});
P.addEventListener('keydown',e=>{if(e.target.id==='dvT'&&(e.key==='Enter'||e.key===' ')){e.preventDefault();D.open=!D.open;render()}});
document.addEventListener('keydown',e=>{if(e.key==='`'&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();D.open=!D.open;render()}});
// Re-draw whenever the game redraws its stage or adds a pick.
// Only stage swaps and new picks count; the clock ticking does not.
let q=0;new MutationObserver(ms=>{if(q||!ms.some(m=>m.target.id==='stage'||m.target.id==='chips'))return;q=requestAnimationFrame(()=>{q=0;render()})}).observe($('stage'),{childList:true,subtree:true});
render();
}
