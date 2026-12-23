"""A running score of every confirmed breakout from the day tracking started.

Each one is written down the day it is seen, then followed under the same plan as the
backtest: buy the next open, stop under the last 10 days' low, target twice the risk,
out after 40 trading days. Ten random stocks bought the same morning are followed too.
GitHub keeps every version of the file, so the record can't be edited after the fact."""
import json
import zlib

import numpy as np

import pattern_stats as ps
from patterns import atr

START = "2026-12-22"


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def save(path, log):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(log, indent=1), encoding="utf-8")


def follow(s, i, dist):
    """Same rules as pattern_stats.trade, but also values a trade that is still open."""
    e, j = s.o[i], min(i + ps.HOLD, len(s.c))
    stop, tgt = e - dist, e + ps.TARGET * dist
    lo, hi = np.flatnonzero(s.l[i:j] <= stop), np.flatnonzero(s.h[i:j] > tgt)
    a, b = lo[0] if len(lo) else 999, hi[0] if len(hi) else 999
    if a == b == 999:
        x, px, why = j - 1, s.c[j - 1], "time" if i + ps.HOLD <= len(s.c) else "open"
    elif a <= b:
        x, px, why = i + a, min(stop, s.o[i + a]), "stop"
    else:
        x, px, why = i + b, tgt, "target"
    return float((px - e - ps.COST * (px + e)) / dist), why, x


def update(log, stocks, found, warnings=lambda x: []):
    """stocks hold finished days only. found is what the scanner sees now."""
    by, have = {s.sym: s for s in stocks}, {r["id"] for r in log}
    for x in found:
        q, s = x["q"], by.get(x["s"].sym)
        if x["stage"] != "Breakout" or q.repeat or not s:
            continue
        seen = str(s.d[q.hit])
        rid = f"{s.sym} {q.kind} {seen}"
        if seen >= START and rid not in have:
            log.append(dict(id=rid, sym=s.sym, kind=q.kind, seen=seen, trigger=round(float(q.trigger(q.hit)), 2),
                            close=round(float(s.c[q.hit]), 2), warnings=warnings(x), status="waiting"))
            have.add(rid)
    for r in log:
        s = by.get(r["sym"])
        if not s or r.get("settled"):
            continue
        i = int(np.searchsorted(s.d, np.datetime64(r["seen"]), "right"))
        if i >= len(s.c):
            continue                                        # the next open hasn't happened
        if "risk" not in r:                                 # first day in: fix the plan for good
            A = atr(s)[i - 1]
            dist = float(np.clip(s.o[i] - s.l[max(0, i - 10):i].min(), A, 4 * A))
            r.update(bought=str(s.d[i]), risk=dist / float(s.o[i]), twins=_twins(r["id"], s, i, dist / A, stocks))
        r["r"], r["status"], x = follow(s, i, r["risk"] * s.o[i])
        r["r"] = round(r["r"], 3)
        r.update(entry=round(float(s.o[i]), 2), stop=round(float(s.o[i] * (1 - r["risk"])), 2),
                 target=round(float(s.o[i] * (1 + ps.TARGET * r["risk"])), 2), days=int(x - i + 1), last=str(s.d[x]))
        rs = []
        for sym, risk in r["twins"]:
            t = by.get(sym)
            k = int(np.searchsorted(t.d, s.d[i])) if t else 0
            if t and k < len(t.d) and t.d[k] == s.d[i]:
                rs.append(follow(t, k, risk * t.o[k])[0])
        r["random_r"] = round(float(np.mean(rs)), 3) if rs else None
        r["settled"] = i + ps.HOLD <= len(s.c)              # the random stocks run for the full 40 days too
    return log


def _twins(rid, s, i, risk_atrs, stocks):
    rng, out = np.random.default_rng(zlib.crc32(rid.encode())), []
    for m in rng.permutation(len(stocks)):
        t = stocks[m]
        k = int(np.searchsorted(t.d, s.d[i]))
        if t.sym == s.sym or k < 25 or k >= len(t.d) or t.d[k] != s.d[i]:
            continue
        a = atr(t)[k - 1]
        if a < ps.QUIET * t.c[k - 1]:
            continue
        out.append([t.sym, float(risk_atrs * a / t.o[k])])
        if len(out) == ps.TWINS:
            break
    return out


def summary(log):
    """Open trades count at today's price. Scoring only the closed ones would mislead,
    because stops are hit sooner than targets."""
    inn = [r for r in log if r.get("random_r") is not None]
    mean = lambda v: round(float(np.mean(v)), 3) if v else None
    return dict(start=START, waiting=sum(r["status"] == "waiting" for r in log), n=len(inn),
                open=sum(r["status"] == "open" for r in inn), targets=sum(r["status"] == "target" for r in inn),
                stops=sum(r["status"] == "stop" for r in inn), r=mean([r["r"] for r in inn]),
                random_r=mean([r["random_r"] for r in inn]))
