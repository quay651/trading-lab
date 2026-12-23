"""The setups. Each one takes a Day and yields Signals in time order.
A setup may only use 5-minute bars up to and including the one it signals on;
tests.py checks that for every setup listed in SETUPS.

To add one: write the function, then add it to SETUPS with a thesis, an
invalidation and a SMALL grid. No thesis, no entry."""
import zlib
from itertools import product

import numpy as np

from engine import Signal


def vwap_reclaim(d, bars):
    """Price holds one side of VWAP for `bars` 5-min closes, then closes back across."""
    side = np.sign(d.c5 - d.vwap5)
    for i in range(bars, len(side)):
        s = int(side[i])
        if s and (side[i - bars:i] == -s).all():
            seg = slice(i - bars, i + 1)
            yield Signal(int(d.t5[i]), s, d.l5[seg].min() if s > 0 else d.h5[seg].max())


def opening_range(d, minutes, stop_at):
    """First 5-min close outside the opening range, before noon."""
    n = int(np.searchsorted(d.t5, 570 + minutes, side="right"))
    if n == 0 or n >= len(d.t5):
        return
    hi, lo = d.h5[:n].max(), d.l5[:n].min()
    for i in range(n, len(d.t5)):
        if d.t5[i] > 720:
            return
        s = 1 if d.c5[i] > hi else -1 if d.c5[i] < lo else 0
        if s:
            stop = (hi + lo) / 2 if stop_at == "middle" else (lo if s > 0 else hi)
            yield Signal(int(d.t5[i]), s, stop)
            return


def prior_day_levels(d, mode):
    """break: a 5-min close through yesterday's high or low. reject: a poke through that closes back."""
    if d.pdh is None:
        return
    used = set()
    for i in range(1, len(d.t5)):
        for lvl, up in ((d.pdh, 1), (d.pdl, -1)):
            if lvl in used:
                continue
            inside = up * (d.c5[i - 1] - lvl) <= 0          # last close was inside yesterday's range
            closed_through = up * (d.c5[i] - lvl) > 0
            poked = up * ((d.h5[i] if up > 0 else d.l5[i]) - lvl) > 0
            if mode == "break" and inside and closed_through:
                used.add(lvl)
                yield Signal(int(d.t5[i]), up, d.l5[i - 1:i + 1].min() if up > 0 else d.h5[i - 1:i + 1].max())
            elif mode == "reject" and inside and poked and not closed_through:
                used.add(lvl)
                yield Signal(int(d.t5[i]), -up, d.h5[i] if up > 0 else d.l5[i])


def coin_flip(d):
    """Control group: random time, random side. It must NOT look profitable."""
    rng = np.random.default_rng(zlib.crc32(str(d.date).encode()))
    i = int(rng.integers(3, 60))
    s = int(rng.choice([-1, 1]))
    if i < len(d.c5):
        yield Signal(int(d.t5[i]), s, d.c5[i] * (1 - s * 0.002))


def grid(**kw):
    return [dict(zip(kw, v)) for v in product(*kw.values())]


SETUPS = {
    "VWAP reclaim": dict(
        fn=vwap_reclaim, grid=grid(bars=[3, 6], target_r=[1, 2]),
        thesis="Traders leaning the wrong side of VWAP get trapped when price takes it back.",
        dead="The extreme of the move before the reclaim breaks."),
    "Opening range break": dict(
        fn=opening_range, grid=grid(minutes=[15, 30], stop_at=["middle", "far side"], target_r=[1, 2]),
        thesis="The first real imbalance of the day tends to carry on.",
        dead="Price falls back to the middle or far side of the opening range."),
    "Prior-day levels": dict(
        fn=prior_day_levels, grid=grid(mode=["break", "reject"], target_r=[1, 2]),
        thesis="Orders sit at yesterday's high and low, so price either runs through or snaps back.",
        dead="Price trades back past the bar that gave the signal."),
}
CONTROL = dict(fn=coin_flip, grid=grid(target_r=[1, 2]),
               thesis="None. Random entries, to check the lab itself.", dead="A 0.2% move against it.")
