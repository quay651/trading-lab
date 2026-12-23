"""Pick settings on old data, judge them on newer data they never saw."""
from statistics import NormalDist

import numpy as np

from engine import run

HOLDOUT = 0.30        # the newest 30% of days
MIN_TRADES = 100      # fewer than this in the holdout proves nothing


def summary(tr, alpha=0.05):
    if not tr:
        return dict(n=0)
    r = np.array([t["r"] for t in tr])
    k = np.array([t["k"] for t in tr])
    win, eq = r > 0, np.cumsum(r)
    # trades on the same day move together, so the error is measured by day
    dev = np.bincount(k - k.min(), weights=r - r.mean())
    used = len(np.unique(k))
    se = np.sqrt((dev ** 2).sum() * used / max(used - 1, 1)) / len(r)
    z = NormalDist().inv_cdf(1 - alpha / 2)
    streak = worst = 0
    for w in win:
        streak = 0 if w else streak + 1
        worst = max(worst, streak)
    loss = -r[~win].sum()
    return dict(n=len(r), win=win.mean(), exp=r.mean(), gross=np.mean([t["gross"] for t in tr]),
                lo=r.mean() - z * se, hi=r.mean() + z * se, total=r.sum(),
                pf=r[win].sum() / loss if loss else None,
                dd=(np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max(), streak=worst)


def verdict(train, hold):
    if hold["n"] < MIN_TRADES:
        return "thin", "Too few trades"
    if hold["exp"] <= 0:
        return "fail", "Failed"
    if hold["lo"] > 0 and train["exp"] > 0:
        return "pass", "Survived"
    return "maybe", "Not proven"


def evaluate(days, spec, cost, alpha):
    cut = int(len(days) * (1 - HOLDOUT))
    tries = []
    for p in spec["grid"]:
        tr = run(days[:cut], spec["fn"], p, cost)
        tries.append((p, summary(tr), tr))
    enough = [t for t in tries if t[1]["n"] >= 50] or [t for t in tries if t[1]["n"]]
    if not enough:
        p, s_train, old = tries[0]
    else:
        p, s_train, old = max(enough, key=lambda t: t[1]["exp"])
    new = [t | {"k": t["k"] + cut} for t in run(days[cut:], spec["fn"], p, cost)]
    s_hold = summary(new, alpha)
    code, label = verdict(s_train, s_hold)
    every = old + new
    years = {}
    for t in every:
        years.setdefault(t["date"].year, []).append(t)
    return dict(params=p, tried=len(tries), train=s_train, hold=s_hold, code=code, label=label, trades=every,
                sides={n: summary([t for t in new if t["side"] == s]) for n, s in (("Long", 1), ("Short", -1))},
                years={y: summary(v) for y, v in years.items()})
