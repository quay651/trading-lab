"""Collects everything the app shows into results/app.json."""
import json
from pathlib import Path

import numpy as np

import daily
import extras
import tracker
from patterns import PATTERNS, atr

HERE = Path(__file__).parent
TRACK = HERE / "track" / "tracker.json"
BARS = 260
STAGE = ["Live", "Breakout", "Close", "Forming"]


def _series(s, a):
    r = lambda v: [round(float(k), 2) for k in v[a:]]
    return dict(name=s.name if s.name != s.sym else "", d=[str(k) for k in s.d[a:]], o=r(s.o), h=r(s.h), l=r(s.l), c=r(s.c),
                v=[int(k) for k in s.v[a:]])


def _setup(x, a, checks, volume):
    s, q, n = x["s"], x["q"], len(x["s"].c) - 1
    end = n + 5
    lines = [[[int((i if i is not None else end) - a), round(float(p if i is not None else p(end)), 2)] for i, p in ln]
             for ln in q.lines]
    curve = [[int(i - a), round(float(p), 2)] for i, p in q.curve]
    if curve:
        b = q.curve[2][0]
        m = b + int(np.argmin(s.l[b:]))
        curve.append([int(m - a), round(float(s.l[m]), 2)])
    at = q.hit if x["stage"] == "Breakout" else n
    trig, A = float(q.trigger(at)), float(atr(s)[n])
    entry = float(s.c[n]) if x["stage"] in ("Live", "Breakout") else trig
    risk = float(np.clip(entry - s.l[-10:].min(), A, 4 * A))
    return dict(sym=s.sym, kind=q.kind, stage=x["stage"], trig=round(trig, 2), dead=round(float(q.invalid(n)), 2),
                start=int(q.start - a), hit=int(q.hit - a) if x["stage"] == "Breakout" else None,
                hit_day=str(s.d[q.hit]) if x["stage"] == "Breakout" else None, lines=lines, curve=curve, checks=checks,
                volume=round(volume, 2), entry=round(entry, 2), stop=round(entry - risk, 2),
                target=round(entry + 2 * risk, 2), away=round(trig / float(s.c[n]) - 1, 4))


def write(out, found, finished, everything, scores, held, now, live, fake):
    today = now.date()
    minutes = now.hour * 60 + now.minute - 570 if live else None
    watch = daily.watchlist()
    if fake:
        earn, today = {}, max(s.d[-1] for s in everything).astype(object)
    else:
        want = [x["s"].sym for x in found if x["stage"] != "Forming"] + watch
        earn = extras.earnings(list(dict.fromkeys(want)), today)
    checks = {id(x): extras.checks(x, earn.get(x["s"].sym), today, minutes) for x in found}
    warn = lambda x: [t for ok, t in checks[id(x)] if not ok]
    found = sorted(found, key=lambda x: (STAGE.index(x["stage"]), len(warn(x)), abs(x["gap"])))

    path = out / "tracker_demo.json" if fake else TRACK
    log = tracker.update(tracker.load(path), finished, found, warn)
    tracker.save(path, log)

    by, series, first = {s.sym: s for s in everything}, {}, {}
    logged = [r["sym"] for r in log]
    for sym in dict.fromkeys([x["s"].sym for x in found] + watch + logged):
        if sym in by:
            s = by[sym]
            starts = [x["q"].start for x in found if x["s"].sym == sym]
            first[sym] = max(0, min([len(s.c) - BARS] + [k - 10 for k in starts]))
            series[sym] = _series(s, first[sym])
    data = dict(updated=now.isoformat(timespec="minutes"), live=live, fake=fake, through=str(max(s.d[-1] for s in everything)),
                stocks=len(everything), held=held, watch=watch, series=series,
                setups=[_setup(x, first[x["s"].sym], checks[id(x)], extras.volume_ratio(x, minutes)) for x in found],
                patterns={k: dict(seen=v["seen"], thesis=v["thesis"], trig=v["trig"],
                                  **{f: scores[k].get(f) for f in ("n", "hit", "random_hit", "edge", "lo", "hi", "label", "code")})
                          for k, v in PATTERNS.items()},
                track=dict(sum=tracker.summary(log), log=[{k: v for k, v in r.items() if k != "twins"} for r in reversed(log)]))
    (out / "app.json").write_text(json.dumps(data, separators=(",", ":"), default=lambda v: v.item()), encoding="utf-8")
