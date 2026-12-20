"""The daily schedule: which ROUNDS categories each date plays, written ahead into
config/schedule.json so that changing the category pool never changes a day already scheduled.

  python3 scripts/schedule.py extend [--days 90] [--today YYYY-MM-DD]
      Append days until the schedule reaches today + --days. Days already in the file are
      never touched. With no file yet, it starts at EPOCH.
  python3 scripts/schedule.py repair [--today YYYY-MM-DD]
      After removing or renaming a category: on days from the day after tomorrow on, swap
      each id that's no longer in the pool for a category that day doesn't have (at most one
      per group, drawn with the day's seed). Today and tomorrow are never touched (players
      east of UTC may already be on tomorrow); their gone ids fall back on the page.
  python3 scripts/schedule.py check [--base OLD.json] [--today YYYY-MM-DD] [--min-days 30]
      Exit 1 if a day in OLD.json changed or went missing (other than repair's swaps), if the schedule ends less than
      --min-days after today, or if a day from today on names a category id that isn't in
      config/categories.json (or doesn't have ROUNDS distinct categories).

The pick is a rotation, the same one the page used to compute live (the page now reads the
schedule from the data): walk forward a day at a time; a category played in the previous
GAP days can't come back; the rest are drawn without replacement, weighted by days idle
(capped at 8 x GAP), from a generator seeded by the date. From RULES2 on, the gap is GAP2
days and a day takes at most one category per `group`. This file reproduces the page's
old arithmetic bit for bit (mulberry32 and FNV-1a in 32-bit integers), so the days frozen
on first run are the days players already saw.

Extending continues the walk from the last scheduled day, with "last played" taken from
the days in the file. With an unchanged pool that's the same as walking from EPOCH; a new
category starts as long idle, so it shows up soon, but only on new days.
"today" is the UTC date unless --today is given; players east of UTC are up to a day
ahead, which the --min-days margin covers.
"""
import argparse, datetime, json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from letters import expand  # letter categories have ids and groups like any other

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILE = ROOT / "config/schedule.json"
ROUNDS = 5
EPOCH, GAP, RULES2, GAP2 = "2026-12-01", 7, "2026-12-18", 14
M32 = 0xFFFFFFFF


def fnv(s):
    """FNV-1a, as the page's hash(): 32-bit, over UTF-16 code units (dates are ASCII)."""
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & M32
    return h


def rng(a):
    """mulberry32, as the page's rng(): returns a function giving floats in [0, 1)."""
    st = [a & M32]

    def nxt():
        a = (st[0] + 0x6D2B79F5) & M32
        st[0] = a
        t = ((a ^ (a >> 15)) * (1 | a)) & M32
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & M32)) & M32) ^ t
        return ((t ^ (t >> 14)) & M32) / 4294967296

    return nxt


def num(day):
    return datetime.date.fromisoformat(day).toordinal()


def day_str(n):
    return datetime.date.fromordinal(n).isoformat()


def pool():
    """[(id, group)] for every category, in the order the page sorts them (by id)."""
    cats = expand(json.loads((ROOT / "config/categories.json").read_text()))
    return sorted(((c["id"], c.get("group", "")) for c in cats), key=lambda x: x[0])


def walk(cats, start, end, last):
    """Days start..end (ordinals, inclusive) -> {day: [ids]}. last: {id: ordinal}, updated."""
    ids = [c for c, _ in cats]
    group = dict(cats)
    n = min(ROUNDS, len(ids))
    out = {}
    for d in range(start, end + 1):
        gap = GAP if d < num(RULES2) else GAP2
        cap = 8 * gap
        grp = (lambda k: "") if d < num(RULES2) else (lambda k: group[k])
        g = rng(fnv("hindsight-rush|" + day_str(d)))  # the game's old name: changing it reshuffles days
        idle = lambda k: d - last[k] if k in last else cap
        cand = [k for k in ids if idle(k) > gap]
        picked = []
        while len(picked) < n and cand:
            w = [min(idle(k), cap) for k in cand]
            r, j = g() * sum(w), 0
            while j < len(cand) - 1:
                r -= w[j]
                if r < 0:
                    break
                j += 1
            k = cand[j]
            gk = grp(k)
            picked.append(k)
            cand = [x for x in cand if x != k and not (gk and grp(x) == gk)]
        if len(picked) < n:  # pool too small for the gap: the longest idle fill in
            rest = sorted((k for k in ids if k not in picked), key=lambda k: -idle(k))
            picked += rest[: n - len(picked)]
        for k in picked:
            last[k] = d
        out[day_str(d)] = picked
    return out


def load(f=FILE):
    return json.loads(f.read_text()) if f.exists() else {"days": {}}


def today(a):
    return a.today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def cmd_extend(a):
    sched = load()
    days = sched["days"]
    cats = pool()
    target = num(today(a)) + a.days
    if days:
        known = {c for c, _ in cats}
        last = {}
        for day in sorted(days):
            for k in days[day]:
                if k in known:
                    last[k] = num(day)
        start = num(max(days)) + 1
    else:
        last, start = {}, num(EPOCH)
    new = walk(cats, start, target, last) if start <= target else {}
    days.update(new)
    sched["days"] = dict(sorted(days.items()))
    sched["note"] = "Written by scripts/schedule.py. Days already listed never change; extend appends."
    FILE.write_text(json.dumps(sched, indent=1) + "\n")
    print(f"schedule: {len(days)} days, {min(days)} to {max(days)}; added {len(new)}")


def cmd_repair(a):
    sched = load()
    days = sched["days"]
    cats = pool()
    known, group = {c for c, _ in cats}, dict(cats)
    first = day_str(num(today(a)) + 2)
    fixed = 0
    for d in sorted(x for x in days if x >= first):
        if all(k in known for k in days[d]):
            continue
        g = rng(fnv("hindsight-rush|repair|" + d))
        keep = [k for k in days[d] if k in known]
        out = []
        for k in days[d]:
            if k in known:
                out.append(k)
                continue
            taken = {group[x] for x in out + keep if group[x]}
            cand = [c for c in sorted(known) if c not in out and c not in keep and not (group[c] and group[c] in taken)]
            cand = cand or [c for c in sorted(known) if c not in out and c not in keep]
            out.append(cand[int(g() * len(cand))])
            fixed += 1
        days[d] = out
    FILE.write_text(json.dumps(sched, indent=1) + "\n")
    print(f"repair: replaced {fixed} gone categories on days from {first}")


def repaired(old, new, known, first):
    """True if day `new` differs from `old` only by swapping ids that are gone from the pool, on or after first."""
    if len(old) != len(new):
        return False
    return all(o == n or (o not in known and n in known) for o, n in zip(old, new))


def cmd_check(a):
    sched = load()
    days = sched.get("days", {})
    probs = []
    if a.base:
        old = json.loads(pathlib.Path(a.base).read_text()).get("days", {})
        known = {c for c, _ in pool()}
        first = day_str(num(today(a)) + 2)
        changed = [d for d in sorted(old) if days.get(d) != old[d]
                   and not (d >= first and d in days and repaired(old[d], days[d], known, first))]
        if changed:
            probs.append(f"{len(changed)} already-scheduled days changed or went missing: {' '.join(changed[:10])}"
                         " (days in the schedule must never change; only append with `schedule.py extend`)")
    t = today(a)
    if not days:
        probs.append("no schedule; run `python3 scripts/schedule.py extend`")
    else:
        left = num(max(days)) - num(t)
        if left < a.min_days:
            probs.append(f"schedule ends {max(days)}, {left} days after {t} (need {a.min_days}); run `python3 scripts/schedule.py extend`")
        known = {c for c, _ in pool()}
        for d in sorted(x for x in days if x >= t):
            ids = days[d]
            bad = [k for k in ids if k not in known]
            if bad and d >= day_str(num(t) + 2):
                probs.append(f"{d} names categories that no longer exist: {' '.join(bad)} (run `python3 scripts/schedule.py repair`)")
            elif bad:
                print(f"warning: {d} names categories that no longer exist: {' '.join(bad)} (the page fills in)", file=sys.stderr)
            if len(set(ids)) != len(ids) or len(ids) != min(ROUNDS, len(known)):
                probs.append(f"{d} doesn't have {ROUNDS} distinct categories: {ids}")
    for p in probs:
        print(p, file=sys.stderr)
    if probs:
        sys.exit(1)
    print(f"schedule ok: {len(days)} days, through {max(days)}")


def main():
    ap = argparse.ArgumentParser(description="Write or check config/schedule.json")
    ap.add_argument("cmd", choices=["extend", "repair", "check"])
    ap.add_argument("--days", type=int, default=90, help="extend: schedule this many days past today")
    ap.add_argument("--today", help="the date to count from (default: today, UTC)")
    ap.add_argument("--base", help="check: an older schedule.json whose days must be unchanged")
    ap.add_argument("--min-days", type=int, default=30, help="check: fail if fewer days than this are left")
    a = ap.parse_args()
    {"extend": cmd_extend, "repair": cmd_repair, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
