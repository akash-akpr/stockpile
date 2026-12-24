"""Checks a freshly built data/prompts.json before the daily workflow publishes it (daily-publish.yml).
Exits 1, and nothing goes live, if the new data looks broken against a baseline (main's committed
data/prompts.json, which the monthly refresh and category PRs keep up to date):

  - every baseline category is still there;
  - per category and period, the number of priced answers drops by at most max(2, 10%)
    (a Yahoo outage or a renamed ticker shows up here first);
  - across all categories, priced answers per period drop by at most 3%;
  - every return is a finite number above -100%, and at most MAX_RET (MAX_RET_LONG for windows
    over a year): a bad split or dividend adjustment from Yahoo shows up as an absurd gain;
  - Vault returns (finished past years) move by at most VAULT_DRIFT from the baseline: a later
    dividend adjustment scales a whole history and barely changes a past year's return;
  - config/schedule.json has at least MIN_DAYS scheduled days left after today (the monthly
    refresh extends it; if it stops, days run out and the page has nothing to fetch).

  - no stock's price history starts more than CUT_DAYS later than it did (Yahoo sometimes cuts
    an acquired company's history to its last days, which would look like a fresh IPO).

By default any problem exits 1. With --daily (the daily publish), one bad stock or one old
return doesn't stop everything:
  - SKIP: a stock whose return in the daily period is impossible or absurd, or whose history
    was cut, is taken out of the daily period in NEW.json. More than MAX_SKIP lost in all
    (these plus any with no prices), or over half of a category, is a FAIL.
    Such a stock, and any the build dropped for having no prices, stays in its categories
    without a daily return, so the page still knows the name and says we don't have prices for
    it. Its Vault returns are kept, copied from BASELINE if the new data lost them.
  - HOLD: a problem only in Vault periods holds back the Vault files (vault=hold in the
    --output file; publish_keys.py --hold-vault). The Vault keeps what's already up.
  - FAIL: anything else exits 1 and nothing is published.

Usage: python3 scripts/data_guard.py BASELINE.json [NEW.json] [--today YYYY-MM-DD] [--daily] [--output FILE]
"""
import argparse, datetime, json, math, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MIN_DAYS = 14   # fail below this many days of schedule left
WARN_DAYS = 45  # warn below this
MAX_RET = 20.0  # +2,000% over a year or less: anything above is treated as bad data
MAX_RET_LONG = 100.0  # +10,000% over a longer window (Celestica really did +3,563% over 2021-25)
VAULT_DRIFT = 0.05  # 5 percentage points
CUT_DAYS = 30  # a history that starts this much later than main's was cut
MAX_SKIP = 10  # --daily: more bad stocks than this means the data is broken, not the stocks


def counts(data):
    """{(category id, period id): number of priced answers}."""
    out = {}
    for n, c in enumerate(data["prompts"]):
        cid = c.get("id") or str(n)
        for it in c["items"]:
            for k in it[3]:
                out[(cid, k)] = out.get((cid, k), 0) + 1
    return out


def days_in(p):
    return (datetime.date.fromisoformat(p["end"]) - datetime.date.fromisoformat(p["start"])).days


def wrong(v, p):
    """Why a return can't be right for period p, or ""."""
    if not (isinstance(v, (int, float)) and math.isfinite(v) and v > -1):
        return f"impossible return {v!r}"
    top = MAX_RET if days_in(p) <= 366 else MAX_RET_LONG
    return f"return {v:+.0%} is above {top:+.0%}" if v > top else ""


def bad_stocks(base, new):
    """{ticker: why} for stocks whose daily-period data can't be trusted."""
    first = {it[0]: it[5] for c in base["prompts"] for it in c["items"] if it[5]}
    late = lambda t, d: d and t in first and (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(first[t])).days > CUT_DAYS
    out = {}
    for c in new["prompts"]:
        for it in c["items"]:
            for p in new["periods"]:
                if p.get("mode") == "vault" or p["id"] not in it[3]:
                    continue
                why = wrong(it[3][p["id"]][0], p)
                if late(it[0], it[5]):
                    why = f"price history now starts {it[5]}, not {first[it[0]]} (acquired or delisted?)"
                if why:
                    out[it[0]] = why
    return out


def skip(data, tickers):
    """Take tickers out of the daily period, in place. Their Vault periods stay. The first
    trading day is blanked: the page would explain a cut history as a recent IPO."""
    daily = [p["id"] for p in data["periods"] if p.get("mode") != "vault"]
    for c in data["prompts"]:
        for it in c["items"]:
            if it[0] in tickers:
                for k in daily:
                    it[3].pop(k, None)
                it[5] = ""
    for t in tickers:
        for k in daily:
            data.get("paths", {}).get(t, {}).pop(k, None)


def restore(base, new):
    """Give back, in place, what new lost to missing or cut price histories. Companies the build
    dropped return to their categories, and Vault returns that are gone are copied from base:
    those years are over, so main's numbers still hold. Returns the tickers changed."""
    span = lambda d: {p["id"]: (p["start"], p["end"]) for p in d["periods"] if p.get("mode") == "vault"}
    vault = [k for k, w in span(new).items() if span(base).get(k) == w]
    have = {it[0] for c in new["prompts"] for it in c["items"]}
    cats = {c.get("id"): c for c in new["prompts"]}
    back = set()
    for c in base["prompts"]:
        mine = {it[0]: it for it in cats.get(c.get("id"), {"items": []})["items"]}
        for it in c["items"]:
            t = it[0]
            if t not in have and c.get("id") in cats:
                mine[t] = [t, it[1], it[2], {}, it[4], "", *it[6:]]
                cats[c["id"]]["items"].append(mine[t])
                back.add(t)
            for k in vault if t in mine else []:
                if k in it[3] and k not in mine[t][3]:
                    mine[t][3][k] = it[3][k]
                    path = base.get("paths", {}).get(t, {}).get(k)
                    if path:
                        new.setdefault("paths", {}).setdefault(t, {})[k] = path
                    back.add(t)
    return back


def check(base, new, schedule, today, daily=False):
    """([failures], [failures only in Vault periods], [warnings]). daily: judge the daily period by
    how many stocks it lost in all, so that a few in the same category don't stop the publish."""
    fails, vfails, warns = [], [], []
    vault_ids = {p["id"] for p in new["periods"] if p.get("mode") == "vault"}
    where = lambda k: vfails if k in vault_ids else fails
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
        if daily and k not in vault_ids:
            if n < b / 2:
                fails.append(f"{cid} / {k}: {b} priced answers before, {n} now (more than half lost)")
        elif n < b - max(2, math.ceil(b * 0.10)):
            where(k).append(f"{cid} / {k}: {b} priced answers before, {n} now")
    for k in sorted(new_pers):
        b = sum(v for (c, p), v in bc.items() if p == k)
        n = sum(v for (c, p), v in nc.items() if p == k)
        if b and n < b * 0.97:
            where(k).append(f"period {k}: {b} priced answers in all before, {n} now (more than 3% fewer)")
    if daily:
        priced = lambda d, k: {it[0] for c in d["prompts"] for it in c["items"] if k in it[3]}
        for k in sorted(new_pers - vault_ids):
            lost = sorted(priced(base, k) - priced(new, k))
            if len(lost) > MAX_SKIP:
                fails.append(f"{len(lost)} stocks lost their {k} return (at most {MAX_SKIP} can be left out): {', '.join(lost[:15])}")
    for p in new["periods"]:
        k = p["id"]
        bad = sorted({f"{it[0]}: {why}" for c in new["prompts"] for it in c["items"] if k in it[3] for why in [wrong(it[3][k][0], p)] if why})
        if bad:
            where(k).append(f"{len(bad)} returns in {k} can't be right, e.g. {'; '.join(bad[:5])}")
    same = lambda d: {p["id"]: (p["start"], p["end"]) for p in d["periods"] if p.get("mode") == "vault"}
    vault = {k for k, w in same(new).items() if same(base).get(k) == w}  # a window that moved isn't drift
    old = {(it[0], k): v[0] for c in base["prompts"] for it in c["items"] for k, v in it[3].items() if k in vault}
    now = {(it[0], k): v[0] for c in new["prompts"] for it in c["items"] for k, v in it[3].items() if (it[0], k) in old}
    drift = [f"{t} {k}: {old[(t, k)]:+.1%} -> {v:+.1%}" for (t, k), v in sorted(now.items())
             if isinstance(v, (int, float)) and abs(v - old[(t, k)]) > VAULT_DRIFT]
    if drift:
        vfails.append(f"{len(drift)} Vault returns moved more than {VAULT_DRIFT * 100:.0f} points from main's, e.g. {'; '.join(drift[:5])}")
    days = sorted(schedule.get("days", schedule) if isinstance(schedule, dict) else [])
    left = sum(1 for d in days if d > today)
    if left < MIN_DAYS:
        fails.append(f"config/schedule.json has {left} days left after {today}; run `make schedule` (the monthly refresh does) and merge it")
    elif left < WARN_DAYS:
        warns.append(f"config/schedule.json has only {left} days left after {today}")
    return fails, vfails, warns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline")
    ap.add_argument("new", nargs="?", default=str(ROOT / "data/prompts.json"))
    ap.add_argument("--today", default=datetime.datetime.now(datetime.timezone.utc).date().isoformat())
    ap.add_argument("--daily", action="store_true", help="skip bad stocks (rewrites NEW.json) and hold the Vault instead of failing")
    ap.add_argument("--output", help="append vault=ok or vault=hold to this file ($GITHUB_OUTPUT)")
    a = ap.parse_args()
    base, new = (json.loads(pathlib.Path(p).read_text()) for p in (a.baseline, a.new))
    schedule = json.loads((ROOT / "config/schedule.json").read_text())
    bad = bad_stocks(base, new)
    dropping = a.daily and 0 < len(bad) <= MAX_SKIP
    if dropping:
        skip(new, set(bad))
    back = restore(base, new) if a.daily else set()
    fails, held, warns = check(base, new, schedule, a.today, a.daily)
    if not a.daily:  # check() already reports the returns; add only the cut histories
        bad = {t: w for t, w in bad.items() if w.startswith("price history")}
    if bad and not dropping:
        fails.append(f"{len(bad)} stocks with bad data, e.g. {'; '.join(f'{t}: {w}' for t, w in sorted(bad.items())[:5])}")
    if not a.daily:
        fails, held = fails + held, []
    for w in warns:
        print(f"WARN {w}")
    if dropping:
        for t, w in sorted(bad.items()):
            print(f"SKIP {t}: {w}")
    for h in held:
        print(f"HOLD Vault: {h}")
    for f in fails:
        print(f"FAIL {f}")
    if (dropping or back) and not fails:
        pathlib.Path(a.new).write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")))
    if a.output:
        with open(a.output, "a") as f:
            f.write(f"vault={'hold' if held else 'ok'}\n")
    print(f"{'FAIL' if fails else 'PASS'}: {len(new['prompts'])} categories, {sum(counts(new).values())} priced (answer, period) pairs"
          + (", Vault held back" if held else ""))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
