"""Where price bars come from. To swap providers, write one function that returns
a DataFrame indexed by New York time (bar START) with columns o h l c v."""
import datetime as dt
import getpass
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
CACHE = Path(__file__).parent / "cache"
URL = "https://data.alpaca.markets/v2/stocks/bars"
COLS = ["o", "h", "l", "c", "v"]


# ---------- Alpaca (free Basic plan works) ----------
def get_keys():
    """Keys are read from the environment or typed at a hidden prompt. Never saved."""
    k, s = os.environ.get("APCA_API_KEY_ID"), os.environ.get("APCA_API_SECRET_KEY")
    if not (k and s):
        print("Alpaca keys (typing is hidden, nothing is saved):")
        k, s = getpass.getpass("  Key ID: ").strip(), getpass.getpass("  Secret: ").strip()
    return k, s


def _get(params, keys):
    req = urllib.request.Request(URL + "?" + urllib.parse.urlencode(params), headers={
        "APCA-API-KEY-ID": keys[0], "APCA-API-SECRET-KEY": keys[1]})
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SystemExit(f"Alpaca refused the request ({e.code}): {e.read().decode()[:200]}\n"
                                 "Check that both keys are right and belong to the same account.")
            if e.code != 429 and e.code < 500:
                raise SystemExit(f"Alpaca error {e.code}: {e.read().decode()[:200]}")
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(2 ** attempt)
    raise SystemExit("Could not reach Alpaca after 6 tries. Finished years are cached; run again to resume.")


def _download(symbol, start, end, keys):
    rows, token = [], None
    while True:
        p = dict(symbols=symbol, timeframe="1Min", start=start.isoformat(), end=end.isoformat(),
                 limit=10000, feed="sip", adjustment="raw")
        if token:
            p["page_token"] = token
        j = _get(p, keys)
        rows += [(b["t"], b["o"], b["h"], b["l"], b["c"], b["v"])
                 for b in (j.get("bars") or {}).get(symbol, [])]
        token = j.get("next_page_token")
        if not token:
            return pd.DataFrame(rows, columns=["t"] + COLS)
        time.sleep(0.35)  # stays under 200 calls a minute


def load_alpaca(symbol="SPY", first_year=2016):
    CACHE.mkdir(exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    keys, parts = None, []
    for y in range(first_year, now.year + 1):
        done = y < now.year
        f = CACHE / f"{symbol}_{y}{'' if done else '_partial'}.csv.gz"
        fresh = f.exists() and (done or time.time() - f.stat().st_mtime < 12 * 3600)
        if not fresh:
            keys = keys or get_keys()
            print(f"  downloading {symbol} {y} ...", flush=True)
            a = dt.datetime(y, 1, 1, tzinfo=dt.timezone.utc)
            # the free plan may not ask for the latest 15 minutes
            b = min(dt.datetime(y + 1, 1, 1, tzinfo=dt.timezone.utc), now - dt.timedelta(minutes=20))
            tmp = f.with_name("tmp_" + f.name)
            _download(symbol, a, b, keys).to_csv(tmp, index=False)
            tmp.replace(f)
        parts.append(pd.read_csv(f))
    return _tidy(pd.concat(parts))


def load_csv(path):
    """CSV with columns t,o,h,l,c,v. t = bar start, UTC or with an offset."""
    return _tidy(pd.read_csv(path))


def _tidy(df):
    df = df.copy()
    df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("t"), utc=True)).tz_convert(NY)
    df = df[COLS].astype(float).sort_index()
    return df[~df.index.duplicated()]


# ---------- Made-up data, for testing the lab itself ----------
def sample(days=700, seed=7, trend=0.0):
    """A random walk: no edge exists in it. trend > 0 plants one on purpose (the
    day keeps drifting the way its first 15 minutes went), so tests can check
    that the lab finds a real edge and rejects a fake one."""
    rng = np.random.default_rng(seed)
    sub, n = 12, 390
    x = np.linspace(-1, 1, n)
    vol = 0.00032 * (0.7 + 0.9 * x ** 2)
    dates = pd.bdate_range("2023-01-02", periods=days)
    px, out, idx = 400.0, [], []
    for d in dates:
        px *= np.exp(rng.normal(0, 0.004))
        lv = vol * np.exp(rng.normal(0, 0.3))
        steps = rng.normal(0, 1, (n, sub)) * (lv / np.sqrt(sub))[:, None]
        if trend:
            steps[15:] += trend * np.sign(steps[:15].sum()) * lv[15:, None] / sub
        path = px * np.exp(np.cumsum(steps.ravel())).reshape(n, sub)
        o = np.r_[px, path[:-1, -1]]
        v = rng.lognormal(12, 0.4, n) * (0.6 + 1.4 * x ** 2)
        out.append(np.c_[o, np.maximum(o, path.max(1)), np.minimum(o, path.min(1)), path[:, -1], v])
        idx.append(pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=n, freq="min", tz=NY))
        px = path[-1, -1]
    df = pd.DataFrame(np.vstack(out), columns=COLS, index=idx[0].append(idx[1:]))
    df[COLS[:4]] = df[COLS[:4]].round(2)
    return df
