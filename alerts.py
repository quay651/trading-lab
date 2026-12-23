"""Posts new daytime crossings to a GitHub issue, which reaches you by email or the
GitHub app: everything on the watchlist, plus any stock crossing on strong volume.
Each stock and pattern is posted once a day."""
import json
import os
import subprocess
from pathlib import Path

import build_app
import daily

HERE = Path(__file__).parent
MAX = 15
LOUD = 1.5       # off-watchlist stocks need volume running at 1.5 times normal


def gh(*args, text=None):
    return subprocess.run(["gh", *args], input=text, text=True, check=True, capture_output=True).stdout.strip()


def main():
    data = json.loads((HERE / "results" / "app.json").read_text(encoding="utf-8"))
    price = {k: v["c"][-1] for k, v in data["series"].items()}
    now = daily.ny_now()
    f, day = HERE / "cache" / "alerted.json", now.date().isoformat()
    seen = json.loads(f.read_text()) if f.exists() else {}
    seen = seen if seen.get("day") == day else dict(day=day, done=[])
    new = [c for c in data["setups"] if c["stage"] == "Live" and (c["sym"] in data["watch"] or c["volume"] >= LOUD)
           and f"{c['sym']} {c['kind']}" not in seen["done"]]
    if not new:
        print("No new crossings.")
        return
    repo, owner = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REPOSITORY_OWNER"]
    title = f"Crossings {day}"
    body = [f"@{owner} {len(new)} new at {now:%I:%M %p} ET. Not confirmed until the close.", "",
            "| Stock | Pattern | Price | Trigger | Volume | Warnings |", "|---|---|---|---|---|---|"]
    for c in new[:MAX]:
        star = " (watchlist)" if c["sym"] in data["watch"] else ""
        warn = "; ".join(t for ok, t in c["checks"] if not ok) or "none"
        body.append(f"| {c['sym']}{star} | {c['kind']} | {price[c['sym']]:,.2f} | {c['trig']:,.2f} | {c['volume']:.1f}x | {warn} |")
    if len(new) > MAX:
        body.append(f"\n{len(new) - MAX} more are in the report.")
    app = os.environ.get("APP_URL")
    body.append(f"\n[Open the chart]({build_app.private_link(app, new[0]['sym'])})" if app else f"\n[Open the charts](https://github.com/{repo}/tree/report)")
    issues = json.loads(gh("issue", "list", "--repo", repo, "--state", "open", "--json", "number,title", "--limit", "50"))
    same = [i["number"] for i in issues if i["title"] == title]
    if same:
        gh("issue", "comment", str(same[0]), "--repo", repo, "--body-file", "-", text="\n".join(body))
    else:
        for i in issues:                                    # yesterday's list is finished
            if i["title"].startswith("Crossings "):
                gh("issue", "close", str(i["number"]), "--repo", repo)
        gh("issue", "create", "--repo", repo, "--title", title, "--body-file", "-", text="\n".join(body))
    seen["done"] += [f"{c['sym']} {c['kind']}" for c in new]
    f.write_text(json.dumps(seen))
    print(f"Posted {len(new)} new crossings.")


if __name__ == "__main__":
    main()
