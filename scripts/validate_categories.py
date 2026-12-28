"""Check config/categories.json against the downloaded prices in data/raw/.

Run after `make prices`, from the repo root:
  python3 scripts/validate_categories.py            # problems only; exit 1 if any FAIL
  python3 scripts/validate_categories.py --names    # also list every ticker with Yahoo's name for it
  python3 scripts/validate_categories.py --no-prices  # config checks only, no data/raw/ needed (CI)
  python3 scripts/validate_categories.py --daily      # the daily publish: a few bad stocks don't stop it

FAIL (must fix before merging):
  - no price file, or Yahoo returned no data (wrong or dead ticker)
  - a stock priced abroad whose exchange-rate file is missing or stale (scripts/fx.py)
  - prices stop more than 10 days before the last period ends (delisted or acquired)
  - a name, alias or ticker that means two companies in one category, or matches a no_stock brand there
  - no stats in any period, so the build would drop it (e.g. history starts after every period)
  - a no_stock brand that is a company name or alias in any category (it has a stock)
  - a ticker whose relisted or listed value differs between categories
  - duplicate category ids, or a ticker listed twice in one category
WARN (look at it):
  - a category with fewer than 8 playable core answers in some period (thin round)
--no-prices skips every check that reads prices (no price data, stale prices, no stats,
thin rounds) and runs the rest.
--daily prints SKIP, not FAIL, for a stock with no usable prices (dead, delisted, no exchange
rate): the build leaves it out by itself, so one stock can't stop the daily publish. More than
MAX_SKIP of them is a FAIL, as is any config mistake or a stale exchange rate.
--names prints ticker, Yahoo long name and our display names, so a person can confirm
each ticker is the company we mean.
"""
import json, re, sys, datetime, pathlib, unicodedata
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_data import load, period_stats  # same price rules as the build
from letters import expand  # letter categories are checked as the build fills them
import fx  # exchange rates for stocks priced abroad

ROOT = pathlib.Path(__file__).resolve().parent.parent
STALE_DAYS = 10
MAX_SKIP = 10  # --daily: more bad stocks than this means Yahoo is broken, not the stocks
# Brands that share a name with a different listed company or brand elsewhere. Matching only
# looks at the current round, so these are fine: Prime drink vs Amazon Prime, Pandora jewelry vs
# Pandora radio, Stanley cups vs Stanley tools, The Atlantic magazine vs Atlantic Records,
# Madden NFL vs Steve Madden, Tencent vs Tencent Music, Sonic drive-ins vs Sega's Sonic, Rolls-Royce
# cars (BMW) vs Rolls-Royce engines, Sara Lee bread (Grupo Bimbo) vs Sara Lee frozen desserts.
HOMONYMS = {"prime", "pandora", "stanley", "atlantic", "madden", "tencent", "cirrus", "pilot", "monster", "blackstone", "uno", "horizon", "edwards", "bell",
            "sonic", "rolls royce", "sara lee"}
THIN = 8


def norm(s):
    """Python twin of the page's norm()."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).replace("&", " and ")
    s = re.sub(r"['\u2019.!]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^the ", "", s)


def meta(t):
    f = ROOT / "data/raw" / f"{t}.json"
    if not f.exists():
        return None
    res = (json.loads(f.read_text()).get("chart") or {}).get("result")
    if not res or not res[0].get("timestamp"):
        return None
    r = res[0]
    day = lambda x: datetime.datetime.fromtimestamp(x - 5 * 3600, datetime.timezone.utc).strftime("%Y-%m-%d")
    m = r.get("meta", {})
    return {"name": m.get("longName") or m.get("shortName") or "?", "first": day(r["timestamp"][0]), "last": day(r["timestamp"][-1])}


def main():
    cats = expand(json.loads((ROOT / "config/categories.json").read_text()))
    periods = json.loads((ROOT / "config/periods.json").read_text())
    end = max(p["end"] for p in periods)
    stale = (datetime.date.fromisoformat(end) - datetime.timedelta(days=STALE_DAYS)).isoformat()
    fails, warns = [], []
    daily, skips = "--daily" in sys.argv, {}  # skips: ticker -> why it's left out (--daily only)

    def stock(t, why):
        if daily:
            skips[t] = why
        else:
            fails.append(f"{t}: {why}")

    # A rule that names a company as an example gives that answer away, so it must be listed in "examples".
    for c in cats:
        rule, exs = c.get("rule", ""), c.get("examples", [])
        for e in exs:
            if e not in rule and e.lower() not in rule:
                fails.append(f"{c['id']}: example '{e}' isn't in the rule")
        if not exs and re.search(r"\b(like|such as|e\.g\.|for example)\b|counts for|[\u201c\"]", rule):
            fails.append(f"{c['id']}: the rule seems to give an example, but the category has no \"examples\": {rule}")
        said = f" {norm(rule)} "
        for co in c["companies"]:
            for n in (co["name"], *co.get("aliases", [])):
                if n[:1].isupper() and n in rule and f" {norm(n)} " in said:
                    fails.append(f"{c['id']}: the rule names {n} ({co['ticker']}), so add it to \"examples\"")
    ids = [c["id"] for c in cats]
    for i in {i for i in ids if ids.count(i) > 1}:
        fails.append(f"duplicate category id {i}")
    info, names = {}, defaultdict(set)
    for c in cats:
        for co in c["companies"]:
            names[co["ticker"]].add(co["name"])
    prices = "--no-prices" not in sys.argv
    for t in sorted(names) if prices else []:
        m = info[t] = meta(t)
        if m is None:
            stock(t, f"no price data (wrong or dead ticker?) used as {sorted(names[t])}")
        elif m["last"] < stale:
            stock(t, f"prices stop {m['last']} (delisted or acquired?) Yahoo: {m['name']}")
        else:
            d = load(t)
            if d is None:
                stock(t, f"prices can't be loaded (missing exchange rate? run make prices) Yahoo: {m['name']}")
            lst = {co.get("listed", "") for c in cats for co in c["companies"] if co["ticker"] == t}
            if len(lst) == 1 and d and not any(period_stats(d, p["start"], p["end"], max(lst)) for p in periods):
                stock(t, f"no stats in any period, the build drops it (first price {m['first']}) used as {sorted(names[t])}")
    for r in sorted(fx.needed(ROOT / "data/raw", names)) if prices else []:
        m = meta(r)
        if m is None and daily:
            continue  # its stocks can't be loaded, so each is already in skips
        if m is None:
            fails.append(f"{r}: exchange rate missing, needed by stocks priced abroad (run make prices)")
        elif m["last"] < stale:
            fails.append(f"{r}: exchange rate stops {m['last']}")
    for t in sorted(names):
        for key in ("relisted", "listed"):
            vals = {co.get(key) or None for c in cats for co in c["companies"] if co["ticker"] == t}
            if len(vals) > 1:
                fails.append(f"{t}: '{key}' differs between categories {sorted(map(str, vals))}")
    everywhere = defaultdict(set)
    for c in cats:
        for co in c["companies"]:
            for k in [co["name"], *co["aliases"]]:
                everywhere[norm(k)].add(f"{c['id']}:{co['ticker']}")
    for c in cats:
        for b in c.get("no_stock", []):
            if norm(b) in everywhere and norm(b) not in HOMONYMS:
                fails.append(f"{c['id']}: no_stock '{b}' is a listed company elsewhere ({', '.join(sorted(everywhere[norm(b)])[:3])})")
    # Every no-stock brand has a one-line reason, and every reason a brand.
    notes = json.loads((ROOT / "config/no_stock_notes.json").read_text())
    brands = {b for c in cats for b in c.get("no_stock", [])}
    for b in sorted({norm(b): b for b in brands}.items()):
        if b[0] not in {norm(n) for n in notes}:
            fails.append(f"no_stock '{b[1]}' has no reason in config/no_stock_notes.json")
    for b, t in notes.items():
        if norm(b) not in {norm(x) for x in brands}:
            fails.append(f"no_stock_notes: '{b}' isn't a no_stock brand in any category")
        if not t.startswith((f"{b} ", f"The {b} ")) or len(t) > 80 or t.endswith("."):
            fails.append(f"no_stock_notes: '{b}' must start with the brand, fit in 80 characters and not end in a full stop: {t}")
    for c in cats:
        owner, seen = {}, set()
        for b in c.get("no_stock", []):
            owner[norm(b)] = "no_stock"
        for co in c["companies"]:
            t = co["ticker"]
            if t in seen:
                fails.append(f"{c['id']}: {t} listed twice")
            seen.add(t)
            keys = {norm(co["name"])} | {norm(a) for a in co["aliases"]}
            if len(t) > 1:
                keys.add(t.lower())
            for k in keys:
                if k in owner and owner[k] != t:
                    fails.append(f"{c['id']}: '{k}' means both {t} and {owner[k]}")
                owner.setdefault(k, t)
        for p in periods if prices else []:
            n = 0
            for co in c["companies"]:
                m = info.get(co["ticker"])
                if not co.get("stretch") and m and max(m["first"], co.get("listed", "")) < p["end"]:
                    n += 1
            if n < THIN:
                warns.append(f"{c['id']}: only {n} core answers playable in {p['id']}")
    if "--names" in sys.argv and prices:
        for t in sorted(names):
            m = info[t]
            print(f"{t:7} {(m or {}).get('name', '-'):45.45} {' / '.join(sorted(names[t]))}")
        print()
    for w in warns:
        print("WARN", w)
    for t, why in sorted(skips.items()):
        print(f"SKIP {t}: {why}")
    if len(skips) > MAX_SKIP:
        fails.append(f"{len(skips)} stocks have no usable prices (at most {MAX_SKIP} can be left out)")
    for f in fails:
        print("FAIL", f)
    print(("" if prices else "config only (--no-prices): ") + f"{len(cats)} categories, {len(names)} tickers: {len(fails)} FAIL, {len(warns)} WARN" + (f", {len(skips)} SKIP" if daily else ""))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
