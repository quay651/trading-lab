"""python spy.py    today's SPY session for the top of the app: 5-minute bars, open to close.

Writes spy-site/spy.json, locked with APP_PASSWORD. Raw prices are never published."""
import datetime as dt
import json
import os
import time
from pathlib import Path

import pandas as pd

import build_app
from daily import ny_now, watchlist
from data import NY
from engine import session_close

HERE = Path(__file__).parent


def table(raw):
    """One ticker's columns, whether or not yfinance adds a ticker level."""
    if isinstance(raw.columns, pd.MultiIndex):
        raw = raw.droplevel([i for i, n in enumerate(raw.columns.names) if n == "Ticker"][0], axis=1)
    return raw[["Open", "High", "Low", "Close", "Volume"]]


def session(five, daily):
    """five: 5-minute bars for a few days. daily: daily bars. Returns what the app shows."""
    five = five.dropna().copy()
    five.index = five.index.tz_convert(NY)
    mins = five.index.hour * 60 + five.index.minute
    five = five[(mins >= 570) & (mins < 960)]
    day = five.index[-1].date()
    close = session_close(day)
    now = five[(five.index.date == day)]
    now = now[now.index.hour * 60 + now.index.minute < close]
    rows = [[int(t.hour * 60 + t.minute), *(round(float(v), 2) for v in r[:4]), int(r[4])]
            for t, r in zip(now.index, now.to_numpy())]
    d = daily.dropna(subset=["Open"]).copy()
    d.index = [pd.Timestamp(i).date() for i in d.index]
    d = d[[i < day for i in d.index]]
    # Yahoo can leave the newest close blank; use that day's last 5-minute price
    for i in d.index[d.Close.isna()]:
        same = five[five.index.date == i]
        if len(same):
            d.loc[i, "Close"] = same.Close.iloc[-1]
    d = d.dropna()
    days = [[i.isoformat(), *(round(float(v), 2) for v in r[:4]), int(r[4])] for i, r in zip(d.index, d.to_numpy())]
    days.append([day.isoformat(), rows[0][1], max(r[2] for r in rows), min(r[3] for r in rows), rows[-1][4],
                 sum(r[5] for r in rows)])
    return dict(day=day.isoformat(), close=close, bars=rows, days=days[-260:])


def main():
    import yfinance as yf
    for attempt in range(3):
        try:
            five = table(yf.download("SPY", period="5d", interval="5m", auto_adjust=False, progress=False, timeout=30))
            daily = table(yf.download("SPY", period="1y", interval="1d", auto_adjust=False, progress=False, timeout=30))
            if len(five) and len(daily):
                break
        except Exception as e:
            print(f"Yahoo error: {str(e)[:120]}")
        time.sleep(10)
    else:
        raise SystemExit("Yahoo sent no SPY prices.")
    out = session(five, daily) | dict(updated=ny_now().isoformat(timespec="minutes"))
    print(f"SPY {out['day']}: {len(out['bars'])} bars, last at {out['bars'][-1][0] // 60}:{out['bars'][-1][0] % 60:02d}, {len(out['days'])} days")
    import options
    out["options"] = options.watch(watchlist(), ny_now())
    for s, a in out["options"]["stocks"].items():
        c, p = a["call"][0], a["put"][0]
        print(f"  {s} exp {a['expiry']} open={a['open']} move {a['move']} ({a['move_pct']:.2%}, price ratio {a['ratio']}, {a['days']} days) "
              f"call {c['strike']} ${c['cost']} win {c['win']:.0%} avg {c['avg']:+} +-{c['err']} iv {c['vol']} | "
              f"put {p['strike']} ${p['cost']} win {p['win']:.0%} avg {p['avg']:+} +-{p['err']} iv {p['vol']}")
    print("  missed", out["options"]["missed"])
    pw = os.environ.get("APP_PASSWORD", "").strip()
    if pw:
        (HERE / "spy-site").mkdir(exist_ok=True)
        (HERE / "spy-site" / "spy.json").write_text(json.dumps(build_app.lock(json.dumps(out, separators=(",", ":")).encode(), pw)))


if __name__ == "__main__":
    main()
