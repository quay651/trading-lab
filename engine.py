"""Turns bars into trading days, and signals into trades.

Rules that keep the results honest:
 * A signal comes from finished 5-minute bars. Entry is the next 1-minute open.
 * If the stop and the target are both touched in the same minute, the stop counts.
 * If price gaps through the stop, the fill is the worse price.
 * A target needs price to trade THROUGH it, not just touch it.
 * Every trade pays costs both ways and is closed 5 minutes before the bell.
"""
import datetime as dt
from dataclasses import dataclass

import numpy as np

OPEN = 570            # 9:30 in minutes after midnight
MIN_RISK = 0.0005     # stops tighter than 0.05% of price are widened to that
LAST_ENTRY = 30       # no entries in the last 30 minutes
MAX_TRADES = 2        # per setup per day


def session_close(d):
    """Regular close in minutes after midnight; 1:00 pm on NYSE half days."""
    thanksgiving = 22 + (3 - dt.date(d.year, 11, 22).weekday()) % 7
    half = ((d.month, d.day) == (11, thanksgiving + 1)
            or ((d.month, d.day) in ((7, 3), (12, 24)) and d.weekday() < 4))
    return 780 if half else 960


@dataclass
class Day:
    date: dt.date
    close: int            # session close, minutes after midnight
    m: np.ndarray         # 1-minute bar start times
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray
    pdh: float | None     # previous session high / low
    pdl: float | None

    def __post_init__(self):
        b = (self.m - OPEN) // 5
        first = np.flatnonzero(np.r_[True, b[1:] != b[:-1]])
        last = np.r_[first[1:], len(b)] - 1
        self.t5 = OPEN + (b[first] + 1) * 5            # when each 5-min bar is finished
        self.o5, self.c5 = self.o[first], self.c[last]
        self.h5 = np.maximum.reduceat(self.h, first)
        self.l5 = np.minimum.reduceat(self.l, first)
        pv = np.cumsum((self.h + self.l + self.c) / 3 * self.v)
        self.vwap5 = (pv / np.maximum(np.cumsum(self.v), 1e-9))[last]


@dataclass
class Signal:
    t: int                # minute the signal is known
    side: int             # +1 long, -1 short
    stop: float


def make_days(df):
    """Regular hours only. Days with over 10% of minutes missing are skipped."""
    mins = np.asarray(df.index.hour * 60 + df.index.minute)
    df = df.assign(m=mins)[mins >= OPEN]
    days, skipped, prev = [], [], None
    for d, g in df.groupby(df.index.date):
        close = session_close(d)
        g = g[g.m < close]
        if len(g) < 0.9 * (close - OPEN):
            skipped.append(d)
            prev = None                       # its high and low can't be trusted
            continue
        a = {k: g[k].to_numpy() for k in "mohlcv"}
        days.append(Day(d, close, **a, pdh=prev and prev[0], pdl=prev and prev[1]))
        prev = (a["h"].max(), a["l"].min())
    return days, skipped


def simulate(day, sig, target_r, cost):
    """Play one signal forward. Returns a trade dict, or None if it can't be taken."""
    i = int(np.searchsorted(day.m, sig.t))
    end = int(np.searchsorted(day.m, day.close - 5))    # bars before the forced exit
    if i >= end or day.m[i] > day.close - LAST_ENTRY:
        return None
    s, entry, stop = sig.side, day.o[i], sig.stop
    risk = s * (entry - stop)
    if risk <= 0:
        return None                                     # already invalidated
    if risk < MIN_RISK * entry:
        risk = MIN_RISK * entry
        stop = entry - s * risk
    target = entry + s * target_r * risk
    lo, hi = (day.l, day.h) if s > 0 else (day.h, day.l)
    hit_stop = np.flatnonzero(s * (lo[i:end] - stop) <= 0)
    hit_tgt = np.flatnonzero(s * (hi[i:end] - target) > 0)
    js = hit_stop[0] if len(hit_stop) else 10 ** 6
    jt = hit_tgt[0] if len(hit_tgt) else 10 ** 6
    if js == jt == 10 ** 6:
        j, px, why = end - 1, day.c[end - 1], "time"
    elif js <= jt:
        j = i + js
        px, why = (min(stop, day.o[j]) if s > 0 else max(stop, day.o[j])), "stop"
    else:
        j, px, why = i + jt, target, "target"
    gross = s * (px - entry) / risk
    return dict(date=day.date, side=s, t_in=int(day.m[i]), t_out=int(day.m[j]), entry=entry, stop=stop,
                target=target, exit=px, why=why, gross=gross, r=gross - 2 * cost / risk)


def run(days, setup, params, cost):
    params = dict(params)
    target_r = params.pop("target_r")
    out = []
    for k, day in enumerate(days):
        busy, n = -1, 0
        for sig in setup(day, **params):
            if sig.t <= busy:
                continue                                # one position at a time
            t = simulate(day, sig, target_r, cost)
            if t:
                out.append(t | {"k": k})
                busy, n = t["t_out"], n + 1
                if n == MAX_TRADES:
                    break
    return out
