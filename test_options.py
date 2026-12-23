"""python test_options.py    checks the options math"""
import datetime as dt
import math
import zoneinfo

import numpy as np
import pandas as pd

import options as op

NY = zoneinfo.ZoneInfo("America/New_York")


def hours(days=500, vol=0.16, seed=1, drift=0.0):
    rng = np.random.default_rng(seed)
    idx, rows, p = [], [], 600.0
    for d in pd.bdate_range("2024-12-02", periods=days):
        for h, mins in enumerate((60, 60, 60, 60, 60, 60, 30)):
            o = p
            p *= math.exp(rng.normal(drift, vol * math.sqrt(mins / op.YEAR)))
            idx.append(pd.Timestamp(d.date(), tz="America/New_York") + pd.Timedelta(minutes=570 + 60 * h))
            rows.append((o, max(o, p), min(o, p), p, 1e6))
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"], index=pd.DatetimeIndex(idx).tz_convert("UTC"))


def chain(s, minutes, vol, spread=0.0, quoted=True):
    out = []
    for call in (True, False):
        k = np.arange(s - 20, s + 21, 1.0)
        v = np.array([op.value(s, x, minutes, vol, call) for x in k])
        out.append(pd.DataFrame(dict(strike=k, lastPrice=v, bid=(v - spread / 2) * quoted, ask=(v + spread / 2) * quoted, volume=1000.0)))
    return out


def test_pricing():
    c, p = op.value(600, 605, 390, 0.2, True), op.value(600, 605, 390, 0.2, False)
    assert abs((c - p) - (600 - 605)) < 1e-9                     # put-call parity
    assert abs(op.implied(c, 600, 605, 390, True) - 0.2) < 1e-6
    assert op.value(600, 590, 0, 0.2, True) == 10 and op.value(600, 590, 0, 0.2, False) == 0


def test_expiry():
    d = ["2026-12-23", "2026-12-24", "2026-12-28"]
    at = lambda day, h, m=0: dt.datetime(2026, 12, day, h, m, tzinfo=NY)
    assert op.pick_expiry(d, at(23, 7)) == dt.date(2026, 12, 23)
    assert op.pick_expiry(d, at(23, 15, 59)) == dt.date(2026, 12, 23)
    assert op.pick_expiry(d, at(23, 16)) == dt.date(2026, 12, 24)
    assert op.pick_expiry(d, at(24, 13)) == dt.date(2026, 12, 28)       # half day closes at 1:00
    assert op.pick_expiry(["2027-01-15"], at(23, 10)) is None


def test_fair_prices_average_zero():
    """Options priced at the market's true volatility must average about nothing; overpriced ones lose."""
    h, now = hours(500), dt.datetime(2026, 12, 23, 11, 30, tzinfo=NY)
    day = now.date()
    fair = op.analyze(*chain(600, 270, 0.16), 600.0, h, day, day, now)
    rich = op.analyze(*chain(600, 270, 0.30), 600.0, h, day, day, now)
    for side in ("call", "put"):
        a, b = fair[side][0], rich[side][0]
        assert abs(a["avg"]) < 1.6 * a["err"], a
        assert b["avg"] < -b["err"] and abs(b["vol"] - 0.30) < 0.01, b
    assert fair["open"] and fair["today"] and len(fair["call"]) == 3 and fair["call"][0]["hour"] > 0
    assert fair["call"][1]["strike"] > 600 > fair["put"][1]["strike"]
    assert fair["call"][0]["even"] == round(600 + fair["call"][0]["cost"] / 100, 2) or abs(fair["call"][0]["even"] - 600 - fair["call"][0]["cost"] / 100) < 0.01


def test_closed_market_uses_last_trades():
    h, now = hours(500), dt.datetime(2026, 12, 23, 7, 0, tzinfo=NY)
    a = op.analyze(*chain(600, 390, 0.16, quoted=False), 600.0, h, dt.date(2026, 12, 23), dt.date(2026, 12, 22), now)
    assert not a["open"] and a["today"] and a["call"][0]["spread"] is None and a["call"][0]["hour"] is None
    assert abs(a["call"][0]["avg"]) < 1.6 * a["call"][0]["err"] and abs(a["call"][0]["vol"] - 0.16) < 0.01


def test_buyer_pays_the_ask():
    h, now, day = hours(300), dt.datetime(2026, 12, 23, 11, 30, tzinfo=NY), dt.date(2026, 12, 23)
    tight, wide = (op.analyze(*chain(600, 270, 0.16, sp), 600.0, h, day, day, now)["call"][0] for sp in (0.0, 0.4))
    assert wide["cost"] == tight["cost"] + 20 and abs(tight["avg"] - wide["avg"] - 20) < 0.6 and wide["spread"] > 0.1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name[5:].replace("_", " "))
