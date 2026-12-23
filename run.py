"""python run.py --sample      made-up data, no account needed
python run.py               real SPY data from Alpaca"""
import argparse
import csv
import hashlib
import json
import webbrowser
from pathlib import Path

import data
import engine
import report
import setups
import stats

HERE = Path(__file__).parent


def count_looks(tag):
    """Every time you change the rules and look at the holdout again, luck gets another
    chance. Each new version of setups.py makes the bar higher."""
    f = HERE / "cache" / "holdout_looks.json"
    f.parent.mkdir(exist_ok=True)
    seen = json.loads(f.read_text()) if f.exists() else []
    if tag not in seen:
        seen.append(tag)
        f.write_text(json.dumps(seen))
    return len(seen)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--sample", action="store_true", help="use made-up data")
    a.add_argument("--csv", help="use your own 1-minute CSV (columns t,o,h,l,c,v; t in UTC)")
    a.add_argument("--symbol", default="SPY")
    a.add_argument("--start", type=int, default=2016, help="first year to load")
    a.add_argument("--cost", type=float, default=0.01, help="dollars per share lost each way (default 0.01)")
    a.add_argument("--no-open", action="store_true", help="don't open the report")
    a = a.parse_args()

    print("Loading bars ...")
    df = data.sample() if a.sample else data.load_csv(a.csv) if a.csv else data.load_alpaca(a.symbol, a.start)
    days, skipped = engine.make_days(df)
    if len(days) < 100:
        raise SystemExit(f"Only {len(days)} usable days. Load at least 100.")
    code = (HERE / "setups.py").read_bytes() + a.symbol.encode()
    looks = 1 if a.sample else count_looks(hashlib.sha256(code).hexdigest()[:12])
    alpha = 0.05 / (len(setups.SETUPS) * looks)

    results = {}
    for name, spec in {**setups.SETUPS, "Coin flip (control)": setups.CONTROL}.items():
        print(f"Testing {name} ...")
        results[name] = spec | stats.evaluate(days, spec, a.cost, alpha)

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    keys = ["date", "side", "t_in", "t_out", "entry", "stop", "target", "exit", "why", "gross", "r"]
    clock = lambda m: f"{m // 60}:{m % 60:02d}"
    with open(out / "trades.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["setup", "sample"] + keys)
        cut = int(len(days) * (1 - stats.HOLDOUT))
        for name, r in results.items():
            for t in r["trades"]:
                row = t | dict(side="long" if t["side"] > 0 else "short", t_in=clock(t["t_in"]), t_out=clock(t["t_out"]))
                w.writerow([name, "holdout" if t["k"] >= cut else "tuning"]
                           + [round(float(row[x]), 4) if x in ("entry", "stop", "target", "exit", "gross", "r") else row[x] for x in keys])
    page = out / "report.html"
    page.write_text(report.build(results, days, skipped, cut, a, looks, alpha), encoding="utf-8")

    print()
    for name, r in results.items():
        h = r["hold"]
        nums = f"{h['exp']:+.3f}R per trade, {h['win']:.0%} wins, {h['n']} trades" if h["n"] else "no trades"
        print(f"  {name:22} {r['label']:15} {nums}")
    print(f"\nReport: {page}")
    if not a.no_open:
        webbrowser.open(page.resolve().as_uri())


if __name__ == "__main__":
    main()
