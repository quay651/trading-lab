"""Finds chart patterns the way a careful person would: from swing highs and lows.

Nothing here looks ahead. A swing high only counts once enough later bars have
confirmed it, and the same code runs for today's scan and for the backtest."""
from dataclasses import dataclass, field

import numpy as np

K = 5            # bars on each side that make a swing high or low
NEAR = 1.5       # "close to breaking out": within this many ATRs of the trigger
FRESH = 3        # a breakout is news for this many days
CHASE = 1.5      # this many ATRs past the trigger is chasing
COOLDOWN = 20    # days before the same pattern on the same stock counts as a new trade

PATTERNS = {
    "Cup and handle": dict(
        seen="A rounded base between two similar highs, then a smaller pullback.",
        thesis="Sellers from the first high are used up; the handle shakes out the last of them.",
        trig="the right rim"),
    "Falling wedge": dict(
        seen="Lower highs and lower lows squeezing together, highs falling faster.",
        thesis="Selling is losing force. A close above the upper line says buyers have taken over.",
        trig="the upper line"),
    "Ascending triangle": dict(
        seen="A flat ceiling with rising lows underneath.",
        thesis="Buyers pay more on each dip while one level holds sellers.",
        trig="the ceiling"),
    "Double bottom": dict(
        seen="Two lows at about the same price with a clear bounce between them.",
        thesis="Sellers failed twice at the same price.",
        trig="the middle peak"),
    "Bull flag": dict(
        seen="A fast run up, then a short, shallow pause.",
        thesis="Holders aren't selling into strength, so the move may continue.",
        trig="the top of the run"),
}


@dataclass
class Setup:
    kind: str
    born: int                 # bar on which it could first be known
    i0: int                   # lines are price + slope * (bar - i0)
    trig: float
    trig_s: float
    dead: float
    dead_s: float
    expires: int
    start: int                # first bar of the pattern
    lines: list               # [[(bar, price), ...], ...] to draw
    curve: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    earliest: int = 0         # breakouts before this bar don't count
    hit: int = -1             # breakout bar
    touch: int = -1           # first bar that traded above the trigger
    repeat: bool = False      # fired again within the cooldown; shown, but not counted twice in the backtest

    def trigger(self, i):
        return self.trig + self.trig_s * (i - self.i0)

    def invalid(self, i):
        return self.dead + self.dead_s * (i - self.i0)


def atr(s, n=20):
    pc = np.r_[s.c[0], s.c[:-1]]
    tr = np.maximum(s.h, pc) - np.minimum(s.l, pc)
    cs = np.cumsum(np.r_[0, tr])
    i = np.arange(1, len(tr) + 1)
    lo = np.maximum(i - n, 0)
    return (cs[i] - cs[lo]) / (i - lo)


def swings(x, k):
    """Bars higher than the k before and at least as high as the k after."""
    if len(x) < 2 * k + 1:
        return np.array([], int)
    w = np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1)
    m = w[:, k]
    return np.flatnonzero((m > w[:, :k].max(1)) & (m >= w[:, k + 1:].max(1))) + k


def _hull(idx, val, sign):
    """Line from the latest swing back to an earlier one with every swing between on the right side of it."""
    b = idx[-1]
    j = idx[b - idx >= 15]
    if not len(j):
        return None
    slope = (val[b] - val[j]) / (b - j)
    a = j[np.argmin(sign * slope)]
    return a, b, (val[b] - val[a]) / (b - a)


def _channel(s, A, t, H, L):
    """Falling wedge or ascending triangle."""
    H, L = H[(H >= t - 130) & (H <= t - K)], L[(L >= t - 130) & (L <= t - K)]
    if len(H) < 2 or len(L) < 2:
        return None
    u, w = _hull(H, s.h, 1), _hull(L, s.l, -1)
    if not u or not w:
        return None
    x0, a = max(u[0], w[0]), A[t]
    n = t - x0
    if n < 25 or n < 0.5 * (t - min(u[0], w[0])):          # both lines must cover a similar stretch
        return None
    up = lambda i: s.h[u[1]] + u[2] * (i - u[1])
    dn = lambda i: s.l[w[1]] + w[2] * (i - w[1])
    w0, w1 = up(x0) - dn(x0), up(t) - dn(t)
    if not 0 < w1 <= 0.6 * w0 or w0 < 4 * a:
        return None
    x = np.arange(x0, t + 1)
    if (np.abs(s.o[x[1:]] - s.c[x[:-1]]) > 3 * A[x[1:] - 1]).any():    # a news gap is not a squeeze
        return None
    if (s.c[x] > up(x) + 0.25 * a).any() or (s.c[x] < dn(x) - 0.25 * a).any() or s.c[t] > up(t):
        return None
    hs, ls = H[H >= u[0]], L[L >= w[0]]
    touches = (np.abs(s.h[hs] - up(hs)) < 0.75 * a).sum() + (np.abs(s.l[ls] - dn(ls)) < 0.75 * a).sum()
    if touches < 5:                                         # each line has two by construction
        return None
    du, dl = u[2] * n, w[2] * n
    if du < -3 * a and dl < 0:
        kind = "Falling wedge"
    elif abs(du) <= a and dl >= 2.5 * a:
        kind = "Ascending triangle"
    else:
        return None
    apex = int(t + w1 / (w[2] - u[2]))
    return Setup(kind, t, t, up(t), u[2], dn(t) - 0.5 * a, w[2], min(apex, t + 40), min(u[0], w[0]),
                 [[(u[0], s.h[u[0]]), (None, up)], [(w[0], s.l[w[0]]), (None, dn)]])


def _double_bottom(s, A, t, L):
    b, a = L[-1], A[t]
    if b != t - K:
        return None
    for i in L[(L >= b - 100) & (L <= b - 15)]:
        lo = min(s.l[i], s.l[b])
        if abs(s.l[i] - s.l[b]) > a or s.l[i:b + 1].min() < lo - 0.25 * a:
            continue
        p = i + int(np.argmax(s.h[i:b + 1]))
        neck = s.h[p]
        if neck - max(s.l[i], s.l[b]) < 4 * a or not 0.2 <= (p - i) / (b - i) <= 0.8:
            continue
        before = max(0, i - 60)
        if i - before < 20 or s.h[before:i].max() < neck + a or (s.c[b:t + 1] > neck).any():
            continue
        q = before + int(np.argmax(s.h[before:i]))
        return Setup("Double bottom", t, t, neck, 0, lo - 0.25 * a, 0, t + 40, q,
                     [[(q, s.h[q]), (i, s.l[i]), (p, neck), (b, s.l[b])], [(p, neck), (None, lambda x, n=neck: n)]])
    return None


def _cup(s, A, t, H):
    b, a = H[-1], A[t]
    if b != t - K:
        return None
    for i in H[(H >= b - 200) & (H <= b - 30)]:
        lo_i = i + int(np.argmin(s.l[i:b + 1]))
        rim, low = min(s.h[i], s.h[b]), s.l[lo_i]
        depth = s.h[b] - low
        if not 0.12 <= (rim - low) / rim <= 0.45 or rim - low < 6 * a or abs(s.h[i] - s.h[b]) > 0.25 * depth:
            continue
        if not 0.2 <= (lo_i - i) / (b - i) <= 0.8 or s.h[i + 1:b].max() > max(s.h[i], s.h[b]):
            continue
        if (s.c[i:b + 1] < (rim + low) / 2).mean() < 0.4:      # a V, not a cup
            continue
        dead = s.h[b] - 0.55 * depth
        if (s.c[b:t + 1] < dead).any() or (s.c[b + 1:t + 1] > s.h[b]).any():
            continue
        return Setup("Cup and handle", t, t, s.h[b], 0, dead, 0, b + 45, i, [[(b, s.h[b]), (None, lambda x, n=s.h[b]: n)]],
                     curve=[(i, s.h[i]), (lo_i, low), (b, s.h[b])], earliest=b + K)
    return None


def _flag(s, A, t, H3):
    b = H3[-1]
    if b != t - 3 or b < 80:
        return None
    p = b - 15 + int(np.argmin(s.l[b - 15:b + 1]))
    rise = s.h[b] - s.l[p]
    if rise < 6 * A[p] or rise / s.l[p] < 0.08 or b - p < 3 or s.h[b] < s.h[b - 60:b].max():
        return None
    dead = s.h[b] - 0.5 * rise
    if (s.c[b:t + 1] < dead).any() or (s.c[b + 1:t + 1] > s.h[b]).any():
        return None
    return Setup("Bull flag", t, t, s.h[b], 0, dead, 0, b + 20, p,
                 [[(p, s.l[p]), (b, s.h[b])], [(b, s.h[b]), (None, lambda x, n=s.h[b]: n)]], earliest=b + K)


def find(s, touches=False):
    """Walk one stock's history. Returns (breakouts, setups still open at the end, ATR).
    touches=True returns every setup that traded above its trigger, closed there or not."""
    n, A = len(s.c), atr(s)
    H, L, H3 = swings(s.h, K), swings(-s.l, K), swings(s.h, 3)
    events = sorted({int(i) + K for i in H} | {int(i) + K for i in L} | {int(i) + 3 for i in H3})
    is_h, is_l, is_h3 = set((H + K).tolist()), set((L + K).tolist()), set((H3 + 3).tolist())
    live, done, last_hit, at, touched = {}, [], {}, {}, []

    def advance(kind, to):
        """Move a live setup forward to bar `to`: does it break out, fail or run out of time?"""
        q = live[kind]
        for i in range(at[kind] + 1, to + 1):
            if i > q.expires or s.c[i] < q.invalid(i) or (s.c[i] > q.trigger(i) and i < q.earliest):
                del live[kind]
                return
            if q.touch < 0 and i >= q.earliest and s.h[i] > q.trigger(i):
                q.touch = i
                touched.append(q)
            if s.c[i] > q.trigger(i):
                q.hit = i
                del live[kind]
                q.repeat = i - last_hit.get(kind, -999) <= COOLDOWN
                if not q.repeat:
                    last_hit[kind] = i
                done.append(q)
                return
        at[kind] = to

    for t in events:
        if t < 60 or t >= n:
            continue
        for kind in list(live):
            advance(kind, t)
        h, l = H[:np.searchsorted(H, t - K, "right")], L[:np.searchsorted(L, t - K, "right")]
        new = []
        if len(h) and len(l) and (t in is_h or t in is_l):
            new.append(_channel(s, A, t, h, l))
        if len(l) and t in is_l:
            new.append(_double_bottom(s, A, t, l))
        if len(h) and t in is_h:
            new.append(_cup(s, A, t, h))
        if t in is_h3:
            new.append(_flag(s, A, t, H3[:np.searchsorted(H3, t - 3, "right")]))
        for q in new:
            if q and q.invalid(t) <= s.c[t] <= q.trigger(t):
                live[q.kind], at[q.kind] = q, t
    for kind in list(live):
        advance(kind, n - 1)
    return touched if touches else done, list(live.values()), A


def today(s):
    """What to point out on the latest bar."""
    done, live, A = find(s)
    n = len(s.c) - 1
    out = []
    for q in live + [q for q in done if n - q.hit < FRESH and s.c[n] > q.trigger(n)]:
        gap = (q.trigger(n) - s.c[n]) / A[n]
        stage = "Breakout" if q.hit >= 0 else "Close" if gap <= NEAR else "Forming"
        if q.kind == "Cup and handle":
            pull = (q.trig - s.l[q.curve[2][0]:].min()) / (q.trig - q.curve[1][1])
            if pull > 0.38:
                q.notes.append(f"Deep handle: it gave back {pull:.0%} of the cup.")
        if stage == "Breakout":
            vol = s.v[q.hit] / max(s.v[max(0, q.hit - 20):q.hit].mean(), 1)
            q.notes.append(f"Breakout volume was {vol:.1f} times normal." + ("" if vol >= 1.3 else " That's weak."))
            if -gap > CHASE:
                q.notes.append(f"Chasing: price is already {s.c[n] / q.trigger(n) - 1:.1%} past the trigger.")
        out.append(dict(s=s, q=q, stage=stage, gap=float(gap)))
    return out


def live(s):
    """During the day: s ends with today's unfinished bar. Patterns come from finished days
    only; today's price is then held against their triggers. Nothing is confirmed yet."""
    n = len(s.c) - 1
    past = s.upto(n)
    A, price, out = atr(past)[-1], s.c[n], []
    for x in today(past):
        q = x["q"]
        trig = q.trigger(n)
        gap = float((trig - price) / A)
        if x["stage"] == "Breakout":
            if price <= trig:
                q.notes.append("Slipped back under the trigger today.")
            q.notes = [t for t in q.notes if not t.startswith("Chasing")]
            stage = "Breakout"
        elif n > q.expires or price < q.invalid(n) or (price > trig and n < q.earliest):
            continue
        else:
            stage = "Live" if price > trig else "Close" if gap <= NEAR else "Forming"
            if stage != "Live" and s.h[n] > trig:
                q.notes.append("Traded above the trigger today, then fell back.")
        if price > trig and -gap > CHASE:
            q.notes.append(f"Chasing: price is already {price / trig - 1:.1%} past the trigger.")
        out.append(dict(s=s, q=q, stage=stage, gap=gap))
    return out
