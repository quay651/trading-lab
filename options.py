"""Calls and puts expiring today (or the nearest date) for the watchlist.

For each contract: what it costs, where it breaks even, and what holding it to expiration
would have returned if the last two years' moves from this time of day happened again,
resized to how jumpy the stock has been lately and with the market's upward drift removed.
Without that, a calm week makes every option look like a bargain.
Costs use the ask, because that is what a buyer pays."""
import datetime as dt
import math

import numpy as np
import pandas as pd

from data import NY
from engine import session_close

YEAR = 390 * 252          # trading minutes
MAX_DAYS = 8              # don't look past the nearest week


def norm(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def value(s, k, minutes, vol, call):
    """Black-Scholes without interest, which is negligible over a few days."""
    if minutes <= 0 or vol <= 0:
        return max(s - k, 0) if call else max(k - s, 0)
    sd = vol * math.sqrt(minutes / YEAR)
    d1 = math.log(s / k) / sd + sd / 2
    c = s * norm(d1) - k * norm(d1 - sd)
    return c if call else c - s + k


def implied(price, s, k, minutes, call):
    lo, hi = 0.01, 8.0
    if not value(s, k, minutes, lo, call) < price < value(s, k, minutes, hi, call):
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if value(s, k, minutes, mid, call) < price else (lo, mid)
    return lo


def past_moves(hours, minute, sessions):
    """Price changes from this time of day to the close `sessions` trading days later.
    minute=None means from the previous close. hours: hourly bars, about two years."""
    h = hours.dropna().copy()
    h.index = h.index.tz_convert(NY)
    m = h.index.hour * 60 + h.index.minute
    h = h[(m >= 570) & (m < 960)]
    days = [g for _, g in h.groupby(h.index.date) if len(g) == 7]          # full days only
    closes = np.array([g.Close.iloc[-1] for g in days])
    if minute is None:
        n = max(sessions, 1)
        return closes[n:] / closes[:-n] - 1
    b = int(np.clip(round((minute - 570) / 60), 0, 6))
    start = np.array([g.Open.iloc[b] for g in days])
    end = closes[sessions:] if sessions else closes
    r = end / start[:len(end)] - 1
    left, had = 960 - minute + 390 * sessions, 390 - 60 * b + 390 * sessions
    return r * math.sqrt(max(left, 1) / had)                                # nudge to the exact minute


def like_now(moves, window=30):
    """Each past move, resized from how jumpy the stock was then to how jumpy it is now."""
    m = moves - moves.mean()
    then = np.array([m[i - window:i].std() for i in range(window, len(m))])
    return m[window:] / np.maximum(then, 1e-6) * m[-window:].std()


def contract(row, s, minutes, moves, call, open_now):
    bid, ask, last, k = (float(row[c]) if pd.notna(row[c]) else 0.0 for c in ("bid", "ask", "lastPrice", "strike"))
    quoted = bid > 0 and ask > 0
    price = ask if quoted else last
    if price < 0.02:
        return None
    end = s * (1 + moves)
    result = (np.maximum(end - k, 0) if call else np.maximum(k - end, 0)) - price
    err = 1.96 * result.std(ddof=1) / math.sqrt(len(result))
    mid = (bid + ask) / 2 if quoted else last
    vol = implied(mid, s, k, minutes, call)
    even = k + price if call else k - price
    return dict(strike=k, cost=round(price * 100), even=round(even, 2), need=round(even / s - 1, 5),
                win=round(float((result > 0).mean()), 3), avg=round(float(result.mean()) * 100, 1), err=round(float(err) * 100, 1),
                spread=round((ask - bid) / mid, 3) if quoted else None, vol=round(vol, 3) if vol else None,
                hour=round((mid - value(s, k, minutes - 60, vol, call)) * 100) if vol and open_now and minutes > 60 else None,
                volume=int(row["volume"]) if pd.notna(row["volume"]) else 0)


def pick_expiry(dates, now):
    """Today's date while today's session is still open, else the next one."""
    minute = now.hour * 60 + now.minute
    for d in sorted(dt.date.fromisoformat(x) for x in dates):
        if d > now.date() or (d == now.date() and minute < session_close(d)):
            return d if (d - now.date()).days <= MAX_DAYS else None
    return None


def analyze(calls, puts, stock, hours, expiry, last_day, now, bars=None):
    """last_day: the latest session with prices. bars: today's 5-minute bars, if there are any."""
    minute = now.hour * 60 + now.minute
    open_now = last_day == now.date() and 570 <= minute < session_close(now.date())
    sessions = int(np.busday_count(last_day, expiry))
    minutes = 390 * sessions + (session_close(last_day) - minute if open_now else 0)
    moves = past_moves(hours, minute if open_now else None, sessions)
    if len(moves) < 130 or minutes <= 0:
        return None
    moves = like_now(moves)
    price = lambda r: (r.bid + r.ask) / 2 if r.bid > 0 and r.ask > 0 else r.lastPrice
    both = calls.merge(puts, on="strike", suffixes=("", "_p"))
    both = both[(both.lastPrice > 0) & (both.lastPrice_p > 0)]
    if not len(both):
        return None
    atm = both.iloc[(both.strike - stock).abs().argmin()]
    c, p = price(calls[calls.strike == atm.strike].iloc[0]), price(puts[puts.strike == atm.strike].iloc[0])
    move = float(c + p)
    # the stock price the options themselves imply, so both sides are judged from the same point
    fair = float(atm.strike + c - p)
    s = fair if abs(fair / stock - 1) < 0.01 else stock
    sides = {}
    for name, table, call in (("call", calls, True), ("put", puts, False)):
        t, picks = table[table.lastPrice > 0], []
        for far in (0, 0.5, 1.0):
            want = s + far * move * (1 if call else -1)
            r = t.iloc[(t.strike - want).abs().argmin()] if len(t) else None
            if r is None or any(q["strike"] == r.strike for q in picks):
                continue
            got = contract(r, s, minutes, moves, call, open_now)
            if got:
                picks.append(got)
        sides[name] = picks
    if not sides["call"] or not sides["put"]:
        return None
    swing = float(np.abs(s * (1 + moves) - atm.strike).mean())       # what a call plus a put has been worth at the end
    top = lambda t: float(t.loc[t.volume.fillna(0).idxmax(), "strike"]) if t.volume.fillna(0).sum() else None
    out = dict(expiry=expiry.isoformat(), today=expiry == now.date(), open=open_now, stock=round(float(stock), 2),
               move=round(move, 2), move_pct=round(move / stock, 5), days=len(moves),
               ratio=round(move / swing, 2), call=sides["call"], put=sides["put"],
               calls=int(calls.volume.fillna(0).sum()), puts=int(puts.volume.fillna(0).sum()),
               top_call=top(calls), top_put=top(puts))
    if open_now and bars is not None and len(bars):
        v = bars.Volume.sum()
        vwap = float(((bars.High + bars.Low + bars.Close) / 3 * bars.Volume).sum() / v) if v else None
        out.update(day_open=round(float(bars.Open.iloc[0]), 2), vwap=round(vwap, 2) if vwap else None)
    return out


def watch(symbols, now):
    """{symbol: analysis}. A stock that fails is left out with the reason."""
    import yfinance as yf
    from spy import table
    out, missed = {}, {}
    for sym in symbols[:12]:
        try:
            t = yf.Ticker(sym.replace(".", "-"))
            expiry = pick_expiry(t.options, now)
            if not expiry:
                missed[sym] = "No options expire in the next week."
                continue
            chain = t.option_chain(expiry.isoformat())
            u = chain.underlying
            last_day = pd.Timestamp(u["regularMarketTime"], unit="s", tz="UTC").tz_convert(NY).date()
            hours = table(yf.download(sym.replace(".", "-"), period="729d", interval="1h", auto_adjust=False, progress=False, timeout=30))
            five = table(yf.download(sym.replace(".", "-"), period="1d", interval="5m", auto_adjust=False, progress=False, timeout=30)).dropna()
            five = five[[i.date() == now.date() for i in five.index.tz_convert(NY)]]
            got = analyze(chain.calls, chain.puts, float(u["regularMarketPrice"]), hours, expiry, last_day, now, five)
            if got:
                out[sym] = got
            else:
                missed[sym] = "Not enough option prices to analyze right now."
        except Exception as e:
            missed[sym] = "Yahoo didn't send option prices this time."
            print(f"  options {sym}: {type(e).__name__} {str(e)[:120]}")
    return dict(at=now.isoformat(timespec="minutes"), stocks=out, missed=missed)
