#!/usr/bin/env python3
"""Fill the runs database with games finished before the page saved them (worker/src/runs.js).

    python3 scripts/build_page.py && python3 scripts/build_keys.py   # Vault returns, dist/keys/
    python3 scripts/analytics/backfill_runs.py runs.sql              # keep it out of git: player IDs
    cd worker && npx wrangler d1 execute stockpile-runs --remote --file ../runs.sql

Reads the usage events (same credentials as dashboard.py) and rebuilds each finished run: which
companies counted from the guess events, what they paid from the published day file or the Vault
files. A run is marked partial if its picks don't add up to its final money (Cloudflare samples
events, and Vault returns can move a little). Its total is always the real one. Only writes the
SQL file; safe to load twice, and it never replaces a run the page saved itself.
"""
import json
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard import API, TEST_DAY, load_creds, post  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SITE = "https://stockpilegame.app"
START, STAKE, ROUNDS = 10000, 2500, 5  # as in src/index.html
DAILY = "12m"


def day_file(day):
    req = urllib.request.Request(f"{SITE}/api/day/{day}", headers={"User-Agent": "stockpile-backfill"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.load(r)
    except urllib.error.HTTPError:
        return None
    return j["period"], {c["id"]: c for c in j["rounds"]}


def vault_files(per):
    d = ROOT / "dist/keys/vault" / per
    if not (d / "index.json").exists():
        sys.exit(f"No {d}: run scripts/build_page.py and scripts/build_keys.py first.")
    period = json.loads((d / "index.json").read_text())["period"]
    return period, {f.stem: json.loads(f.read_text()) for f in d.glob("*.json") if f.stem != "index"}


def js_round(x):
    return int((x + 0.5) // 1)


def rebuild(finish, guesses, rounds, key):
    """One run as a table row. guesses: (round, seconds, category, ticker); rounds: {round: category}."""
    period, cats = key
    bank, broke = int(finish["double4"]), int(finish["double5"])
    n, money, out, missing = broke or ROUNDS, START, [], False
    for r in range(1, n + 1):
        mine = sorted((g for g in guesses if g[0] == r), key=lambda g: g[1])
        cat = rounds.get(r) or (mine[0][2] if mine else "")
        items = {it[0]: it for it in cats.get(cat, {}).get("items", [])}
        picks, seen = [], set()
        for _, secs, _, tk in mine:
            if tk in seen:
                continue
            seen.add(tk)
            it = items.get(tk)
            if not it:
                missing = True
                continue
            amt = max(max(-STAKE, js_round(STAKE * it[3] * it[4])), -money)
            money += amt
            picks.append([tk, it[1], it[3], it[4], amt, secs])
        missing = missing or not cat
        out.append([cat, picks])
    return {"game": finish["blob6"], "player": finish["blob5"], "mode": "d" if finish["blob3"] == DAILY else "v",
            "day": finish["blob2"], "per": finish["blob3"], "per_start": period["start"], "per_end": period["end"],
            "bank": bank, "broke": broke, "rounds": json.dumps(out, ensure_ascii=False, separators=(",", ":")),
            "partial": int(missing or money != bank), "at": int(finish["ts"]) * 1000}


def lit(v):
    return str(v) if isinstance(v, int) else "'" + v.replace("'", "''") + "'"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    account, token = load_creds()
    rows = post(f"{API}/accounts/{account}/analytics_engine/sql", token, f"""
SELECT toUnixTimestamp(timestamp) AS ts, blob1, blob2, blob3, blob4, blob5, blob6, blob8, blob9,
  double1, double4, double5, double7
FROM stockpile_events
WHERE blob5 != '' AND blob6 != '' AND blob2 != '{TEST_DAY}' AND blob1 IN ('guess', 'round', 'finish')
ORDER BY ts LIMIT 200000 FORMAT JSON""")["data"]
    finishes, guesses, rounds = {}, defaultdict(list), defaultdict(dict)
    for e in rows:
        gm, r = e["blob6"], int(e["double1"])
        if e["blob1"] == "finish":
            finishes.setdefault(gm, e)
        elif e["blob1"] == "round":
            rounds[gm][r] = e["blob4"]
        elif e["blob8"] in ("hit", "confirm"):
            guesses[gm].append((r, int(e["double7"]), e["blob4"], e["blob9"]))
    keys, runs, skipped = {}, [], 0
    for gm, f in finishes.items():
        k = (f["blob3"], f["blob2"] if f["blob3"] == DAILY else "")
        if k not in keys:
            keys[k] = day_file(f["blob2"]) if f["blob3"] == DAILY else vault_files(f["blob3"])
        if keys[k]:
            runs.append(rebuild(f, guesses[gm], rounds[gm], keys[k]))
        else:
            skipped += 1
    Path(sys.argv[1]).write_text("".join(
        f"INSERT OR IGNORE INTO runs ({', '.join(r)}) VALUES ({', '.join(lit(v) for v in r.values())});\n" for r in runs))
    print(f"{len(runs)} runs from {len({r['player'] for r in runs})} players written to {sys.argv[1]}: "
          f"{sum(1 - r['partial'] for r in runs)} complete, {sum(r['partial'] for r in runs)} partial, {skipped} skipped (no day file)")


if __name__ == "__main__":
    main()
