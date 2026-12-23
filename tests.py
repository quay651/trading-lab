"""python tests.py    checks the lab before you trust it"""
import datetime as dt
import tempfile
from pathlib import Path

import numpy as np

import data
import engine
import setups
import stats
from engine import Day, Signal, simulate

ALL = {**setups.SETUPS, "control": setups.CONTROL}


def flat_day(n=390, px=100.0):
    a = np.full(n, px)
    return dict(date=dt.date(2024, 3, 5), close=960, m=570 + np.arange(n), o=a.copy(), h=a.copy(), l=a.copy(),
                c=a.copy(), v=np.ones(n), pdh=None, pdl=None)


def test_fills():
    buy = Signal(600, 1, 99.0)                              # entry at 100, risk 1, bar 30
    d = flat_day(); d["h"][40] = 103; d["l"][40] = 98.5
    assert simulate(Day(**d), buy, 2, 0)["r"] == -1          # both touched: the stop counts
    d = flat_day(); d["h"][40] = 102
    assert simulate(Day(**d), buy, 2, 0)["why"] == "time"    # a touch is not a fill
    d = flat_day(); d["h"][40] = 102.01
    t = simulate(Day(**d), buy, 2, 0.01)
    assert t["why"] == "target" and abs(t["r"] - 1.98) < 1e-9   # costs both ways
    d = flat_day(); d["o"][40] = d["l"][40] = 97
    assert simulate(Day(**d), buy, 2, 0)["r"] == -3          # gap through the stop
    d = flat_day(); d["o"][40] = d["h"][40] = 103
    assert simulate(Day(**d), Signal(600, -1, 101.0), 2, 0)["r"] == -3   # same, short
    assert simulate(Day(**flat_day()), Signal(600, 1, 100.5), 2, 0) is None  # already dead
    assert simulate(Day(**flat_day()), Signal(935, 1, 99.0), 2, 0) is None   # too late
    assert simulate(Day(**flat_day()), buy, 2, 0)["t_out"] == 954            # flat before the bell


def test_half_days():
    c = engine.session_close
    for d in [(2024, 11, 29), (2025, 11, 28), (2024, 7, 3), (2025, 12, 24), (2026, 11, 27), (2026, 12, 24)]:
        assert c(dt.date(*d)) == 780, d
    for d in [(2024, 11, 27), (2024, 7, 2), (2025, 12, 23), (2024, 11, 22)]:
        assert c(dt.date(*d)) == 960, d


def test_no_peeking():
    """Cut the day off at any moment: signals up to then must not change."""
    days, _ = engine.make_days(data.sample(days=25, seed=3))
    seen = 0
    for d in days:
        for spec in ALL.values():
            for p in spec["grid"]:
                p = {k: v for k, v in p.items() if k != "target_r"}
                full = list(spec["fn"](d, **p))
                seen += len(full)
                for cut in range(600, 960, 35):
                    k = int(np.searchsorted(d.m, cut))
                    part = Day(d.date, d.close, d.m[:k], d.o[:k], d.h[:k], d.l[:k], d.c[:k], d.v[:k], d.pdh, d.pdl)
                    assert list(spec["fn"](part, **p)) == [s for s in full if s.t <= cut]
    assert seen > 200


def test_noise_is_rejected():
    """Random data has no edge. Before costs, everything must average about zero."""
    days, _ = engine.make_days(data.sample(days=1500, seed=11))
    for name, spec in ALL.items():
        for p in spec["grid"]:
            g = np.array([t["gross"] for t in engine.run(days, spec["fn"], p, 0.01)])
            z = g.mean() / (g.std() / np.sqrt(len(g)))
            assert abs(z) < 3.5, (name, p, round(z, 2))
        assert stats.evaluate(days, spec, 0.01, 0.05 / 3)["code"] != "pass", name


def test_real_edge_is_found():
    days, _ = engine.make_days(data.sample(days=1000, seed=5, trend=0.15))
    r = stats.evaluate(days, setups.SETUPS["Opening range break"], 0.01, 0.05 / 3)
    assert r["code"] == "pass", (r["label"], r["hold"])


def test_alpaca_paging():
    """Two pages per year, joined, cached, and not downloaded twice."""
    calls = []

    def fake(params, keys):
        calls.append(params)
        y = params["start"][:4]
        second = "page_token" in params
        t = f"{y}-03-05T14:3{int(second)}:00Z"
        return {"bars": {"SPY": [dict(t=t, o=1, h=2, l=1, c=2, v=5)]}, "next_page_token": None if second else "x"}

    old = data._get, data.CACHE, data.get_keys
    y = dt.date.today().year - 1
    try:
        with tempfile.TemporaryDirectory() as tmp:
            data._get, data.CACHE, data.get_keys = fake, Path(tmp), lambda: ("k", "s")
            df = data.load_alpaca("SPY", y)
            assert len(df) == 4 and len(calls) == 4
            assert (df.index[0].hour, df.index[0].minute) == (9, 30)     # UTC became New York
            data.load_alpaca("SPY", y)
            assert len(calls) == 4
    finally:
        data._get, data.CACHE, data.get_keys = old


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name[5:].replace("_", " "))
