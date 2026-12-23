"""python test_patterns.py    checks the pattern scanner"""
import datetime as dt
import tempfile
from pathlib import Path

import numpy as np

import daily
import data
import pattern_stats as ps
from patterns import PATTERNS, find, live, today


def test_finds_the_two_example_charts():
    cup, wedge = daily.sample()[-2:]
    a = [x for x in today(cup) if x["q"].kind == "Cup and handle"]
    assert a and a[0]["stage"] != "Breakout" and "Deep handle" in a[0]["q"].notes[0]
    b = [x for x in today(wedge) if x["q"].kind == "Falling wedge"]
    assert b and b[0]["stage"] == "Breakout" and any("Chasing" in n for n in b[0]["q"].notes)


def test_real_mp_wedge():
    """The wedge from the original MP example, rescaled so it isn't a copy of anyone's price data."""
    import pandas as pd
    df = pd.read_csv(Path(__file__).parent / "mp_example.csv").assign(sym="MP")
    x = [x for x in today(daily.to_stocks(df, {})[0]) if x["q"].kind == "Falling wedge"]
    assert x and x[0]["stage"] == "Breakout" and any("Chasing" in n for n in x[0]["q"].notes)


def test_no_peeking():
    """Cut a stock's history anywhere: breakouts up to then must be identical."""
    key = lambda q: (q.kind, q.born, q.hit, round(q.trigger(q.hit), 6))
    seen = 0
    for s in daily.sample(12, 700, 3):
        full = [key(q) for q in find(s)[0]]
        seen += len(full)
        for n in range(200, 700, 41):
            assert [key(q) for q in find(s.upto(n))[0]] == [k for k in full if k[2] < n]
    assert seen > 40


def _flat(n=60):
    f = np.full(n, 100.0)
    return daily.Stock("X", "X", np.arange(n), f.copy(), f + 0.1, f - 0.1, f.copy(), f.copy())


def test_live_prices():
    """Mid-day price above the wedge line is 'above trigger now', never a confirmed breakout."""
    wedge = daily.sample()[-1]                              # its last bar is the breakout day
    get = lambda s: [x for x in live(s) if x["q"].kind == "Falling wedge"]
    x = get(wedge)
    assert x and x[0]["stage"] == "Live" and x[0]["q"].hit == -1
    under = wedge.upto(len(wedge.c))
    under.c = under.c.copy(); under.c[-1] = 37.0            # spiked, then fell back
    x = get(under)
    assert x and x[0]["stage"] == "Close" and any("fell back" in n for n in x[0]["q"].notes)


def test_trade_fills():
    s = _flat(); s.h[8] = 111; s.l[8] = 94
    assert ps.trade(s, 5, 5, 0) == (-1, "stop")             # both touched: the stop counts
    s = _flat(); s.h[8] = 110
    assert ps.trade(s, 5, 5, 0)[1] == "time"                # a touch is not a fill
    s = _flat(); s.h[8] = 110.1
    assert ps.trade(s, 5, 5, 0) == (2, "target")
    s = _flat(); s.o[8] = s.l[8] = 90
    assert ps.trade(s, 5, 5, 0) == (-2, "stop")             # gap through the stop
    assert ps.trade(_flat(), 30, 5, 0) is None              # 40 days haven't passed yet


def test_frozen_prices():
    """Filler data must not reach the backtest or produce infinite results."""
    import pandas as pd
    stocks = daily.sample(40, 700, 8)
    rows = []
    for k, s in enumerate(stocks):
        df = pd.DataFrame(dict(sym=s.sym, d=s.d.astype(str), o=s.o, h=s.h, l=s.l, c=s.c, v=s.v))
        if k < 5:
            df.loc[:300, ["o", "h", "l", "c"]] = 25.0
        rows.append(df)
    clean = daily.to_stocks(pd.concat(rows), {})
    assert min(len(s.c) for s in clean) == 399
    for s in stocks[5:10]:                                  # nearly frozen, so it isn't trimmed
        for x in (s.o, s.h, s.l, s.c):
            x[300:400] = 25 + (x[300:400] - x[300]) * 1e-9
    assert np.isfinite([[r["r"], r["random_r"]] for r in ps.backtest(stocks)]).all()


def test_noise_is_rejected():
    sc = ps.scores(ps.backtest(daily.sample(400, 1250, 9)[:-2]))
    assert not [k for k in PATTERNS if sc[k]["code"] == "pass"], sc


def test_real_edge_is_found():
    """Push prices up after each cup breakout. The backtest must notice."""
    stocks = daily.sample(250, 1250, 21)[:-2]
    for s in stocks:
        at = 0
        while True:
            q = next((q for q in find(s)[0] if q.kind == "Cup and handle" and q.hit > at), None)
            if not q:
                break
            ramp = np.exp(0.008 * np.clip(np.arange(len(s.c)) - q.hit, 0, 20))
            for x in (s.o, s.h, s.l, s.c):
                x *= ramp
            at = q.hit + 20
    r = ps.scores(ps.backtest(stocks))["Cup and handle"]
    assert r["code"] == "pass", r


def test_alpaca_topup_and_splits():
    """Second run asks only for recent days, and a split triggers a full reload of that stock."""
    calls, split = [], [False]
    days = [str(d) for d in np.busday_offset("2024-01-02", np.arange(300), roll="forward")]

    def fake(p, keys):
        calls.append(p)
        lo = p["start"][:10]
        out = {}
        for sym in p["symbols"].split(","):
            c = 50 if split[0] and sym == "BBB" else 100
            out[sym] = [dict(t=d + "T05:00:00Z", o=c, h=c + 1, l=c - 1, c=c, v=1) for d in days if d >= lo]
        return {"bars": out, "next_page_token": None}

    old = data._get, data.CACHE, data.get_keys, daily.universe
    try:
        with tempfile.TemporaryDirectory() as tmp:
            data._get, data.CACHE, data.get_keys = fake, Path(tmp), lambda: ("k", "s")
            daily.universe = lambda: {"AAA": "A", "BBB": "B"}
            assert [len(s.c) for s in daily.load("alpaca", 2024)] == [300, 300] and len(calls) == 1
            daily.load("alpaca", 2024)
            assert len(calls) == 2 and calls[1]["start"] > "2024-06"
            split[0] = True
            a, b = daily.load("alpaca", 2024)
            assert len(calls) == 4 and calls[3]["symbols"] == "BBB"
            assert set(b.c) == {50.0} and set(a.c) == {100.0} and len(b.c) == 300
    finally:
        data._get, data.CACHE, data.get_keys, daily.universe = old


def test_yahoo_source():
    """Built on the real yfinance table layout: renames, missing tickers and retries."""
    import pandas as pd
    import yfinance as yf
    calls = []

    def fake(tickers, start=None, end=None, **kw):
        if kw.get("interval") == "5m":
            idx = pd.DatetimeIndex(["2025-01-03 20:50", "2025-01-03 20:55"], tz="UTC")
            return pd.DataFrame([[6.0], [7.0]], index=idx, columns=pd.MultiIndex.from_product([tickers, ["Close"]]))
        calls.append(tickers)
        assert kw["auto_adjust"] is False and kw["group_by"] == "ticker"
        idx = pd.DatetimeIndex(["2025-01-02", "2025-01-03"], name="Date")
        cols = pd.MultiIndex.from_product([tickers, ["Open", "High", "Low", "Close", "Adj Close", "Volume"]])
        df = pd.DataFrame(5.0, index=idx, columns=cols)
        if len(calls) == 1:
            df["AAA"] = np.nan                               # first try fails for this one
        if "BRK-B" in tickers:
            df.loc[idx[-1], ("BRK-B", "Close")] = np.nan     # newest close not published yet
        if "ZZZ" in tickers:
            df["ZZZ"] = np.nan                               # never exists
        return df

    old = yf.download, daily.time.sleep
    try:
        yf.download, daily.time.sleep = fake, lambda s: None
        now = dt.datetime(2025, 1, 5, tzinfo=dt.timezone.utc)
        df = daily._yahoo(["AAA", "BRK.B", "ZZZ"], now, now)
        assert set(df.sym) == {"AAA", "BRK.B"} and len(df) == 4 and list(df.columns) == ["sym", "d", *"ohlcv"]
        last = df[(df.sym == "BRK.B") & (df.d == "2025-01-03")].iloc[0]
        assert last.c == 7 and last.h == 7 and last.l == 5
        assert calls[0][1] == "BRK-B" and len(calls) == 3
    finally:
        yf.download, daily.time.sleep = old


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name[5:].replace("_", " "))
