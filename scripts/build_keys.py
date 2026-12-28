"""Split the answer key into the small files the Worker serves, so the page never has to
carry every answer (docs/roadmap.md "Keep the answer key out of the page").

Reads data/prompts.json (which includes the frozen schedule) and writes:
  dist/keys/days/<date>.json     one per scheduled date: that day's ROUNDS rounds, Daily period
  dist/keys/vault/<period>/index.json   per Vault period: [[category id, group], ...] for every
                                        category with VMIN+ priced answers in that period
  dist/keys/vault/<period>/<id>.json    that category's round in that period
Upload them with scripts/publish_keys.py; the Worker (worker/src/puzzle.js) serves a day only
once that date has started somewhere on Earth, and deals Vault rounds itself.

A round is what the page plays, already cut to one period:
  {"id", "q", "icon", "rule", "letter", "group",
   "items": [[ticker, name, aliases, return, leverage, stretch, path, since]],   counts in the period
   "gone":  [[ticker, name, aliases, first trading day, relisted]],       doesn't count in the period
   "no_stock": [brand, ...],
   "ex": [[example, ticker, names], ...]}   only if the rule gives examples: they don't count (letters.py)
since (only on a stock that started trading partway through the period) is the day its return
is measured from; the page shows it.
A day file is {"day", "period", "rounds"}; a Vault index is {"period", "cats"}. Vault is split
per category so the Worker reads a small index and only the ROUNDS categories it deals.
Output is deterministic: the same prompts.json gives byte-identical files.
"""
import json, pathlib, shutil

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "dist/keys"
VMIN = 8  # the page's VMIN: a Vault category needs this many priced answers in the period


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def round_for(p, k, paths):
    """Category p cut to period id k (mirrors setPeriod() in src/index.html)."""
    return {"id": p["id"], "q": p["q"], "icon": p["icon"], "rule": p.get("rule", ""), "letter": p.get("letter", ""),
            "group": p.get("group", ""),
            "items": [[it[0], it[1], it[2], it[3][k][0], it[3][k][1], it[4], paths.get(it[0], {}).get(k), *it[3][k][2:]]
                      for it in p["items"] if k in it[3]],
            "gone": [[it[0], it[1], it[2], it[5] or "", it[6] or 0] for it in p["items"] if k not in it[3]],
            "no_stock": p.get("no_stock", []), **({"ex": p["ex"]} if p.get("ex") else {})}


def main():
    data = json.loads((ROOT / "data/prompts.json").read_text())
    periods, prompts, paths = data["periods"], data["prompts"], data.get("paths", {})
    by_id = {p["id"]: p for p in prompts}
    daily = next((p for p in periods if p.get("mode") == "daily"), periods[0])
    if OUT.exists():
        shutil.rmtree(OUT)
    days = 0
    for day, ids in sorted(data.get("schedule", {}).items()):
        rounds = [round_for(by_id[i], daily["id"], paths) for i in ids if i in by_id]
        dump(OUT / "days" / f"{day}.json", {"day": day, "period": daily, "rounds": rounds})
        days += 1
    for per in (p for p in periods if p is not daily):
        cats = [r for r in (round_for(p, per["id"], paths) for p in prompts) if len(r["items"]) >= VMIN]
        for r in cats:
            dump(OUT / "vault" / per["id"] / f"{r['id']}.json", r)
        dump(OUT / "vault" / per["id"] / "index.json", {"period": per, "cats": [[r["id"], r["group"]] for r in cats]})
    files = list(OUT.rglob("*.json"))
    size = sum(f.stat().st_size for f in files)
    print(f"wrote {days} day files and {len(periods) - 1} Vault periods ({len(files) - days} files) to "
          f"{OUT.relative_to(ROOT)} ({size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
