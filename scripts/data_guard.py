"""Checks a freshly built data/prompts.json before the daily workflow publishes it (daily-publish.yml).
Exits 1, and nothing goes live, if the new data looks broken against a baseline (main's committed
data/prompts.json, which the monthly refresh and category PRs keep up to date):

  - every baseline category is still there;
  - per category and period, the number of priced answers drops by at most max(2, 10%)
    (a Yahoo outage or a renamed ticker shows up here first);
  - across all categories, priced answers per period drop by at most 3%;
  - every return is a finite number above -100%;
  - config/schedule.json has at least MIN_DAYS scheduled days left after today (the monthly
    refresh extends it; if it stops, days run out and the page has nothing to fetch).

Usage: python3 scripts/data_guard.py BASELINE.json [NEW.json] [--today YYYY-MM-DD]
"""
import argparse, datetime, json, math, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MIN_DAYS = 14   # fail below this many days of schedule left
WARN_DAYS = 45  # warn below this


def counts(data):
    """{(category id, period id): number of priced answers}."""
    out = {}
    for n, c in enumerate(data["prompts"]):
        cid = c.get("id") or str(n)
        for it in c["items"]:
            for k in it[3]:
                out[(cid, k)] = out.get((cid, k), 0) + 1
    return out


def check(base, new, schedule, today):
    """([failures], [warnings])."""
    fails, warns = [], []
    bc, nc = counts(base), counts(new)
    ids = lambda d: {c.get("id") or str(n) for n, c in enumerate(d["prompts"])}
    gone = sorted(ids(base) - ids(new))
    if gone:
        fails.append(f"categories missing: {', '.join(gone)}")
    # Compare periods by id; a period the new data no longer has (a Vault year rolled off) isn't a drop.
    new_pers = {p["id"] for p in new["periods"]}
    for (cid, k), b in sorted(bc.items()):
        if k not in new_pers or cid in gone:
            continue
        n = nc.get((cid, k), 0)
        if n < b - max(2, math.ceil(b * 0.10)):
            fails.append(f"{cid} / {k}: {b} priced answers before, {n} now")
    for k in sorted(new_pers):
        b = sum(v for (c, p), v in bc.items() if p == k)
        n = sum(v for (c, p), v in nc.items() if p == k)
        if b and n < b * 0.97:
            fails.append(f"period {k}: {b} priced answers in all before, {n} now (more than 3% fewer)")
    bad = [f"{c.get('id')} {it[0]} {k}={v[0]!r}" for c in new["prompts"] for it in c["items"] for k, v in it[3].items()
           if not (isinstance(v[0], (int, float)) and math.isfinite(v[0]) and v[0] > -1)]
    if bad:
        fails.append(f"{len(bad)} impossible returns, e.g. {'; '.join(bad[:5])}")
    days = sorted(schedule.get("days", schedule) if isinstance(schedule, dict) else [])
    left = sum(1 for d in days if d > today)
    if left < MIN_DAYS:
        fails.append(f"config/schedule.json has {left} days left after {today}; run `make schedule` (the monthly refresh does) and merge it")
    elif left < WARN_DAYS:
        warns.append(f"config/schedule.json has only {left} days left after {today}")
    return fails, warns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline")
    ap.add_argument("new", nargs="?", default=str(ROOT / "data/prompts.json"))
    ap.add_argument("--today", default=datetime.datetime.now(datetime.timezone.utc).date().isoformat())
    a = ap.parse_args()
    base, new = (json.loads(pathlib.Path(p).read_text()) for p in (a.baseline, a.new))
    schedule = json.loads((ROOT / "config/schedule.json").read_text())
    fails, warns = check(base, new, schedule, a.today)
    for w in warns:
        print(f"WARN {w}")
    for f in fails:
        print(f"FAIL {f}")
    total = {k: v for k, v in counts(new).items()}
    print(f"{'FAIL' if fails else 'PASS'}: {len(new['prompts'])} categories, {sum(total.values())} priced (answer, period) pairs")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
