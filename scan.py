"""python scan.py --sample     made-up data, no account needed
python scan.py --live       during market hours, against today's price so far
python scan.py              S&P 500 plus watchlist.txt, from Yahoo Finance (no account)"""
import argparse
import csv
import webbrowser
from pathlib import Path

import app_data
import daily
import pattern_stats
import patterns
import scan_report

OUT = Path(__file__).parent / "results"


def write(path, rows):
    if rows:
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows({k: round(float(v), 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--sample", action="store_true", help="use made-up data")
    a.add_argument("--csv", help="daily CSV with columns date,open,high,low,close,volume,name")
    a.add_argument("--source", choices=["yahoo", "alpaca"], default="yahoo", help="where prices come from")
    a.add_argument("--start", type=int, default=2016, help="first year to load")
    a.add_argument("--live", action="store_true", help="during market hours: compare today's price with the triggers")
    a.add_argument("--no-open", action="store_true", help="don't open the report")
    a = a.parse_args()
    print("Loading daily bars ...")
    stocks = daily.sample() if a.sample else daily.load_csv(a.csv) if a.csv else daily.load(a.source, a.start, a.live)
    if not stocks:
        raise SystemExit("No stock had 150 days of data.")
    now, clock = daily.ny_now(), ""
    everything = stocks
    if a.live:
        # only stocks that already traded today carry an unfinished bar
        open_now = max(str(s.d[-1]) for s in stocks) == now.date().isoformat() and now.hour * 60 + now.minute < 980
        if open_now:
            clock = f", {now:%I:%M %p} ET".replace(" 0", " ")
            today = stocks[0].d.dtype.type(now.date().isoformat())
            stocks = [s.upto(len(s.c) - 1) if s.d[-1] == today else s for s in stocks]
        else:
            print("The market isn't open, so this uses the last close.")
    print(f"Backtesting patterns on {len(stocks)} stocks ...")
    rows = pattern_stats.backtest(stocks)
    sc = pattern_stats.scores(rows)
    print("Scanning the latest day ...")
    last = max(s.d[-1] for s in everything)
    current = [s for s in everything if s.d[-1] == last]
    if len(current) < 0.8 * len(everything) and not (a.sample or a.csv):
        raise SystemExit(f"Only {len(current)} of {len(everything)} stocks have prices for {last}, so this scan would "
                         "miss most of the market. What arrived is saved. Run again in an hour.")
    found = [x for s in current for x in (patterns.live if clock else patterns.today)(s)]

    OUT.mkdir(exist_ok=True)
    write(OUT / "pattern_trades.csv", rows)
    write(OUT / "patterns_today.csv", [dict(
        ticker=x["s"].sym, pattern=x["q"].kind, stage=scan_report.LABEL[x["stage"]], close=float(x["s"].c[-1]),
        trigger=float(x["q"].trigger(len(x["s"].c) - 1)), wrong_below=float(x["q"].invalid(len(x["s"].c) - 1)),
        record=sc[x["q"].kind]["label"], notes=" ".join(x["q"].notes)) for x in found])
    held = pattern_stats.close_rate(stocks)
    app_data.write(OUT, found, stocks, everything, sc, held, now, bool(clock), a.sample or bool(a.csv))
    source = "Made-up prices" if a.sample else Path(a.csv).name if a.csv else f"S&P 500 and watchlist, from {a.source.title()}"
    first = min(s.d[0] for s in stocks)
    page = OUT / "patterns.html"
    page.write_text(scan_report.build(found, sc, current, source, f"{str(first)[:4]} to {str(last)[:4]}", a.sample,
                    clock, held if clock else None), encoding="utf-8")
    print()
    for k, v in sc.items():
        print(f"  {k:20} {v['label']:15}" + (f" {v['edge']:+.3f}R vs random, {v['n']} trades" if v["n"] else ""))
    n = lambda st: sum(x["stage"] == st for x in found)
    print(f"\nToday: {n('Live')} above trigger now, {n('Breakout')} breakouts, {n('Close')} close, {n('Forming')} forming\nReport: {page}")
    if not a.no_open:
        webbrowser.open(page.resolve().as_uri())


if __name__ == "__main__":
    main()
