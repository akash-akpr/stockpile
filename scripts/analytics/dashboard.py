#!/usr/bin/env python3
"""Build a private usage dashboard for Stockpile from Cloudflare.

Pulls every game event from the Analytics Engine dataset `stockpile_events`
(see worker/README.md for the columns) plus daily site traffic for the
stockpilegame.app zone, and writes one self-contained HTML file. All the
counting happens in the page, so its range and player filters work offline.

    make dashboard                # writes reports/analytics/dashboard.html and opens it
    python3 scripts/analytics/dashboard.py --days 30 --no-open

The output holds player IDs and typed guesses, so it is git-ignored. It is
never published; open it on this machine only.

Credentials: CF_ACCOUNT_ID and CF_API_TOKEN from the environment, or from
~/.config/stockpile/cf.env (override the path with STOCKPILE_CF_ENV). The
token needs Account Analytics: Read; Zone Analytics: Read adds site traffic.
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(__file__).with_name("dashboard_template.html")
DEFAULT_OUT = ROOT / "reports" / "analytics" / "dashboard.html"
API = "https://api.cloudflare.com/client/v4"
ZONE_NAME = "stockpilegame.app"
TEST_DAY = "2000-01-01"  # test events are tagged with this day; never count them
MAX_ROWS = 200_000


def load_creds():
    env = {k: os.environ.get(k) for k in ("CF_ACCOUNT_ID", "CF_API_TOKEN")}
    path = Path(os.environ.get("STOCKPILE_CF_ENV", Path.home() / ".config/stockpile/cf.env"))
    if not all(env.values()) and path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.removeprefix("export ").strip()
            if k in env and not env[k]:
                env[k] = v.strip().strip("'\"")
    if not all(env.values()):
        sys.exit(f"Missing CF_ACCOUNT_ID / CF_API_TOKEN (environment or {path}).")
    return env["CF_ACCOUNT_ID"], env["CF_API_TOKEN"]


def post(url, token, body, content_type="text/plain"):
    req = urllib.request.Request(url, data=body.encode(), method="POST", headers={
        "Authorization": f"Bearer {token}", "Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Cloudflare said {e.code} for {url}: {e.read().decode()[:300]}")


def fetch_events(account, token, days):
    sql = f"""
SELECT toUnixTimestamp(timestamp) AS ts, blob1, blob2, blob3, blob4, blob5, blob6,
  blob7, blob8, blob9, double1, double2, double3, double4, double5, double6, double7,
  _sample_interval AS w
FROM stockpile_events
WHERE timestamp > NOW() - INTERVAL '{int(days)}' DAY AND blob2 != '{TEST_DAY}'
ORDER BY ts LIMIT {MAX_ROWS} FORMAT JSON"""
    data = post(f"{API}/accounts/{account}/analytics_engine/sql", token, sql)["data"]
    cols = ["blob%d" % i for i in range(1, 10)] + ["double%d" % i for i in range(1, 8)]
    rows = [[int(d["ts"])] + [d[c] for c in cols] + [int(d["w"])] for d in data]
    # Doubles come back as floats; keep whole numbers whole to shrink the page.
    for r in rows:
        for i in range(10, 17):
            if float(r[i]).is_integer():
                r[i] = int(r[i])
    return rows


def fetch_traffic(token, days):
    """Daily requests, page views and unique IPs. Returns [] if the token can't read it."""
    try:
        req = urllib.request.Request(f"{API}/zones?name={ZONE_NAME}",
                                     headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            zones = json.load(r)["result"]
        if not zones:
            return []
        since = (date.today() - timedelta(days=days)).isoformat()
        q = ('{viewer{zones(filter:{zoneTag:"%s"}){httpRequests1dGroups(limit:1000,'
             'filter:{date_geq:"%s"},orderBy:[date_ASC]){dimensions{date}'
             'sum{requests pageViews} uniq{uniques}}}}}') % (zones[0]["id"], since)
        res = post(f"{API}/graphql", token, json.dumps({"query": q}), "application/json")
        groups = res["data"]["viewer"]["zones"][0]["httpRequests1dGroups"]
        return [[g["dimensions"]["date"], g["sum"]["pageViews"], g["sum"]["requests"],
                 g["uniq"]["uniques"]] for g in groups]
    except (urllib.error.URLError, KeyError, IndexError, TypeError, SystemExit) as e:
        print(f"Site traffic skipped: {e}", file=sys.stderr)
        return []


def category_titles():
    try:
        cats = json.loads((ROOT / "config" / "categories.json").read_text())
        return {c["id"]: c.get("title", c["id"]) for c in cats}
    except (OSError, ValueError, KeyError):
        return {}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--days", type=int, default=90, help="how far back to pull (Analytics Engine keeps ~90)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--no-open", action="store_true", help="don't open the page when done")
    args = ap.parse_args()

    account, token = load_creds()
    rows = fetch_events(account, token, args.days)
    traffic = fetch_traffic(token, args.days)
    payload = {
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "days": args.days,
        "truncated": len(rows) >= MAX_ROWS,
        "events": rows,
        "traffic": traffic,
        "cats": category_titles(),
    }
    # The JSON sits in a <script type="application/json"> block: escape "<" so
    # typed text such as "</script>" can't end it early.
    blob = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    html = TEMPLATE.read_text().replace("__DATA__", blob)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html)
    print(f"{len(rows)} events, {len(traffic)} traffic days -> {args.out}")
    if not args.no_open:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.run([opener, str(args.out)], check=False)


if __name__ == "__main__":
    main()
