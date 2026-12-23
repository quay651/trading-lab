"""python filters.py    can filters turn a chart pattern into a real edge?

The rules were fixed before the first run:
  * Four yes/no filters, all known at the breakout's close, before the next-open entry.
  * For each pattern, every combination is scored on trades bought through 2022. The one
    with the strongest edge for its size (edge / error, at least 160 trades) is picked.
  * Only that pick is judged on 2023 onward. Six picks are judged, so each needs to
    clear a bar six times stricter than usual.
  * Each trade is compared with random stocks bought the same morning, and separately
    with random STRONG stocks, to see whether the pattern adds anything to strength."""
import argparse
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

import daily
import pattern_stats as ps
from patterns import PATTERNS, find

SPLIT = "2023-01-01"
EMBARGO = "2022-11-01"     # older trades bought after this could still be open in 2023
MIN_OLD = 160
FILTERS = {
    "volume": "breakout volume at least 1.5 times normal",
    "market": "the average stock is above its 200-day average",
    "strong": "6-month return in the top 30% of stocks that day",
    "early": "closed within 1 ATR of the trigger, so not chasing",
}
ALL = "All five together"


def collect(stocks, seed=1):
    """Every finished breakout, with its filters and its two comparison groups."""
    rng = np.random.default_rng(seed)
    close = pd.DataFrame({k: pd.Series(s.c, index=s.d) for k, s in enumerate(stocks)}).sort_index()
    rank = close.pct_change(126, fill_method=None).rank(axis=1, pct=True).to_numpy()
    index = (1 + close.pct_change(fill_method=None).mean(axis=1).fillna(0)).cumprod()
    average = index.rolling(200).mean()
    up, known = (index > average).to_numpy(), average.notna().to_numpy()
    row_of = {d: i for i, d in enumerate(close.index.to_numpy().astype("datetime64[D]"))}
    found = [find(s) for s in stocks]
    atrs, rows = [f[2] for f in found], []

    def twins(pool, k, day, risk_atrs):
        out = []
        for _ in range(ps.TWINS * 5):
            m = int(pool[rng.integers(len(pool))])
            t = stocks[m]
            x = int(np.searchsorted(t.d, day))
            if m == k or x < 25 or x >= len(t.d) or t.d[x] != day or atrs[m][x - 1] < ps.QUIET * t.c[x - 1]:
                continue
            g = ps.trade(t, x, risk_atrs * atrs[m][x - 1])
            if g:
                out.append(g)
                if len(out) == ps.TWINS:
                    return float(np.mean([g[0] for g in out])), float(np.mean([g[1] == "target" for g in out]))
        return None

    everyone = np.arange(len(stocks))
    for k, (done, _, A) in enumerate(found):
        s = stocks[k]
        for q in done:
            h, i = q.hit, q.hit + 1
            if q.repeat or i >= len(s.c) or A[h] < ps.QUIET * s.c[h]:
                continue
            r = row_of[s.d[h]]
            if not known[r] or np.isnan(rank[r, k]):
                continue
            dist = float(np.clip(s.o[i] - s.l[max(0, i - 10):i].min(), A[h], 4 * A[h]))
            got = ps.trade(s, i, dist)
            if not got:
                continue
            a = twins(everyone, k, s.d[i], dist / A[h])
            b = twins(np.flatnonzero(rank[r] >= 0.7), k, s.d[i], dist / A[h])
            if not a or not b:
                continue
            rows.append(dict(kind=q.kind, sym=s.sym, bought=str(s.d[i]), r=got[0], why=got[1], random_r=a[0], random_win=a[1],
                             strong_r=b[0], strong_win=b[1], volume=bool(s.v[h] >= 1.5 * s.v[max(0, h - 20):h].mean()),
                             market=bool(up[r]), strong=bool(rank[r, k] >= 0.7),
                             early=bool(s.c[h] - q.trigger(h) <= A[h])))
    return rows


def passing(rows, combo):
    return [x for x in rows if all(x[f] for f in combo)]


def against_strong(rows, alpha):
    return ps.score([x | dict(random_r=x["strong_r"], random_win=x["strong_win"]) for x in rows], alpha)


def strength(rows):
    """Edge divided by its error, used only to choose a combination."""
    s = ps.score(rows, 0.3173)           # this alpha makes the bar exactly one error wide
    return s["edge"] / max(s["hi"] - s["edge"], 1e-9)


def experiment(rows):
    old = [x for x in rows if x["bought"] < EMBARGO]
    new = [x for x in rows if x["bought"] >= SPLIT]
    combos = [c for n in range(len(FILTERS) + 1) for c in combinations(FILTERS, n)]
    alpha, out = 0.05 / (len(PATTERNS) + 1), {}
    for kind in [*PATTERNS, ALL]:
        mine = lambda rs: [x for x in rs if kind in (ALL, x["kind"])]
        o, n = mine(old), mine(new)
        ok = [c for c in combos if len(passing(o, c)) >= MIN_OLD]
        if not ok:
            continue
        best = max(ok, key=lambda c: strength(passing(o, c)))
        out[kind] = dict(pick=best, tried=len(ok), old=ps.score(passing(o, best), alpha),
                         new=ps.score(passing(n, best), alpha), plain=ps.score(n, alpha),
                         strong=against_strong(passing(n, best), alpha))
    singles = {f: (ps.score(passing(old, (f,)), alpha), ps.score(passing(new, (f,)), alpha)) for f in FILTERS}
    return out, singles, len(combos)


def markdown(res, singles, n_combos, rows):
    f = lambda s, k="edge": f"{s[k]:+.2f}R" if s["n"] else "–"
    rng = lambda s: f"{s['lo']:+.2f} to {s['hi']:+.2f}" if s["n"] else "–"
    good = [k for k, v in res.items() if v["new"]["code"] == "pass"]
    md = ["# Filter test", "", f"**{len(good)} of {len(res)} picks beat random on 2023 onward.**" + (f" {', '.join(good)}." if good else ""), "",
          f"{len(rows):,} breakouts. {n_combos} filter combinations were tried per pattern on 2016 to 2022, "
          "and only the best one was judged on 2023 onward.", "", "## The picks, judged on years they never saw", "",
          "| Pattern | Filters picked | 2016-22 edge | 2023+ edge | Range luck allows | Trades | Verdict | Against strong stocks | 2023+ with no filter |",
          "|---|---|---|---|---|---|---|---|---|"]
    for k, v in res.items():
        md.append(f"| {k} | {', '.join(v['pick']) or 'none'} | {f(v['old'])} | {f(v['new'])} | {rng(v['new'])} | {v['new']['n']:,} | "
                  f"{v['new']['label']} | {f(v['strong'])} | {f(v['plain'])} |")
    md += ["", "Edge is the average result per trade minus random stocks bought the same morning. 1R is the amount risked.", "",
           "## Each filter alone, all patterns", "", "| Filter | Meaning | 2016-22 edge | 2023+ edge | 2023+ trades |", "|---|---|---|---|---|"]
    md += [f"| {k} | {FILTERS[k]} | {f(a)} | {f(b)} | {b['n']:,} |" for k, (a, b) in singles.items()]
    md += ["", "Don't re-run this with new filters until something passes. The recent years only work as a test the first time.",
           "", "Not financial advice."]
    return "\n".join(md) + "\n"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--source", choices=["yahoo", "alpaca"], default="yahoo")
    a = a.parse_args()
    stocks = daily.load(a.source)
    rows = collect(stocks)
    md = markdown(*experiment(rows), rows)
    out = Path(__file__).parent / "results"
    out.mkdir(exist_ok=True)
    (out / "filters.md").write_text(md, encoding="utf-8")
    pd.DataFrame(rows).round(4).to_csv(out / "filter_trades.csv", index=False)
    print(md)


if __name__ == "__main__":
    main()
