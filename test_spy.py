"""python test_spy.py    checks the SPY session data"""
import datetime as dt

import numpy as np
import pandas as pd

import spy


def bars(day, n, start=600.0, extra=True):
    idx = pd.date_range(f"{day} 09:30", periods=n, freq="5min", tz="America/New_York")
    if extra:                                   # after-hours prints must be ignored
        idx = idx.append(pd.date_range(f"{day} 16:00", periods=3, freq="5min", tz="America/New_York"))
    p = start + np.arange(len(idx)) * 0.1
    return pd.DataFrame(dict(Open=p, High=p + 1, Low=p - 1, Close=p + 0.05, Volume=1000.0), index=idx).tz_convert("UTC")


def dailies():
    i = pd.DatetimeIndex(["2026-12-21", "2026-12-22", "2026-12-23"])
    return pd.DataFrame(dict(Open=[590.0, 595, 600], High=[599.0] * 3, Low=[589.0] * 3, Close=[594.0, np.nan, np.nan], Volume=[1e6] * 3), index=i)


def test_mid_session():
    s = spy.session(pd.concat([bars("2026-12-22", 78, 595), bars("2026-12-23", 20, extra=False)]), dailies())
    assert s["day"] == "2026-12-23" and len(s["bars"]) == 20 and s["bars"][0][0] == 570 and s["close"] == 960
    assert s["days"][-1][1] == 600 and s["days"][-1][4] == s["bars"][-1][4]
    assert s["days"][-2][0] == "2026-12-22" and abs(s["days"][-2][4] - 602.75) < 1e-6      # blank close filled
    assert len(s["days"]) == 3


def test_half_day():
    s = spy.session(bars("2026-12-24", 78), dailies())
    assert s["close"] == 780 and len(s["bars"]) == 42 and s["days"][-1][0] == "2026-12-24"


def test_table_shapes():
    d = dailies()
    for order in (["Price", "Ticker"], ["Ticker", "Price"]):
        m = d.copy()
        m.columns = pd.MultiIndex.from_tuples([(c, "SPY") if order[0] == "Price" else ("SPY", c) for c in d.columns], names=order)
        assert list(spy.table(m).columns) == list(d.columns)


def test_watchlist_names():
    import daily
    m = daily._members()
    got = [daily.ticker(x, m) for x in ("spy", "Qqq", "tesla ", "nvidia", "MP", "brk.b", "american", "SHOP")]
    assert got == ["SPY", "QQQ", "TSLA", "NVDA", "MP", "BRK.B", "AMERICAN", "SHOP"], got


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name[5:].replace("_", " "))
