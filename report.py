"""Writes one self-contained HTML page. No internet needed to open it."""
import json

import numpy as np

HEAD = {"pass": "✓", "maybe": "?", "fail": "✕", "thin": "–"}


def _clean(s):
    return {k: (None if v is None else round(float(v), 4)) for k, v in s.items()}


def build(results, days, skipped, cut, args, looks, alpha):
    names = [n for n in results if "control" not in n]
    ok = [n for n in names if results[n]["code"] == "pass"]
    control_bad = results["Coin flip (control)"]["code"] == "pass"
    if control_bad:
        head = "Don't trust this run"
        sub = "Random entries came out profitable, so something is wrong with the data."
    elif ok:
        head = f"{len(ok)} of {len(names)} setups survived"
        sub = f"{', '.join(ok)} made money after costs on days it had never seen."
    else:
        head = f"0 of {len(names)} setups survived"
        sub = "None of them showed a reliable edge after costs on days they had never seen."
    if args.sample:
        sub += " This is made-up random data, so zero is the right answer."

    items = []
    for n, r in results.items():
        daily = np.zeros(len(days))
        for t in r["trades"]:
            daily[t["k"]] += t["r"]
        items.append(dict(
            name=n, code=r["code"], label=r["label"], icon=HEAD[r["code"]], thesis=r["thesis"], dead=r["dead"],
            params=", ".join(f"{k.replace('_', ' ')} {v}" for k, v in r["params"].items()).replace("target r", "target R"),
            tried=r["tried"], train=_clean(r["train"]), hold=_clean(r["hold"]),
            sides={k: _clean(v) for k, v in r["sides"].items()}, years={str(k): _clean(v) for k, v in r["years"].items()},
            eq=[round(float(x), 2) for x in np.cumsum(daily)]))
    payload = dict(items=items, dates=[str(d.date) for d in days], cut=cut)
    source = "Made-up random data" if args.sample else f"{args.symbol} from {args.csv or 'Alpaca'}"
    facts = [source, f"{days[0].date:%b %Y} to {days[-1].date:%b %Y}", f"{len(days):,} days",
             f"${args.cost:g} per share cost each way"]
    if skipped:
        facts.append(f"{len(skipped)} incomplete days skipped")
    vals = {"HEAD": head, "SUB": sub, "FACTS": " · ".join(facts), "CONF": f"{100 * (1 - alpha):.1f}",
            "TUNE": f"{days[0].date:%b %Y} to {days[cut - 1].date:%b %Y}",
            "HOLD": f"{days[cut].date:%b %Y} to {days[-1].date:%b %Y}",
            "LOOKS": "once" if looks == 1 else f"{looks} times with different rules, so the bar has been raised",
            "SYMBOL": "" if args.sample else args.symbol,
            "DATA": json.dumps(payload).replace("<", "\\u003c")}
    page = PAGE
    for k, v in vals.items():
        page = page.replace(f"@@{k}@@", v)
    return page


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SPY backtest lab</title>
<style>
:root{color-scheme:light;--page:#f9f9f9;--card:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;--s1:#257de0;--s1soft:#b6d5f8;
--pass:#0aac23;--maybe:#fbb315;--fail:#dc3c3d;--thin:#c2c2c2}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0b0b0b;--card:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--s1:#338ced;--s1soft:#1757ac;--thin:#474747}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:860px;margin:0 auto;padding:28px 16px 56px}
h1{font-size:30px;line-height:1.15;margin:0 0 8px;letter-spacing:-.01em;text-wrap:balance}
h2{font-size:19px;margin:36px 0 4px}h3{font-size:17px;margin:0}
p{margin:0 0 8px;max-width:66ch}.mute{color:var(--ink2);font-size:14px}
.card{background:var(--card);border:1px solid var(--grid);border-radius:10px;padding:16px;margin-top:12px}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.badge{display:inline-flex;align-items:center;gap:7px;font-size:14px;font-weight:600;white-space:nowrap}
.badge i{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;font:700 12px/1 system-ui;color:#fff}
.pass i{background:var(--pass)}.fail i{background:var(--fail)}.maybe i{background:var(--maybe);color:#0b0b0b}.thin i{background:var(--thin);color:var(--ink)}
.nums{display:grid;grid-template-columns:repeat(auto-fit,minmax(112px,1fr));gap:12px;margin:14px 0 6px}
.nums b{display:block;font-size:22px;line-height:1.2;font-weight:600}.nums span{font-size:13px;color:var(--ink2)}
svg{display:block;width:100%;overflow:visible;touch-action:pan-y}svg text{fill:var(--ink2);font-size:12px;font-family:inherit}
svg .nm{fill:var(--ink);font-size:14px}
.chart{position:relative;margin-top:10px}
.tip{position:absolute;pointer-events:none;background:var(--ink);color:var(--page);font-size:13px;line-height:1.35;padding:6px 9px;border-radius:6px;white-space:nowrap;opacity:0;top:0}
details{margin-top:10px}summary{cursor:pointer;font-size:14px;color:var(--ink2);padding:6px 0}
.scroll{overflow-x:auto}table{border-collapse:collapse;font-size:14px;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:6px 10px;border-bottom:1px solid var(--grid);white-space:nowrap}th{font-weight:500;color:var(--ink2)}
th:first-child,td:first-child{text-align:left;padding-left:0}
li{margin-bottom:6px;max-width:66ch}ul{padding-left:20px}
:focus-visible{outline:2px solid var(--s1);outline-offset:2px}
</style></head><body><main>
<h1>@@HEAD@@</h1><p>@@SUB@@</p><p class="mute">@@FACTS@@</p>

<h2>Average result per trade</h2>
<p class="mute">Unseen days only, after costs. 1R is the amount risked on the trade. The bar shows how far luck alone could move the number. A setup survives only if its whole bar is right of zero.</p>
<div class="card"><div class="chart" id="range"></div></div>

<h2>Each setup</h2><div id="cards"></div>

<h2>How it was judged</h2>
<ul><li>Settings were picked on @@TUNE@@, then judged on @@HOLD@@.</li>
<li>The unseen days have been looked at @@LOOKS@@. The bars use @@CONF@@% confidence.</li>
<li>Fewer than 100 trades on unseen days counts as too few to judge.</li>
<li>Entry is the next minute's open after the signal. If stop and target hit in the same minute, the stop counts.</li>
<li>Results are for shares. Options add time decay and wider spreads, so a setup that survives here can still lose on 0DTE.</li>
<li>Past results don't guarantee future ones, and this isn't financial advice.</li></ul>
</main>
<script>
const D=@@DATA@@,$=(t,a={},p)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const k in a)e.setAttribute(k,a[k]);p&&p.append(e);return e},
R=(x,d=2)=>x==null?'–':(x>0?'+':x<0?'−':'')+Math.abs(x).toFixed(d)+'R',P=x=>x==null?'–':Math.round(x*100)+'%',
txt=(s,x,y,t,a={})=>{const e=$('text',{x,y,...a},s);e.textContent=t;return e},
step=(span,n)=>{const r=span/n,p=10**Math.floor(Math.log10(r));return [1,2,5,10].map(k=>k*p).find(k=>k>=r)},
V=(c,v,w=2)=>({style:`${c}:var(${v})`,'stroke-width':w});
function tipFor(box){const t=document.createElement('div');t.className='tip';box.append(t);return{show(html,x,y){t.innerHTML=html;t.style.opacity=1;t.style.left=Math.max(0,Math.min(x-t.offsetWidth/2,box.clientWidth-t.offsetWidth))+'px';t.style.top=(y-t.offsetHeight-8)+'px'},hide(){t.style.opacity=0}}}

function range(){const box=document.getElementById('range');box.innerHTML='';const it=D.items.filter(i=>i.hold.n>1),W=box.clientWidth,rh=54,H=it.length*rh+26;
 if(!it.length){box.textContent='No trades on unseen days.';return}
 const s=$('svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':'Average R per trade with uncertainty, one row per setup'},box),tip=tipFor(box);
 let a=Math.min(0,...it.map(i=>i.hold.lo)),b=Math.max(0,...it.map(i=>i.hold.hi));const pad=(b-a)*.06;a-=pad;b+=pad;const x=v=>8+(v-a)/(b-a)*(W-16),st=step(b-a,W<500?4:7);
 for(let v=Math.ceil(a/st)*st;v<=b;v+=st){const z=Math.abs(v)<1e-9;$('line',{x1:x(v),x2:x(v),y1:0,y2:H-22,...V('stroke',z?'--ink2':'--grid',1)},s);txt(s,x(v),H-6,z?'0':R(v),{'text-anchor':'middle'})}
 it.forEach((i,n)=>{const y=n*rh+38,h=i.hold;txt(s,8,y-18,i.name,{class:'nm',style:'paint-order:stroke;stroke:var(--card);stroke-width:4px'});
  $('line',{x1:x(h.lo),x2:x(h.hi),y1:y,y2:y,'stroke-linecap':'round',...V('stroke','--s1soft',6)},s);
  $('circle',{cx:x(h.exp),cy:y,r:6,style:'fill:var(--s1);stroke:var(--card)','stroke-width':2},s);
  const q=$('rect',{x:0,y:n*rh,width:W,height:rh,fill:'transparent',tabindex:0,'aria-label':`${i.name}: ${R(h.exp,3)}, range ${R(h.lo,3)} to ${R(h.hi,3)}`},s),
  f=()=>tip.show(`<b>${R(h.exp,3)}</b> per trade<br>${R(h.lo,3)} to ${R(h.hi,3)}<br>${h.n} trades`,x(h.exp),y);
  q.onpointerenter=q.onclick=q.onfocus=f;q.onpointerleave=q.onblur=()=>tip.hide()})}

function curve(box,i){box.innerHTML='';const W=box.clientWidth,H=170,L=44,B=20,s=$('svg',{viewBox:`0 0 ${W} ${H}`,height:H,role:'img','aria-label':'Running total of R for '+i.name},box),tip=tipFor(box);
 const e=i.eq,n=e.length;let a=Math.min(0,...e),b=Math.max(0,...e);if(a==b)b=1;const x=k=>L+k/(n-1)*(W-L-6),y=v=>8+(b-v)/(b-a)*(H-B-14),st=step(b-a,4);
 for(let v=Math.ceil(a/st)*st;v<=b+1e-9;v+=st){const z=Math.abs(v)<1e-9;$('line',{x1:L,x2:W-6,y1:y(v),y2:y(v),...V('stroke',z?'--axis':'--grid',1)},s);txt(s,L-6,y(v)+4,z?'0':R(v,st<1?1:0),{'text-anchor':'end'})}
 $('rect',{x:x(D.cut),y:4,width:W-6-x(D.cut),height:H-B-6,style:'fill:var(--s1);opacity:.08'},s);
 const path=(f,t)=>{let d='';for(let k=f;k<=t;k++)d+=(k==f?'M':'L')+x(k).toFixed(1)+' '+y(e[k]).toFixed(1);return d};
 $('path',{d:path(0,D.cut),fill:'none','stroke-linejoin':'round',...V('stroke','--axis')},s);$('path',{d:path(D.cut,n-1),fill:'none','stroke-linejoin':'round',...V('stroke','--s1')},s);
 txt(s,L,H-3,'Tuning');txt(s,W-6,H-3,'Unseen days',{'text-anchor':'end'});
 const g=$('g',{style:'opacity:0'},s),l=$('line',{y1:4,y2:H-B,...V('stroke','--ink2',1)},g),c=$('circle',{r:4,style:'fill:var(--ink);stroke:var(--card)','stroke-width':2},g);
 s.onpointermove=s.onpointerdown=v=>{const p=v.clientX-s.getBoundingClientRect().left,k=Math.max(0,Math.min(n-1,Math.round((p-L)/(W-L-6)*(n-1))));g.style.opacity=1;l.setAttribute('x1',x(k));l.setAttribute('x2',x(k));c.setAttribute('cx',x(k));c.setAttribute('cy',y(e[k]));tip.show(`<b>${R(e[k],1)}</b> total<br>${D.dates[k]}`,x(k),y(e[k]))};
 s.onpointerleave=()=>{g.style.opacity=0;tip.hide()}}

const row=(n,s)=>`<tr><td>${n}</td><td>${s.n||0}</td><td>${P(s.win)}</td><td>${R(s.gross,3)}</td><td>${R(s.exp,3)}</td><td>${s.pf==null?'–':s.pf.toFixed(2)}</td><td>${s.dd==null?'–':s.dd.toFixed(1)+'R'}</td><td>${s.streak??'–'}</td></tr>`;
const cards=document.getElementById('cards');
D.items.forEach(i=>{const c=document.createElement('section'),h=i.hold;c.className='card';c.innerHTML=`<div class="top"><h3>${i.name}</h3><span class="badge ${i.code}"><i>${i.icon}</i>${i.label}</span></div>
<p style="margin-top:8px">${i.thesis}</p><p class="mute"><b>Wrong if:</b> ${i.dead}</p>
<div class="nums"><div><b>${R(h.exp,3)}</b><span>per trade</span></div><div><b>${P(h.win)}</b><span>win rate</span></div><div><b>${h.dd==null?'–':h.dd.toFixed(1)+'R'}</b><span>worst drawdown</span></div><div><b>${h.n}</b><span>trades</span></div></div>
<p class="mute">Unseen days, after costs. Best of ${i.tried} versions: ${i.params}.</p><div class="chart"></div>
<details><summary>All the numbers</summary><div class="scroll"><table><tr><th></th><th>Trades</th><th>Wins</th><th>Before costs</th><th>After costs</th><th>Profit factor</th><th>Drawdown</th><th>Losing streak</th></tr>
${row('Tuning days',i.train)}${row('Unseen days',h)}${Object.entries(i.sides).map(([k,v])=>row('Unseen, '+k.toLowerCase(),v)).join('')}${Object.entries(i.years).map(([k,v])=>row(k,v)).join('')}</table></div></details>`;cards.append(c)});
const sym='@@SYMBOL@@';if(sym)document.title=sym+' backtest lab';
const draw=()=>{range();document.querySelectorAll('#cards .chart').forEach((b,k)=>curve(b,D.items[k]))};draw();let w=innerWidth;addEventListener('resize',()=>{if(innerWidth!=w){w=innerWidth;draw()}});
</script></body></html>
"""
