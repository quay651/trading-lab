"""Does a breakout do better than buying a random stock on the same day?

Every breakout gets the same plan: buy the next open, stop under the last 10 days' low
(kept between 1 and 4 ATRs away), take profit at 2R, get out after 40 days.
Its result is compared with random stocks bought the same morning under the same plan.
That cancels out a rising market, and most of the bias from testing on today's
S&P 500 members, who are in the index because they did well."""
from statistics import NormalDist

import numpy as np

from patterns import PATTERNS, find

HOLD, TARGET, COST, TWINS = 40, 2.0, 0.0005, 10
QUIET = 0.002      # a stock moving under 0.2% a day (a buyout waiting to close) can't be traded this way


def trade(s, i, stop_dist, cost=COST):
    """Buy at bar i's open. Returns (R after costs, how it ended), or None if it isn't finished."""
    j = i + HOLD
    if j > len(s.c):
        return None
    e = s.o[i]
    stop, tgt = e - stop_dist, e + TARGET * stop_dist
    lo, hi = np.flatnonzero(s.l[i:j] <= stop), np.flatnonzero(s.h[i:j] > tgt)
    a, b = lo[0] if len(lo) else 999, hi[0] if len(hi) else 999
    if a == b == 999:
        px, why = s.c[j - 1], "time"
    elif a <= b:
        px, why = min(stop, s.o[i + a]), "stop"
    else:
        px, why = tgt, "target"
    return (px - e - cost * (px + e)) / stop_dist, why


def backtest(stocks, cost=COST, seed=1):
    rng = np.random.default_rng(seed)
    atrs, rows = {}, []
    hits = []
    for k, s in enumerate(stocks):
        done, _, atrs[k] = find(s)
        hits += [(k, q) for q in done if not q.repeat]
    for k, q in hits:
        s, i = stocks[k], q.hit + 1
        if i >= len(s.c):
            continue
        a = atrs[k][q.hit]
        if a < QUIET * s.c[q.hit]:
            continue
        dist = float(np.clip(s.o[i] - s.l[max(0, i - 10):i].min(), a, 4 * a))
        got = trade(s, i, dist, cost)
        if not got:
            continue
        twins = []
        for _ in range(TWINS * 4):
            m = int(rng.integers(len(stocks)))
            t = stocks[m]
            x = int(np.searchsorted(t.d, s.d[i]))
            if m == k or x < 25 or x >= len(t.d) or t.d[x] != s.d[i]:
                continue
            if atrs[m][x - 1] < QUIET * t.c[x - 1]:
                continue
            g = trade(t, x, dist / a * atrs[m][x - 1], cost)
            if g:
                twins.append(g)
                if len(twins) == TWINS:
                    break
        if len(twins) < TWINS:
            continue
        rows.append(dict(kind=q.kind, sym=s.sym, seen=str(s.d[q.hit]), bought=str(s.d[i]), entry=s.o[i], stop=s.o[i] - dist,
                         target=s.o[i] + TARGET * dist, r=got[0], why=got[1], random_r=float(np.mean([g[0] for g in twins])),
                         random_win=float(np.mean([g[1] == "target" for g in twins])),
                         chased=bool(s.c[q.hit] - q.trigger(q.hit) > 1.5 * a)))
    return rows


def close_rate(stocks):
    """Of the days a stock first traded above a waiting trigger, how many closed above it?"""
    crossed = held = 0
    for s in stocks:
        for q in find(s, touches=True)[0]:
            crossed += 1
            held += s.c[q.touch] > q.trigger(q.touch)
    return held / crossed if crossed >= 100 else None


def score(rows, alpha):
    if not rows:
        return dict(n=0, code="thin", label="No trades")
    r = np.array([x["r"] for x in rows])
    edge = r - np.array([x["random_r"] for x in rows])
    # breakouts cluster when the whole market moves, so the error is measured by month
    _, g = np.unique([x["bought"][:7] for x in rows], return_inverse=True)
    dev = np.bincount(g, weights=edge - edge.mean())
    m = len(dev)
    se = float(np.sqrt((dev ** 2).sum() * m / max(m - 1, 1)) / len(r))
    z = NormalDist().inv_cdf(1 - alpha / 2)
    out = dict(n=len(r), hit=float(np.mean([x["why"] == "target" for x in rows])),
               random_hit=float(np.mean([x["random_win"] for x in rows])), r=float(r.mean()),
               random_r=float(np.mean([x["random_r"] for x in rows])),
               edge=float(edge.mean()), lo=float(edge.mean() - z * se), hi=float(edge.mean() + z * se))
    if len(r) < 100 or m < 24:
        c = "thin", "Too few trades"
    elif edge.mean() <= 0:
        c = "fail", "No edge"
    elif out["lo"] > 0 and r.mean() > 0:
        c = "pass", "Beats random"
    else:
        c = "maybe", "Not proven"
    return out | dict(code=c[0], label=c[1])


def scores(rows):
    alpha = 0.05 / len(PATTERNS)
    out = {}
    for k in PATTERNS:
        mine = [x for x in rows if x["kind"] == k]
        out[k] = score(mine, alpha)
        out[k]["parts"] = {"Bought near the trigger": score([x for x in mine if not x["chased"]], alpha),
                           "Chased": score([x for x in mine if x["chased"]], alpha),
                           **{y: score([x for x in mine if x["bought"][:4] == y], alpha)
                              for y in sorted({x["bought"][:4] for x in mine})}}
    return out
