"""python test_filters.py    checks the filter test on data where the answer is known"""
import numpy as np

import daily
import filters
from patterns import find


def universe(boost):
    stocks = daily.sample(260, 2400, 31)[:-2]
    for s in stocks:
        s.d = np.busday_offset("2016-06-01", np.arange(len(s.c)), roll="forward")
        rng, at = np.random.default_rng(len(s.sym) + int(s.c[0] * 100)), 0
        while True:
            q = next((q for q in find(s)[0] if q.hit > at), None)
            if not q:
                break
            loud = rng.random() < 0.45
            s.v[q.hit] = s.v[max(0, q.hit - 20):q.hit].mean() * (2.5 if loud else 1.0)
            if boost and loud:                          # only loud breakouts really work
                ramp = np.exp(0.006 * np.clip(np.arange(len(s.c)) - q.hit, 0, 20))
                for x in (s.o, s.h, s.l, s.c):
                    x *= ramp
            at = q.hit + 20
    return stocks


def test_nothing_found_in_noise():
    res, _, n = filters.experiment(filters.collect(universe(False)))
    assert n == 16 and len(res) >= 4
    assert not [k for k, v in res.items() if v["new"]["code"] == "pass"], res


def test_planted_volume_edge_is_found():
    res, singles, _ = filters.experiment(filters.collect(universe(True)))
    v = res[filters.ALL]
    assert "volume" in v["pick"] and v["new"]["code"] == "pass", v
    assert singles["volume"][1]["edge"] > 0.1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name[5:].replace("_", " "))
