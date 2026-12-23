"""Daily bars for many stocks. Cached, and topped up on each run."""
import csv
import datetime as dt
import time
import zoneinfo
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

import data

HERE = Path(__file__).parent
COLS = ["o", "h", "l", "c", "v"]


@dataclass
class Stock:
    sym: str
    name: str
    d: np.ndarray      # dates
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray

    def upto(self, n):
        return Stock(self.sym, self.name, *(getattr(self, k)[:n] for k in "dohlcv"))


def _members():
    with open(HERE / "sp500.csv", encoding="utf-8") as f:
        return {r["Symbol"]: r["Security"] for r in csv.DictReader(f)}


def ticker(text, members):
    """'tesla' means TSLA. Only an unmistakable S&P 500 company name of 5+ letters is translated."""
    up = text.strip().upper()
    if up in members or len(up) < 5:
        return up
    hits = [s for s, n in members.items() if n.upper() == up]
    hits = hits or [s for s, n in members.items() if n.upper().replace(",", " ").split()[0] == up]
    return hits[0] if len(hits) == 1 else up


def watchlist():
    lines = (HERE / "watchlist.txt").read_text(encoding="utf-8").splitlines()
    members = _members()
    return list(dict.fromkeys(ticker(s, members) for s in (ln.split("#")[0].strip() for ln in lines) if s))


def universe():
    names = _members()
    for s in watchlist():
        names.setdefault(s, s)
    return names


def _alpaca(symbols, start, end, keys):
    rows = []
    for i in range(0, len(symbols), 100):
        token = None
        while True:
            p = dict(symbols=",".join(symbols[i:i + 100]), timeframe="1Day", start=start.isoformat(),
                     end=end.isoformat(), limit=10000, feed="sip", adjustment="split")
            if token:
                p["page_token"] = token
            j = data._get(p, keys)
            for s, bars in (j.get("bars") or {}).items():
                rows += [(s, b["t"][:10], b["o"], b["h"], b["l"], b["c"], b["v"]) for b in bars]
            token = j.get("next_page_token")
            time.sleep(0.35)
            if not token:
                break
    return pd.DataFrame(rows, columns=["sym", "d"] + COLS)


def _yahoo(symbols, start, end, keys=None, batch=50):
    """Yahoo Finance through the yfinance library. No account, but unofficial: it can
    slow down or refuse for a while. Prices are adjusted for splits, not dividends."""
    try:
        import yfinance as yf
    except ImportError:
        raise SystemExit("One more install is needed: pip install -r requirements.txt")
    parts, left, open_close = [], list(symbols), {}
    for attempt in range(3):
        missed = []
        for i in range(0, len(left), batch):
            group = {s.replace(".", "-"): s for s in left[i:i + batch]}      # BRK.B is BRK-B on Yahoo
            try:
                raw = yf.download(list(group), start=start.date().isoformat(),
                                  end=(end.date() + dt.timedelta(days=2)).isoformat(), interval="1d",
                                  auto_adjust=False, group_by="ticker", progress=False, threads=4, timeout=30)
            except Exception as e:
                print(f"  Yahoo error: {str(e)[:120]}")
                raw = None
            for y, s in group.items():
                got = None
                if raw is not None and len(raw) and y in raw.columns.get_level_values(0):
                    got = raw[y][["Open", "High", "Low", "Close", "Volume"]]
                    got = got.dropna(subset=["Open", "High", "Low"])
                    if len(got) and pd.isna(got.Close.iloc[-1]):         # latest day without a close yet
                        open_close[s] = got.iloc[-1:]
                    got = got.dropna()
                if got is None or not len(got):
                    missed.append(s)
                    continue
                got = got.set_axis(COLS, axis=1).astype(float)
                got.insert(0, "d", got.index.strftime("%Y-%m-%d"))
                got.insert(0, "sym", s)
                parts.append(got.reset_index(drop=True))
            if len(left) > batch:
                print(f"  {min(i + batch, len(left))} of {len(left)}", flush=True)
                time.sleep(2)
        left = missed
        if not left or attempt == 2:
            break
        wait = 60 if len(left) > 20 else 5
        print(f"  {len(left)} didn't come through. Trying them again in {wait} seconds ...", flush=True)
        time.sleep(wait)
    if left:
        print(f"  Yahoo had nothing for: {', '.join(left[:15])}{' ...' if len(left) > 15 else ''}")
        if len(left) > 20:
            print("  That many usually means Yahoo is limiting you. What did arrive is saved; run again in an hour.")
    if open_close:
        parts += _fill_close(yf, open_close, batch)
    return pd.concat(parts) if parts else pd.DataFrame(columns=["sym", "d"] + COLS)


def _fill_close(yf, rows, batch):
    """Yahoo often leaves the newest day's close blank for hours. Use the last 5-minute
    price instead. It can differ by a few cents; the official close replaces it on the next run."""
    out, syms = [], list(rows)
    for i in range(0, len(syms), batch):
        group = {s.replace(".", "-"): s for s in syms[i:i + batch]}
        try:
            raw = yf.download(list(group), period="1d", interval="5m", auto_adjust=False, group_by="ticker",
                              progress=False, threads=4, timeout=30)
        except Exception as e:
            print(f"  Yahoo error: {str(e)[:120]}")
            continue
        for y, s in group.items():
            if raw is None or not len(raw) or y not in raw.columns.get_level_values(0):
                continue
            c = raw[y]["Close"].dropna()
            day = rows[s].index[-1].strftime("%Y-%m-%d")
            if len(c) and c.index[-1].tz_convert(data.NY).strftime("%Y-%m-%d") == day:
                r, px = rows[s].iloc[-1], float(c.iloc[-1])
                v = float(r.Volume) if pd.notna(r.Volume) else 0.0
                out.append(pd.DataFrame([(s, day, r.Open, max(r.High, px), min(r.Low, px), px, v)],
                                        columns=["sym", "d"] + COLS))
        time.sleep(1)
    print(f"  Filled {len(out)} of {len(syms)} missing closes for the latest day.")
    return out


def ny_now():
    return dt.datetime.now(dt.timezone.utc).astimezone(zoneinfo.ZoneInfo(data.NY))


def load(source="yahoo", first_year=2016, live=False):
    """live=True keeps today's unfinished bar in what is returned. It is never saved."""
    names, f = universe(), data.CACHE / f"daily_{source}.pkl"
    fetch = dict(yahoo=_yahoo, alpaca=_alpaca)[source]
    data.CACHE.mkdir(exist_ok=True)
    end = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) - dt.timedelta(minutes=20)
    start = dt.datetime(first_year, 1, 1, tzinfo=dt.timezone.utc)
    old = pd.read_pickle(f) if f.exists() else pd.DataFrame(columns=["sym", "d"] + COLS)
    if len(old) and old.d.min() > f"{first_year}-02-01":
        old = old.iloc[:0]                               # asked for more history than is cached
    keys, have = data.get_keys() if source == "alpaca" else None, set(old.sym)
    parts, full = [old], [s for s in names if s not in have]
    if have:
        print("  adding the latest days ...", flush=True)
        since = dt.datetime.fromisoformat(old.d.max() + "T00:00:00+00:00") - dt.timedelta(days=10)
        new = fetch([s for s in names if s in have], since, end, keys)
        # a split rewrites old prices, so any stock whose overlap moved is downloaded again
        both = new.merge(old, on=["sym", "d"], suffixes=("", "_old"))
        moved = set(both.sym[(both.c / both.c_old - 1).abs() > 0.01])
        full += sorted(moved)
        parts = [old[~old.sym.isin(moved)], new[~new.sym.isin(moved)]]
    if full:
        print(f"  downloading {len(full)} stocks since {first_year} (a few minutes the first time) ...", flush=True)
        parts.append(fetch(full, start, end, keys))
    parts = [p for p in parts if len(p)]
    if not parts:
        raise SystemExit("No prices came back. Check your internet connection, or run again in an hour.")
    df = pd.concat(parts).drop_duplicates(["sym", "d"], keep="last")
    df = df.sort_values(["sym", "d"], ignore_index=True)
    ny = ny_now()
    done = df
    if ny.hour * 60 + ny.minute < 980:                   # an unfinished day must not count as a close
        done = df[df.d < ny.date().isoformat()]
    done.to_pickle(f)
    out = df if live else done
    return to_stocks(out[out.sym.isin(names)], names)


def load_csv(path):
    """CSV with columns date, open, high, low, close, volume, name (the ticker)."""
    df = pd.read_csv(path)
    df.columns = [c.lower() for c in df.columns]
    df = df.rename(columns=dict(date="d", open="o", high="h", low="l", close="c", volume="v", name="sym"))
    return to_stocks(df.dropna().sort_values(["sym", "d"]), {})


def to_stocks(df, names):
    """Rows with no trading are dropped, and so is everything before a frozen stretch
    (5 days in a row with no range), which is filler rather than real prices."""
    out, trimmed = [], []
    for s, g in df.groupby("sym"):
        g = g[(g.v > 0) & (g.l > 0)]
        flat = (g.h <= g.l).to_numpy()
        run = np.flatnonzero(np.convolve(flat, np.ones(5), "valid") == 5) if len(flat) >= 5 else []
        if len(run):
            g = g.iloc[run[-1] + 5:]
            trimmed.append(s)
        if len(g) >= 150:
            out.append(Stock(s, names.get(s, s), g.d.to_numpy("datetime64[D]"),
                             *(g[k].to_numpy(float) for k in COLS)))
    if trimmed:
        print(f"  Dropped frozen early prices for: {', '.join(trimmed)}")
    return out


# ---------- Made-up data ----------
def _walk(rng, dates, closes, sym, name, vol):
    n = len(closes)
    o = np.r_[closes[0], closes[:-1]] * np.exp(rng.normal(0, vol * 0.3, n))
    hi = np.maximum(o, closes) * np.exp(np.abs(rng.normal(0, vol * 0.45, n)))
    lo = np.minimum(o, closes) * np.exp(-np.abs(rng.normal(0, vol * 0.45, n)))
    return Stock(sym, name, dates, o, hi, lo, closes, rng.lognormal(14, 0.35, n))


def traced(points, dates, sym, name, vol=0.011, seed=1):
    """A price path through (bars before the end, price) points, with noise between them."""
    rng = np.random.default_rng(seed)
    n = len(dates)
    x, y = [n - 1 - p[0] for p in points], [p[1] for p in points]
    first = np.exp(np.cumsum(rng.normal(0, vol, x[0])[::-1]))[::-1] * y[0] if x[0] else np.array([])
    base = np.interp(np.arange(x[0], n), x, y)
    return _walk(rng, dates, np.r_[first, base * np.exp(rng.normal(0, vol * 0.25, n - x[0]))], sym, name, vol)


# Rough traces of two example charts: a cup still in its handle, and a wedge that broke out.
CUP = [(144, 106), (140, 109.5), (136, 104), (132, 109.5), (130, 105), (125, 108.5), (111, 117.5), (105, 113),
    (104, 107), (98, 108.5), (97, 104), (91, 105), (89, 102), (83, 105.5), (73, 99), (70, 102), (66, 95.5), (62,
    92), (60, 93.5), (55, 92.5), (53, 92), (48, 95), (42, 100), (40, 105.5), (33, 113.5), (31, 108.5), (27,
    112), (21, 106.5), (16, 113), (12, 119.5), (10, 115), (8, 109), (4, 107), (0, 112.7)]
WEDGE = [(118, 53), (116, 53.5), (113, 50.5), (109, 44.5), (107, 46.5), (101, 39), (99, 43), (96, 47.5), (92,
    54), (89, 58), (86, 55), (82, 61), (79, 54), (74, 55.5), (71, 51), (66, 48), (63, 50.5), (58, 45.5), (54,
    47.5), (51, 45), (48, 40.5), (44, 38), (40, 37.5), (37, 41.5), (34, 38.5), (32, 34), (26, 37.5), (21, 34),
    (18, 34), (13, 41.2), (10, 37.5), (9, 39), (4, 32.7), (2, 34.5), (1, 35.5), (0, 42.3)]


def sample(n_stocks=150, n=1250, seed=4):
    rng = np.random.default_rng(seed)
    dates = np.busday_offset("2021-03-01", np.arange(n), roll="forward")
    market = rng.normal(0.0003, 0.008, n)
    out = []
    for i in range(n_stocks):
        vol = rng.uniform(0.009, 0.022)
        c = rng.uniform(30, 200) * np.exp(np.cumsum(market + rng.normal(0, vol, n)))
        out.append(_walk(rng, dates, c, f"FAKE{i + 1}", "Made-up stock", vol))
    out.append(traced(CUP, dates, "DEMO-CUP", "Traced from your UPS chart"))
    out.append(traced(WEDGE, dates, "DEMO-WEDGE", "Traced from your MP chart", 0.016))
    out[-1].v[-1] *= 4
    return out
