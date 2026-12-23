"""Turns results/patterns.html into phone/README.md plus chart images, which GitHub
shows as a normal page on a phone. Runs after scan.py. Needs playwright and Chrome."""
import json
import os
import re
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
OUT = HERE / "phone"
DRAW = {"Live": 12, "Breakout": 12, "Close": 12}       # charts shown per stage; "forming" is a list only


def main():
    page_file = HERE / "results" / "patterns.html"
    html = page_file.read_text(encoding="utf-8")
    data = json.JSONDecoder().raw_decode(html[html.index("const D=") + 8:])[0]
    lead = [re.sub("<[^>]+>", "", m) for m in re.search(r"<h1>(.*?)</h1><p>(.*?)</p><p class=\"mute\">(.*?)</p>", html).groups()]
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    md = [f"# {lead[0]}", "", lead[1], "", f"*{lead[2]}*", ""]
    if os.environ.get("APP_URL"):
        import build_app
        md += [f"**[Open the app]({build_app.private_link(os.environ['APP_URL'])})** (this link opens it without a password, so don't share it)", ""]
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        g = b.new_page(viewport=dict(width=460, height=900), device_scale_factor=2, color_scheme="light")
        g.goto(page_file.resolve().as_uri())
        for stage, label in data["labels"].items():
            cards = [(i, c) for i, c in enumerate(data["cards"]) if c["stage"] == stage]
            md += [f"## {label}: {data['count'][stage]}", ""]
            if not cards:
                md += ["None right now.", ""]
                continue
            shown = cards[:DRAW.get(stage, 0)]
            for i, c in shown:
                g.evaluate("i=>{const e=els[i];e.c.hidden=false;if(!e.done){e.done=1;candles(e.c.querySelector('.chart'),e.q)}}", i)
                name = f"{len(list(OUT.glob('*.png'))) + 1:02d}.png"
                g.locator("#cards > section").nth(i).screenshot(path=OUT / name)
                md += [f"![{c['sym']} {c['kind']}: {c['when']}]({name})", ""]
            rest = cards[len(shown):]
            if rest:
                md += ["| Stock | Pattern | Close | Trigger |", "|---|---|---|---|"]
                md += [f"| {c['sym']} | {c['kind']} | {c['close']:,.2f} | {c['trig']:,.2f} |" for _, c in rest] + [""]
        g.locator("#range").screenshot(path=OUT / "record.png")
        b.close()
    md += ["## Do these patterns work?", "",
           "Average result per trade compared with random stocks bought the same morning. "
           "A pattern beats random only if its whole bar is right of the line.", "", "![Record against random](record.png)", "",
           "| Pattern | Verdict | Trades | vs random |", "|---|---|---|---|"]
    md += [f"| {r['kind']} | {r['label']} | {r['n']:,} | {r['edge']:+.2f}R |" if r["n"] else f"| {r['kind']} | {r['label']} | 0 | |"
           for r in data["rows"]]
    md += ["", "Not financial advice."]
    (OUT / "README.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Phone report: {len(list(OUT.glob('*.png')))} images")


if __name__ == "__main__":
    main()
