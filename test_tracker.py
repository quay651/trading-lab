"""python test_tracker.py    checks the running score, the warnings and the lock"""
import datetime as dt
import json

import numpy as np

import daily
import extras
import pattern_stats as ps
import tracker
from patterns import find, today


def test_follow_matches_backtest():
    s = daily.sample(3, 900, 5)[0]
    for i in range(100, 900, 7):
        dist = 0.05 * s.o[i]
        r, why, _ = tracker.follow(s, i, dist)
        g = ps.trade(s, i, dist)
        assert (g is None and i + ps.HOLD > len(s.c)) or (abs(g[0] - r) < 1e-12 and g[1] == why)


def test_day_by_day_equals_all_at_once():
    """Running every night must give the same record as looking back at the end."""
    stocks = daily.sample(25, 700, 12)[:-2]
    old, tracker.START = tracker.START, str(stocks[0].d[560])
    try:
        log = []
        for n in range(560, 701):
            cut = [s.upto(n) for s in stocks]
            log = json.loads(json.dumps(tracker.update(log, cut, [x for s in cut for x in today(s)])))
        want = {(s.sym, q.kind, str(s.d[q.hit])) for s in stocks for q in find(s)[0] if q.hit >= 560 and not q.repeat}
        assert {(r["sym"], r["kind"], r["seen"]) for r in log} == want and len(want) > 15
        by = {s.sym: s for s in stocks}
        for r in log:
            if r.get("settled"):
                s = by[r["sym"]]
                i = int(np.searchsorted(s.d, np.datetime64(r["bought"])))
                assert abs(ps.trade(s, i, r["risk"] * s.o[i])[0] - r["r"]) < 0.002
                rs = [ps.trade(by[t], i, k * by[t].o[i])[0] for t, k in r["twins"]]
                assert abs(np.mean(rs) - r["random_r"]) < 0.002
                assert len(r["twins"]) == ps.TWINS and r["sym"] not in [t[0] for t in r["twins"]]
        assert sum(bool(r.get("settled")) for r in log) > 5
    finally:
        tracker.START = old


def test_warnings():
    x = next(x for x in today(daily.sample()[-1]) if x["q"].kind == "Falling wedge")
    d = dt.date(2026, 12, 22)
    text = lambda e: {t: ok for ok, t in extras.checks(x, e, d)}
    near, far = text("2026-12-30"), text("2027-02-11")
    assert any("jump past" in t and not ok for t, ok in near.items())
    assert any("Feb 11" in t and ok for t, ok in far.items())
    assert any("chasing" in t and not ok for t, ok in far.items())
    x["stage"] = "Live"
    assert extras.volume_ratio(x, 120) > 2 * extras.volume_ratio(x, 390)      # half a day's volume by 11:30 is busy


def test_lock():
    """The page's data opens with the right password only, and short passwords are refused."""
    import build_app
    from cryptography.exceptions import InvalidTag
    box = build_app.lock(b'{"a":1}' * 50, "correct horse battery")
    assert build_app.unlock(box, "correct horse battery") == b'{"a":1}' * 50
    assert b'"a"' not in json.dumps(box).encode()
    assert box["iv"] != build_app.lock(b"x", "correct horse battery")["iv"]
    for bad, err in (("correct horse batterz", InvalidTag), ("short", SystemExit)):
        try:
            build_app.unlock(box, bad) if err is InvalidTag else build_app.lock(b"x", bad)
            assert False
        except err:
            pass


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name[5:].replace("_", " "))
