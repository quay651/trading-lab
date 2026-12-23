"""Things worth knowing before acting on a setup: earnings dates, volume, chasing."""
import datetime as dt
import json
import time

import numpy as np

import data
from patterns import CHASE

SOON = 14            # days
# Share of a normal day's volume traded by each minute after the open (typical U shape)
CURVE = ([0, 15, 30, 60, 120, 180, 240, 300, 360, 390], [0, .09, .14, .22, .36, .47, .56, .67, .82, 1])


def earnings(symbols, today, refresh_days=3):
    """{symbol: 'YYYY-MM-DD' or None}. Kept for a few days; a failed lookup is just unknown."""
    f = data.CACHE / "earnings.json"
    have = json.loads(f.read_text()) if f.exists() else {}
    old = (today - dt.timedelta(days=refresh_days)).isoformat()
    need = [s for s in symbols if s not in have or have[s][1] < old or (have[s][0] or "9999") < today.isoformat()]
    if need:
        import yfinance as yf
        failed = 0
        for s in need:
            try:
                dates = [d for d in (yf.Ticker(s.replace(".", "-")).calendar or {}).get("Earnings Date", []) if d >= today]
                have[s] = [min(dates).isoformat() if dates else None, today.isoformat()]
            except Exception:
                failed += 1
                if failed >= 8:
                    print("  Yahoo isn't giving earnings dates right now. Showing them as unknown.")
                    break
            time.sleep(0.15)
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps(have))
    return {s: (have.get(s) or [None])[0] for s in symbols}


def volume_ratio(x, minutes=None):
    """Volume against its 20-day average. During the day, scaled for how much of the day has passed."""
    s, q, n = x["s"], x["q"], len(x["s"].c) - 1
    i = q.hit if x["stage"] == "Breakout" else n
    normal = max(float(s.v[max(0, i - 20):i].mean()), 1.0)
    share = float(np.interp(minutes, *CURVE)) if minutes is not None and i == n else 1.0
    return float(s.v[i]) / normal / max(share, 0.05)


def checks(x, earn, today, minutes=None):
    """[[ok, text], ...] in plain words."""
    s, q, out = x["s"], x["q"], []
    n = len(s.c) - 1
    if x["stage"] in ("Breakout", "Live"):
        v = volume_ratio(x, minutes)
        when = "Volume is running at" if x["stage"] == "Live" else "Breakout volume was"
        out.append([v >= 1.3, f"{when} {v:.1f} times normal" + ("" if v >= 1.3 else ", which is weak")])
        past = s.c[n] / q.trigger(n) - 1
        late = -x["gap"] > CHASE
        out.append([not late, f"Price is {past:.1%} past the trigger" + (", so buying here is chasing" if late else "")])
    if earn:
        days = (dt.date.fromisoformat(earn) - today).days
        d = dt.date.fromisoformat(earn)
        text = f"Earnings around {d:%b} {d.day}, in {days} day{'' if days == 1 else 's'}"
        out.append([days > SOON, text + ("" if days > SOON else ". A gap can jump past your stop")])
    for t in q.notes:
        if t.startswith("Deep handle"):
            out.append([False, t.rstrip(".").replace("Deep handle: it", "The handle is deep. It")])
        if "fell back" in t or "Slipped" in t:
            out.append([False, t.rstrip(".")])
    return out
