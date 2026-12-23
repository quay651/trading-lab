"""The pattern page: what the scanner sees today, and how each pattern has really done."""
import json

import numpy as np

from patterns import PATTERNS

ORDER = {"Live": 0, "Breakout": 1, "Close": 2, "Forming": 3}
LABEL = {"Live": "Above trigger now", "Breakout": "Breakout confirmed", "Close": "Close to breaking out", "Forming": "Still forming"}
ICON = {"pass": "✓", "maybe": "?", "fail": "✕", "thin": "–"}
MAX = 40      # charts drawn per stage


def _card(x, sc):
    s, q, n = x["s"], x["q"], len(x["s"].c) - 1
    a = max(0, min(q.start - 12, n - 90))
    end = n + 4
    lines = []
    for ln in q.lines:
        pts = [(i, p) if i is not None else (end, p(end)) for i, p in ln]
        lines.append([[int(i - a), round(float(p), 2)] for i, p in pts])
    curve = [[int(i - a), round(float(p), 2)] for i, p in q.curve]
    if curve:
        b = q.curve[2][0]
        m = b + int(np.argmin(s.l[b:]))
        curve.append([int(m - a), round(float(s.l[m]), 2)])
    trig, dead, c = q.trigger(n), q.invalid(n), s.c[n]
    info = PATTERNS[q.kind]
    if x["stage"] == "Breakout":
        when = f"Closed above {info['trig']} on {s.d[q.hit].astype(object):%b} {s.d[q.hit].astype(object).day}. Trigger was {q.trigger(q.hit):,.2f}."
    elif x["stage"] == "Live":
        when = f"Trading above {trig:,.2f}, {info['trig']}, right now. Not confirmed until the day closes above it."
    else:
        when = f"A daily close above {trig:,.2f}, {info['trig']}. That's {trig / c - 1:.1%} away."
    r = lambda v: [round(float(k), 2) for k in v[a:]]
    return dict(sym=s.sym, name=s.name if s.name != s.sym else "", kind=q.kind, stage=x["stage"], label=LABEL[x["stage"]], close=round(float(c), 2),
                when=when, dead=f"A daily close below {dead:,.2f}.", notes=q.notes, code=sc[q.kind]["code"], verdict=sc[q.kind]["label"],
                trig=round(float(q.trigger(q.hit) if q.hit >= 0 else trig), 2), hit=int(q.hit - a) if q.hit >= 0 else None,
                d=[str(k) for k in s.d[a:]], o=r(s.o), h=r(s.h), l=r(s.l), c=r(s.c), v=[int(k) for k in s.v[a:]], lines=lines, curve=curve)


def build(found, scores, stocks, source, span, sample, clock="", held=None):
    found = sorted(found, key=lambda x: (ORDER[x["stage"]], abs(x["gap"])))
    count = {k: sum(x["stage"] == k for x in found) for k in ORDER}
    cards = []
    for k in ORDER:
        cards += [_card(x, scores) for x in [x for x in found if x["stage"] == k][:MAX]]
    last = max(s.d[-1] for s in stocks).astype(object)
    ok = [k for k in PATTERNS if scores[k]["code"] == "pass"]
    sub = (f"{' and '.join(ok)} beat random entries in the backtest." if ok else
           "No pattern reliably beat random entries in the backtest, so treat these as places to look, not trades.")
    if sample:
        sub += " This run uses made-up prices."
    if held and clock:
        sub += f" In the backtest, {held:.0%} of stocks that crossed a trigger during the day also closed above it."
    rows = [dict(kind=k, icon=ICON[scores[k]["code"]], seen=v["seen"], thesis=v["thesis"], **scores[k]) for k, v in PATTERNS.items()]
    more = [f"{count[k] - MAX} more {LABEL[k].lower()}" for k in ORDER if count[k] > MAX]
    vals = dict(HEAD=f"{len(found)} pattern{'' if len(found) == 1 else 's'} on {len(stocks)} stocks", SUB=sub,
                FACTS=f"{source} · through {last:%b} {last.day}, {last.year}{clock} · backtest {span}",
                MORE=("Not drawn: " + ", ".join(more) + ". All are in patterns_today.csv.") if more else "",
                DATA=json.dumps(dict(cards=cards, rows=rows, count=count, labels={k: v for k, v in LABEL.items() if clock or k != "Live"}), default=lambda v: v.item()).replace("<", "\\u003c"))
    page = PAGE
    for k, v in vals.items():
        page = page.replace(f"@@{k}@@", v)
    return page


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pattern scanner</title>
<style>
:root{color-scheme:light;--page:#f9f9f9;--card:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;--s1:#257de0;--s1soft:#b6d5f8;--s2:#f47230;--down:#9a9a9a;
--pass:#0aac23;--maybe:#fbb315;--fail:#dc3c3d;--thin:#c2c2c2}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0b0b0b;--card:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--s1:#338ced;--s1soft:#1757ac;--s2:#e76624;--down:#7d7d7d;--thin:#474747}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:860px;margin:0 auto;padding:28px 16px 56px}
h1{font-size:30px;line-height:1.15;margin:0 0 8px;letter-spacing:-.01em}h2{font-size:19px;margin:36px 0 4px}h3{font-size:18px;margin:0}
p{margin:0 0 8px;max-width:66ch}.mute{color:var(--ink2);font-size:14px}
.card{background:var(--card);border:1px solid var(--grid);border-radius:10px;padding:16px;margin-top:12px}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:4px 12px;flex-wrap:wrap}
.stage{font-size:14px;font-weight:600}.Forming{color:var(--ink2)}
.badge{display:inline-flex;align-items:center;gap:7px;font-size:14px;font-weight:600;white-space:nowrap}
.badge i{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;font:700 12px/1 system-ui;color:#fff}
.pass i{background:var(--pass)}.fail i{background:var(--fail)}.maybe i{background:var(--maybe);color:#0b0b0b}.thin i{background:var(--thin);color:var(--ink)}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 4px}
button,select{font:inherit;font-size:14px;color:var(--ink);background:var(--card);border:1px solid var(--axis);border-radius:8px;padding:8px 12px;min-height:40px;cursor:pointer}
button[aria-pressed=true]{background:var(--ink);color:var(--page);border-color:var(--ink)}
dl{margin:12px 0 0;display:grid;grid-template-columns:auto 1fr;gap:4px 12px;font-size:15px}dt{color:var(--ink2)}dd{margin:0}
svg{display:block;width:100%;overflow:visible;touch-action:pan-y}svg text{fill:var(--ink2);font-size:12px;font-family:inherit}svg .nm{fill:var(--ink);font-size:14px}
.chart{position:relative;margin-top:10px}
.tip{position:absolute;pointer-events:none;background:var(--ink);color:var(--page);font-size:13px;line-height:1.35;padding:6px 9px;border-radius:6px;white-space:nowrap;opacity:0;top:0}
.scroll{overflow-x:auto}table{border-collapse:collapse;font-size:14px;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:6px 10px;border-bottom:1px solid var(--grid);white-space:nowrap}th{font-weight:500;color:var(--ink2)}th:first-child,td:first-child{text-align:left;padding-left:0}
details{margin-top:8px}summary{cursor:pointer;font-size:14px;color:var(--ink2);padding:6px 0}
li{margin-bottom:6px;max-width:66ch}ul{padding-left:20px}:focus-visible{outline:2px solid var(--s1);outline-offset:2px}
</style></head><body><main>
<h1>@@HEAD@@</h1><p>@@SUB@@</p><p class="mute">@@FACTS@@</p>
<div class="filters" id="filters"></div><div id="cards"></div><p class="mute" style="margin-top:12px">@@MORE@@</p>

<h2>Do these patterns work?</h2>
<p class="mute">Average result per trade compared with buying random stocks the same morning under the same plan. 1R is the amount risked. The bar shows how far luck could move the number. A pattern beats random only if its whole bar is right of zero.</p>
<div class="card"><div class="chart" id="range"></div>
<details><summary>All the numbers</summary><div id="tables"></div></details></div>

<h2>How it was tested</h2>
<ul><li>Every breakout is bought at the next open, with a stop under the last 10 days' low, a target of twice the risk, and an exit after 40 trading days.</li>
<li>The rules are fixed textbook versions. Nothing was tuned to make the past look good.</li>
<li>Each trade costs 0.05% on the way in and again on the way out.</li>
<li>The stocks are chosen from a member list, so companies that failed or were dropped can be missing. Comparing with random stocks from the same list removes most of that bias, not all.</li>
<li>Past results don't guarantee future ones, and this isn't financial advice.</li></ul>
</main>
<script>
const D=@@DATA@@,$=(t,a={},p)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const k in a)e.setAttribute(k,a[k]);p&&p.append(e);return e},
R=(x,d=2)=>x==null?'–':(x>0?'+':x<0?'−':'')+Math.abs(x).toFixed(d)+'R',P=x=>x==null?'–':Math.round(x*100)+'%',
esc=s=>String(s).replace(/[&<>"]/g,c=>'&#'+c.charCodeAt()+';'),
txt=(s,x,y,t,a={})=>{const e=$('text',{x,y,...a},s);e.textContent=t;return e},
step=(span,n)=>{const r=span/n,p=10**Math.floor(Math.log10(r));return [1,2,5,10].map(k=>k*p).find(k=>k>=r)},
day=s=>new Date(s+'T12:00').toLocaleDateString('en-US',{month:'short',day:'numeric'});
function tipFor(box){const t=document.createElement('div');t.className='tip';box.append(t);return{show(h,x,y){t.innerHTML=h;t.style.opacity=1;t.style.left=Math.max(0,Math.min(x-t.offsetWidth/2,box.clientWidth-t.offsetWidth))+'px';t.style.top=(y-t.offsetHeight-8)+'px'},hide(){t.style.opacity=0}}}

function candles(box,q){box.innerHTML='';const W=box.clientWidth,H=W<500?250:310,VH=34,T=10,n=q.c.length,s=$('svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':`${q.sym} daily chart with ${q.kind} drawn on it`},box),tip=tipFor(box);
 const all=[...q.h,...q.l,q.trig],pad=(Math.max(...all)-Math.min(...all))*.04,hi=Math.max(...all)+pad,lo=Math.min(...all)-pad,pw=W-48,bw=pw/(n+4),x=i=>(i+.5)*bw,B=H-20-VH-8,y=v=>T+(hi-v)/(hi-lo)*(B-T),st=step(hi-lo,4),vm=Math.max(...q.v);
 for(let v=Math.ceil(lo/st)*st;v<=hi;v+=st){$('line',{x1:0,x2:pw,y1:y(v),y2:y(v),style:'stroke:var(--grid)'},s);if(Math.abs(y(v)-y(q.trig))>15)txt(s,pw+6,y(v)+4,v.toFixed(st<1?2:0))}
 for(let i=0,m='',lx=-99;i<n;i++){const k=q.d[i].slice(0,7);if(k!=m){if(m&&x(i)-lx>44&&x(i)<pw-24){txt(s,x(i),H-4,new Date(q.d[i]+'T12:00').toLocaleDateString('en-US',{month:'short'}));lx=x(i)}m=k}}
 for(let i=0;i<n;i++){const up=q.c[i]>=q.o[i],c=up?'var(--s1)':'var(--down)',w=Math.max(1,bw*.66),t=y(Math.max(q.o[i],q.c[i]));
  $('line',{x1:x(i),x2:x(i),y1:y(q.h[i]),y2:y(q.l[i]),style:'stroke:'+c},s);$('rect',{x:x(i)-w/2,width:w,y:t,height:Math.max(1,y(Math.min(q.o[i],q.c[i]))-t),style:'fill:'+c},s);
  const vh=q.v[i]/vm*VH;$('rect',{x:x(i)-w/2,width:w,y:H-20-vh,height:vh,style:'fill:var(--axis)'},s)}
 const id='k'+Math.random().toString(36).slice(2),cp=$('clipPath',{id},s);$('rect',{x:0,y:0,width:pw,height:B+4},cp);
 const g=$('g',{'clip-path':`url(#${id})`,fill:'none','stroke-width':2.5,'stroke-linejoin':'round','stroke-linecap':'round',style:'stroke:var(--s2)'},s);
 q.lines.forEach(l=>$('path',{d:l.map((p,i)=>(i?'L':'M')+x(p[0])+' '+y(p[1])).join('')},g));
 if(q.curve.length){const [a,b,c,h]=q.curve.map(p=>[x(p[0]),y(p[1])]);$('path',{d:`M${a}C${a[0]+(b[0]-a[0])*.35} ${b[1]} ${a[0]+(b[0]-a[0])*.6} ${b[1]} ${b}C${c[0]-(c[0]-b[0])*.6} ${b[1]} ${c[0]-(c[0]-b[0])*.35} ${b[1]} ${c}L${h}`},g)}
 if(q.hit!=null)$('circle',{cx:x(q.hit),cy:y((q.o[q.hit]+q.c[q.hit])/2),r:13,fill:'none','stroke-width':2,style:'stroke:var(--ink)'},s);
 txt(s,pw+6,y(q.trig)+4,q.trig.toFixed(2),{style:'fill:var(--ink);font-weight:600'});
 const cr=$('line',{y1:T,y2:H-20,style:'stroke:var(--ink2);opacity:0'},s);
 s.onpointermove=s.onpointerdown=e=>{const i=Math.max(0,Math.min(n-1,Math.floor((e.clientX-s.getBoundingClientRect().left)/bw)));cr.setAttribute('x1',x(i));cr.setAttribute('x2',x(i));cr.style.opacity=.6;tip.show(`<b>${q.c[i].toFixed(2)}</b> ${day(q.d[i])}<br>High ${q.h[i].toFixed(2)}, low ${q.l[i].toFixed(2)}`,x(i),y(q.h[i]))};
 s.onpointerleave=()=>{cr.style.opacity=0;tip.hide()}}

function range(){const box=document.getElementById('range');box.innerHTML='';const it=D.rows.filter(i=>i.n>1),W=box.clientWidth,rh=54,H=it.length*rh+26;if(!it.length){box.textContent='No finished trades.';return}
 const s=$('svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':'Average R per trade versus random entries, one row per pattern'},box),tip=tipFor(box);
 let a=Math.min(0,...it.map(i=>i.lo)),b=Math.max(0,...it.map(i=>i.hi));const pad=(b-a)*.06;a-=pad;b+=pad;const x=v=>8+(v-a)/(b-a)*(W-16),st=step(b-a,W<500?4:7);
 for(let v=Math.ceil(a/st)*st;v<=b;v+=st){const z=Math.abs(v)<1e-9;$('line',{x1:x(v),x2:x(v),y1:0,y2:H-22,style:`stroke:var(${z?'--ink2':'--grid'})`},s);txt(s,x(v),H-6,z?'Same as random':R(v),{'text-anchor':'middle'})}
 it.forEach((i,n)=>{const y=n*rh+38;txt(s,8,y-18,i.kind,{class:'nm',style:'paint-order:stroke;stroke:var(--card);stroke-width:4px'});txt(s,W-8,y-18,i.label,{class:'nm','text-anchor':'end',style:'paint-order:stroke;stroke:var(--card);stroke-width:4px'});
  $('line',{x1:x(i.lo),x2:x(i.hi),y1:y,y2:y,'stroke-width':6,'stroke-linecap':'round',style:'stroke:var(--s1soft)'},s);$('circle',{cx:x(i.edge),cy:y,r:6,'stroke-width':2,style:'fill:var(--s1);stroke:var(--card)'},s);
  const q=$('rect',{x:0,y:n*rh,width:W,height:rh,fill:'transparent',tabindex:0,'aria-label':`${i.kind}: ${R(i.edge,3)} versus random`},s),f=()=>tip.show(`<b>${R(i.edge,3)}</b> vs random<br>${R(i.lo,3)} to ${R(i.hi,3)}<br>${i.n} trades`,x(i.edge),y);q.onpointerenter=q.onclick=q.onfocus=f;q.onpointerleave=q.onblur=()=>tip.hide()})}

const row=(n,s)=>`<tr><td>${n}</td><td>${s.n}</td><td>${P(s.hit)}</td><td>${P(s.random_hit)}</td><td>${R(s.r,3)}</td><td>${R(s.random_r,3)}</td><td>${R(s.edge,3)}</td></tr>`;
document.getElementById('tables').innerHTML=D.rows.map(i=>`<div class="top" style="margin-top:16px"><h3>${i.kind}</h3><span class="badge ${i.code}"><i>${i.icon}</i>${i.label}</span></div><p class="mute" style="margin-top:6px">${i.seen} ${i.thesis}</p><div class="scroll"><table><tr><th></th><th>Trades</th><th>Hit target</th><th>Random hit</th><th>Per trade</th><th>Random</th><th>Difference</th></tr>${row('All breakouts',i)}${Object.entries(i.parts||{}).map(([k,v])=>row(k,v)).join('')}</table></div>`).join('');

let stage='',kind='';const box=document.getElementById('cards'),F=document.getElementById('filters'),els=[];
D.cards.forEach(q=>{const c=document.createElement('section');c.className='card';c.innerHTML=`<div class="top"><h3>${esc(q.sym)} <span class="mute" style="font-weight:400">${esc(q.name)}</span></h3><span class="stage ${q.stage}">${q.label}</span></div>
<p style="margin:2px 0 0">${q.kind} · ${q.close.toFixed(2)}</p><div class="chart"></div>
<dl><dt>${q.stage=='Breakout'?'Triggered':'Trigger'}</dt><dd>${q.when}</dd><dt>Wrong if</dt><dd>${q.dead}</dd>${q.notes.length?`<dt>Watch</dt><dd>${q.notes.join(' ')}</dd>`:''}<dt>Record</dt><dd>${q.verdict}${q.code=='fail'?' over random entries':''}.</dd></dl>`;box.append(c);els.push({c,q,done:0})});
const none=document.createElement('p');none.className='card';none.textContent='Nothing matches.';box.append(none);
const io=new IntersectionObserver(es=>es.forEach(e=>{const i=els.find(k=>k.c==e.target);if(e.isIntersecting&&!i.done){i.done=1;candles(i.c.querySelector('.chart'),i.q)}}),{rootMargin:'600px'});
els.forEach(i=>{i.c.querySelector('.chart').style.minHeight=(innerWidth<560?250:310)+'px';io.observe(i.c)});
function show(){let k=0;els.forEach(i=>{const v=(!stage||i.q.stage==stage)&&(!kind||i.q.kind==kind);i.c.hidden=!v;k+=v});none.hidden=k>0;F.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.value==stage))}
[['','All'],...Object.entries(D.labels)].forEach(([v,t])=>{const b=document.createElement('button');b.value=v;b.textContent=t+(v?' '+D.count[v]:'');b.onclick=()=>{stage=v;show()};F.append(b)});
const sel=document.createElement('select');sel.setAttribute('aria-label','Pattern');sel.innerHTML='<option value="">Every pattern</option>'+D.rows.map(r=>`<option>${r.kind}</option>`).join('');sel.onchange=()=>{kind=sel.value;show()};F.append(sel);
show();range();let w=innerWidth;addEventListener('resize',()=>{if(innerWidth!=w){w=innerWidth;range();els.forEach(i=>i.done&&!i.c.hidden&&candles(i.c.querySelector('.chart'),i.q))}});
</script></body></html>
"""
