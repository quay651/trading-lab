# Trading Lab

Two tools that share one rule: prove a setup before you trust it.

- **Pattern scanner** (`scan.py`): finds chart patterns on the S&P 500 and draws them.
- **SPY backtest lab** (`run.py`): tests intraday setups on 1-minute data.

## Set up (once)

1. Install Python 3.11 or newer from python.org. On Windows, tick "Add to PATH".
2. Open a terminal in this folder and run `pip install -r requirements.txt`

On a Mac, use `pip3` and `python3`. The pattern scanner needs no account. The SPY lab needs a free Alpaca key (alpaca.markets, paper trading is enough), typed at a hidden prompt and never saved.

## On GitHub (runs by itself)

`.github/workflows/scan.yml` scans about once an hour while the market is open and once after the close.

- **Report:** open the `report` branch of this repo. GitHub shows the charts as a page.
- **App:** the same scan with interactive charts, a watchlist, position sizes and the track record. It's at https://quay651.github.io/trading-lab/ and opens with the key saved as the `APP_PASSWORD` secret. The data on the `site` branch is locked.
- **SPY:** `.github/workflows/spy.yml` updates the SPY session and the watchlist's calls and puts about every 10 minutes from open to close.
- **Track record:** every confirmed breakout since Dec 22, 2026 is logged on the `tracker` branch, with its history.
- **Alerts:** daytime crossings on your watchlist, plus any on strong volume, are posted to an issue that mentions you. For phone alerts, use the GitHub app with notifications on.
- **Run it now:** Actions tab, Pattern scan, Run workflow.

GitHub can start scheduled runs late, and Yahoo prices can lag. This is for swing setups, not fast intraday trades.

## Pattern scanner

| Command | What it does |
|---|---|
| `python scan.py` | Scans the S&P 500 and your watchlist, using Yahoo Finance |
| `python scan.py --live` | During market hours: checks today's price against the triggers |
| `python scan.py --source alpaca` | Same, using your Alpaca key |
| `python scan.py --sample` | Runs on made-up data, no account needed |
| `python test_patterns.py` | Checks the scanner |

Run it after 4:20 pm Eastern. Before that, today's unfinished bar is ignored. The first run downloads history since 2016 and takes a few minutes. Later runs only add new days.

Yahoo is unofficial and sometimes limits downloads. If many tickers fail, wait an hour and run it again; what arrived is saved. If it keeps failing, run `pip install -U yfinance`. Yahoo often posts the newest close hours late; until then the last 5-minute price stands in. Yahoo is for personal use, so a product you sell needs licensed data.

Add tickers to `watchlist.txt`, one per line. Index members are in `sp500.csv`. Edit it when the index changes.

It finds cup and handle, falling wedge, ascending triangle, double bottom and bull flag, in these stages:

- **Still forming:** the shape is there, but price is far from the trigger.
- **Close to breaking out:** within 1.5 average daily ranges of the trigger.
- **Above trigger now:** daytime only. Price is past the trigger, but the day hasn't closed there.
- **Breakout confirmed:** a daily close past the trigger in the last 3 days.

Each chart shows the trigger, the price that proves it wrong, and that pattern's record against random entries. It also flags chasing, weak volume and deep handles.

Files land in `results`: `patterns.html`, `patterns_today.csv` and `pattern_trades.csv`.

## SPY backtest lab

| Command | What it does |
|---|---|
| `python run.py` | Runs on real SPY data since 2016 |
| `python run.py --sample` | Runs on made-up data |
| `python run.py --cost 0.02` | Assumes worse fills (dollars per share, each way) |
| `python run.py --symbol QQQ` | Tests another ticker |
| `python tests.py` | Checks the lab |

Verdicts: **Survived** (profitable on unseen days by more than luck explains), **Not proven**, **Failed**, and **Too few trades** (under 100). If the coin-flip control ever survives, don't trust that run.

Setups live in `setups.py`. Run `python tests.py` after any edit. Each edited version you test on real data raises the bar.

## Limits

- Results are for shares, not options. Taxes and position sizes are not modeled.
- Stock lists use today's index members, so failed companies are missing from history.
- Not financial advice.
