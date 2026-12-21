"""Rewrite config/periods.json so the periods end at the last full day before today.

Run by the monthly refresh (.github/workflows/monthly-refresh.yml) before fetching prices.
Usage: python3 scripts/roll_periods.py [--today YYYY-MM-DD] [--daily-only]
--daily-only moves only the daily period and keeps the Vault entries as they are in the file. The
daily publish (daily-publish.yml) uses it: the Vault's windows and labels must move together with
the page that names them, which only the monthly refresh PR redeploys.

With D = the day before today (the last full trading day the refresh can see):
  - "Last 12 months" (id "12m", mode "daily"): the 12 months ending on D. The daily game
    uses only this period; it rolls forward with each refresh.
  - The Vault (mode "vault"): the VAULT_YEARS most recent complete calendar years, then
    "5 years", the SPAN most recent complete years labelled like "2021–25". The player
    picks one and gets random categories.
Prices are downloaded from 2020-01-01 (scripts/fetch_prices.py), and a period needs a close
before its start, so the oldest Vault year must be 2021 or later.
`phrase` is how the page names a period inside a sentence ("+12% in the last 12 months").
"""
import argparse, datetime, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
VAULT_YEARS = 5
SPAN = 5


def year_before(d):
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 29 February
        return d.replace(year=d.year - 1, day=28)


def periods_for(today):
    d = today - datetime.timedelta(days=1)
    last_full = d.year if (d.month, d.day) == (12, 31) else d.year - 1
    start = year_before(d) + datetime.timedelta(days=1)
    out = [{"id": "12m", "label": "Last 12 months", "button": "Last 12 months", "phrase": "the last 12 months",
            "mode": "daily", "start": start.isoformat(), "end": d.isoformat()}]
    for y in range(last_full, last_full - VAULT_YEARS, -1):
        out.append({"id": str(y), "label": str(y), "button": str(y), "mode": "vault", "start": f"{y}-01-01", "end": f"{y}-12-31"})
    first = last_full - SPAN + 1
    out.append({"id": f"{SPAN}y", "label": f"{first}\u2013{last_full % 100:02d}", "button": f"{SPAN} years", "mode": "vault",
                "start": f"{first}-01-01", "end": f"{last_full}-12-31"})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", type=datetime.date.fromisoformat, default=datetime.date.today())
    ap.add_argument("--daily-only", action="store_true", help="move only the daily period; keep the Vault as is")
    args = ap.parse_args()
    ps = periods_for(args.today)
    if args.daily_only:
        old = json.loads((ROOT / "config/periods.json").read_text())
        new = {p["mode"]: p for p in ps if p["mode"] == "daily"}
        ps = [new["daily"] if p.get("mode") == "daily" else p for p in old]
    # Same layout as the hand-written file: one period per line.
    text = "[\n" + ",\n".join(" " + json.dumps(p, ensure_ascii=False) for p in ps) + "\n]\n"
    (ROOT / "config/periods.json").write_text(text)
    for p in ps:
        print(f"{p['id']:>5}  {p['mode']:<6} {p['label']:<15} {p['start']} .. {p['end']}")


if __name__ == "__main__":
    main()
