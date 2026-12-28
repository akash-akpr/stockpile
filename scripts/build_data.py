"""Turn raw prices into data/prompts.json, the answer key the game ships with.

For each ticker and each period in config/periods.json:
  return   = adjusted close at the period's last trading day / adjusted close
             just before the period starts, minus 1 (dividends and splits included).
             A stock that started trading partway through is measured from the close of
             its first trading day instead (user decision 2026-12-21).
  leverage = 1x, 2x or 3x by average daily dollar volume in that period,
             ranked across every distinct ticker in the game (a ticker listed
             in several categories counts once): top 25% -> 1x, next 35% -> 2x,
             bottom 40% -> 3x. Dollar volume stands in for "how famous is this
             stock" until real answer counts exist.
Return and leverage are per ticker per period, so they are the same in every
category that lists the ticker.

Stocks priced in another currency (home listings abroad, such as NESN.SW) are turned
into US dollars as they load: each day's adjusted close and close are multiplied by
that day's rate to dollars (scripts/fx.py), so returns are a US investor's returns and
dollar volume is ranked with the rest of the pool. A stock whose rate file is missing
is skipped, like a ticker with no prices. For these stocks the adjusted close is worked
out here from the close and Yahoo's dividend events, because Yahoo's own adjusted close
for some foreign listings leaves dividends out (Reckitt, RKT.L, in 2026).

A stock counts in a period if it was trading at the end of it. Otherwise (not public
yet, or it stopped trading first) it is left out of that period's map but kept in its
category, so the page can still recognise the name and explain why it doesn't count. A company with no data for
any period is dropped.

Output:
  {"periods": [...], "prompts": [{"id", "q", "icon", "rule", "no_stock", "items", "letter"?, "ex"?}],
   "paths": {ticker: {period_id: [lo, hi, shape]}},
   "schedule": {date: [category id, ...]}}   (config/schedule.json, see scripts/schedule.py)
  item = [ticker, name, aliases, {period_id: [return, leverage, since?]}, stretch (0/1), first trading day,
          relisted (0/1)]
  since is there only for a stock that started trading partway through the period: the day
  its return is measured from.
  relisted marks a ticker whose price history starts after the company was
  first public (e.g. a re-listing), so the first trading day isn't its IPO.
  A company's optional "listed" date (config) ignores prices before it, for
  SPAC mergers whose early history is the shell company's prices; it
  also replaces the first trading day. Both are per ticker: set in any
  category, they apply in all of them.
  letter is set only on letter categories ("Starts with C"), whose companies come
  from the rest of the pool (scripts/letters.py); the page checks a guess starts with it.
  no_stock entries are display-cased brand names, passed through as written
  (trimmed, duplicates by normalised form dropped); the page normalises them
  for matching.
  paths hold each ticker's price line over each period, for the chart drawn on
  a guess. A path is PATH_N points from the close the return is measured from to its
  last trading day, as adjusted close / starting adjusted close. lo and hi are
  the lowest and highest of those ratios; shape has one character per point,
  its index in PATH_ABC giving the level between lo (0) and hi (63). Each
  ticker is stored once, however many categories list it.

Shrink guard: data/raw/ is git-ignored, so on a fresh clone every ticker is
skipped and the build would write an empty answer key. Before writing, the new
answer count is compared with the committed data/prompts.json (git HEAD, else
the file on disk). The build stops with exit 1, writing nothing, if it falls
below MIN_KEEP of the old count or to 0; it prints the categories that lost
answers. Pass --allow-shrink to write anyway (for example after removing
categories on purpose).
  python3 scripts/build_data.py --check OLD.json NEW.json   # guard only, no build
compares two answer keys without prices (CI runs it against the base branch).
"""
import bisect, json, datetime, pathlib, re, subprocess, sys, unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from letters import expand  # letter categories ("Starts with C") filled from the pool
import fx  # exchange rates for stocks not priced in dollars

ROOT = pathlib.Path(__file__).resolve().parent.parent
LEV_CUTS = (0.40, 0.75)  # quantiles of dollar volume for the 2x and 1x tiers
PATH_N = 32  # points per price path
PATH_ABC = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"  # 64 levels
END_DAYS = 10  # "still trading at the end": a trading day in the period's last 10 days (holidays, late data)
MIN_KEEP = 0.95  # the shrink guard's floor: new answers / old answers


def norm(s):
    """Rough Python twin of the page's norm(), used only to drop duplicate no_stock entries."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).replace("&", " and ")
    s = re.sub(r"['\u2019.!]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^the ", "", s)


def no_stock(cat):
    out, seen = [], set()
    for b in cat.get("no_stock", []):
        b = str(b).strip()
        k = norm(b)
        if k and k not in seen:
            seen.add(k)
            out.append(b)
    return out


def load(t):
    """(days, adjusted closes, closes, volumes) for a ticker, prices in US dollars; None if missing."""
    f = ROOT / "data/raw" / f"{t}.json"
    if not f.exists():
        return None
    res = json.loads(f.read_text())["chart"]["result"]
    if not res:
        return None
    r = res[0]
    q = r["indicators"]
    if not r.get("timestamp") or not q.get("adjclose"):  # a dead ticker can come back with no prices at all
        return None
    adj, close, vol = q["adjclose"][0]["adjclose"], q["quote"][0]["close"], q["quote"][0]["volume"]
    iso, unit = fx.unit(r["meta"].get("currency"))
    if iso == "USD" and unit == 1:
        days = [datetime.datetime.fromtimestamp(x - 5 * 3600, datetime.timezone.utc).strftime("%Y-%m-%d") for x in r["timestamp"]]
        return days, adj, close, vol
    # Another currency: date each bar in the exchange's own time zone, then convert.
    off = r["meta"].get("gmtoffset") or 0
    days = [datetime.datetime.fromtimestamp(x + off, datetime.timezone.utc).strftime("%Y-%m-%d") for x in r["timestamp"]]
    rate = usd_rate(iso)
    if rate is None:
        print(f"no exchange rate {fx.rate_ticker(iso)} for {t}; skipped (run make prices)")
        return None
    adj = with_dividends(days, close, r.get("events", {}).get("dividends", {}), off) or adj
    k = [rate(d) for d in days]
    conv = lambda xs: [x * m * unit if x is not None and m is not None else None for x, m in zip(xs, k)]
    return days, conv(adj), conv(close), vol


def with_dividends(days, close, divs, off):
    """Closes adjusted for dividends, Yahoo's way: every close before an ex-dividend day is
    multiplied by (1 - dividend / the close the day before it). None when there are no
    dividends (the caller keeps Yahoo's adjusted close). Closes are already split-adjusted."""
    if not divs:
        return None
    ex = {}  # index of the first bar on or after each ex-dividend day -> amount
    for v in divs.values():
        d = datetime.datetime.fromtimestamp(int(v["date"]) + off, datetime.timezone.utc).strftime("%Y-%m-%d")
        i = bisect.bisect_left(days, d)
        if 0 < i < len(days):
            ex[i] = ex.get(i, 0) + v["amount"]
    out, f = [None] * len(close), 1.0
    for i in range(len(close) - 1, -1, -1):
        out[i] = close[i] * f if close[i] is not None else None
        if i in ex:
            prev = next((close[j] for j in range(i - 1, -1, -1) if close[j]), None)
            if prev and ex[i] < prev:
                f *= 1 - ex[i] / prev
    return out


_RATES = {}


def usd_rate(iso):
    """A function day -> dollars per unit of iso (the last rate on or before that day), or None."""
    if iso not in _RATES:
        _RATES[iso] = None
        f = ROOT / "data/raw" / f"{fx.rate_ticker(iso)}.json"
        res = json.loads(f.read_text())["chart"]["result"] if f.exists() else None
        if res:
            r = res[0]
            # Yahoo stamps each day's rate at London midnight (23:00 UTC in summer), and the
            # file's gmtoffset is only today's, so date each bar by its UTC midday instead.
            pts = sorted((datetime.datetime.fromtimestamp(x + 12 * 3600, datetime.timezone.utc).strftime("%Y-%m-%d"), c)
                         for x, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c)
            if pts:
                ds, vs = [p[0] for p in pts], [p[1] for p in pts]
                _RATES[iso] = lambda d: vs[i] if (i := bisect.bisect_right(ds, d) - 1) >= 0 else None
    return _RATES[iso]


def span(d, start, end, listed=""):
    """(base, inside, since) for a stock that counts in a period, else None.
    inside: indexes of its trading days in the period. base: the day its return is measured from,
    the last one before the period, or its first trading day if it started trading partway
    through; since is then that day, else "". A stock counts only if it was still trading at the
    end of the period. Days before listed belong to a shell company and are ignored."""
    days, adj = d[0], d[1]
    live = [i for i, x in enumerate(days) if x >= listed and x <= end and adj[i] is not None]
    inside = [i for i in live if days[i] >= start]
    before = [i for i in live if days[i] < start]
    cutoff = (datetime.date.fromisoformat(end) - datetime.timedelta(days=END_DAYS)).isoformat()
    if not inside or days[inside[-1]] < cutoff:
        return None
    if before:
        return before[-1], inside, ""
    return (inside[0], inside, days[inside[0]]) if len(inside) > 1 else None


def period_stats(d, start, end, listed=""):
    """(return, average daily dollar volume, since) for a period, or None if the stock doesn't count (span())."""
    sp = span(d, start, end, listed)
    if not sp:
        return None
    base, inside, since = sp
    adj, close, vol = d[1:]
    dollar_vol = sum((close[i] or 0) * (vol[i] or 0) for i in inside) / len(inside)
    return adj[inside[-1]] / adj[base] - 1, dollar_vol, since


def period_path(d, start, end, listed=""):
    """Downsampled price line for one period: [lo, hi, shape] (see the module docstring)."""
    sp = span(d, start, end, listed)
    if not sp:
        return None
    base, inside, since = sp
    vals = [d[1][i] for i in (inside if since else [base] + inside)]
    pick = [vals[round(k * (len(vals) - 1) / (PATH_N - 1))] for k in range(PATH_N)]
    r = [v / pick[0] for v in pick]
    lo, hi = min(r), max(r)
    width = hi - lo or 1
    shape = "".join(PATH_ABC[round((v - lo) / width * 63)] for v in r)
    return [round(lo, 3), round(hi, 3), shape]


def counts(data):
    """Answers per category id in a prompts.json dict."""
    return {p["id"]: len(p["items"]) for p in data.get("prompts", [])}


def committed():
    """The committed data/prompts.json (git HEAD), else the file on disk, else None."""
    try:
        txt = subprocess.run(["git", "show", "HEAD:data/prompts.json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        f = ROOT / "data/prompts.json"
        txt = f.read_text() if f.exists() else ""
    try:
        return json.loads(txt) if txt else None
    except ValueError:
        return None


def shrink(old, new):
    """Problems if the answer key shrank too far from old to new, else []."""
    if old is None:
        return []
    a, b = counts(old), counts(new)
    n_old, n_new = sum(a.values()), sum(b.values())
    if n_new and n_new >= MIN_KEEP * n_old:
        return []
    lost = sorted(((a[k] - b.get(k, 0), k) for k in a if b.get(k, 0) < a[k]), reverse=True)
    out = [f"answer key shrank from {n_old} to {n_new} answers (floor {MIN_KEEP:.0%}). "
           "Is data/raw/ empty? Run `make prices` first, or pass --allow-shrink if this is on purpose."]
    out += [f"  {k}: {a[k]} -> {b.get(k, 0)}" + ("" if k in b else " (category gone)") for _, k in lost[:40]]
    if len(lost) > 40:
        out.append(f"  ... and {len(lost) - 40} more categories")
    return out


def check(old_file, new_file):
    probs = shrink(json.loads(pathlib.Path(old_file).read_text()), json.loads(pathlib.Path(new_file).read_text()))
    for line in probs:
        print(line, file=sys.stderr)
    if not probs:
        print(f"shrink guard ok: {sum(counts(json.loads(pathlib.Path(new_file).read_text())).values())} answers")
    sys.exit(1 if probs else 0)


def main():
    if sys.argv[1:2] == ["--check"]:
        return check(*sys.argv[2:4])
    cats = expand(json.loads((ROOT / "config/categories.json").read_text()))
    periods = json.loads((ROOT / "config/periods.json").read_text())
    # Stats per distinct ticker, so a ticker in several categories is ranked once.
    tickers = sorted({c["ticker"] for cat in cats for c in cat["companies"]})
    # Per ticker, from any category that sets them: `listed` is the day the real company started
    # trading (after a SPAC merger the ticker's history starts with the shell company's prices);
    # `relisted` marks history that starts after the company was first public.
    listed = {c["ticker"]: c["listed"] for cat in cats for c in cat["companies"] if c.get("listed")}
    relisted = {c["ticker"] for cat in cats for c in cat["companies"] if c.get("relisted")}
    stats, first_day, paths = {}, {}, {}  # ticker -> {period: (ret, dv, since)}, first trading day, {period: path}
    for t in tickers:
        d = load(t)
        st = {}
        if d:
            first_day[t] = max(d[0][0] if d[0] else "", listed.get(t, ""))
            for p in periods:
                s = period_stats(d, p["start"], p["end"], listed.get(t, ""))
                if s:
                    st[p["id"]] = s
                    pth = period_path(d, p["start"], p["end"], listed.get(t, ""))
                    if pth:
                        paths.setdefault(t, {})[p["id"]] = pth
        if not st:
            print("no data:", t)
        stats[t] = st
    out_stats = {t: {} for t in tickers}
    for p in periods:
        dv = sorted(st[p["id"]][1] for st in stats.values() if p["id"] in st)
        if not dv:
            continue
        lo, hi = dv[int(len(dv) * LEV_CUTS[0])], dv[int(len(dv) * LEV_CUTS[1])]
        for t, st in stats.items():
            if p["id"] in st:
                r, v, since = st[p["id"]]
                out_stats[t][p["id"]] = [round(r, 4), 1 if v >= hi else 2 if v >= lo else 3] + ([since] if since else [])
    out = []
    for cat in cats:
        items = [[c["ticker"], c["name"], c.get("aliases", []), out_stats[c["ticker"]], 1 if c.get("stretch") else 0, first_day.get(c["ticker"], ""), 1 if c["ticker"] in relisted else 0]
                 for c in cat["companies"] if out_stats[c["ticker"]]]
        out.append({"id": cat["id"], "q": cat["title"], "icon": cat["icon"], "rule": cat.get("rule", ""),
                    "no_stock": no_stock(cat), "items": items, **({"letter": cat["letter"].upper()} if cat.get("letter") else {}),
                    **({"ex": cat["ex"]} if cat.get("ex") else {}),  # the rule's examples, which don't count (letters.py)
                    **({"group": cat["group"]} if cat.get("group") else {})})
    sched = json.loads((ROOT / "config/schedule.json").read_text())["days"] if (ROOT / "config/schedule.json").exists() else {}
    ids = {c["id"] for c in out}
    data = {"periods": periods, "prompts": out, "paths": {t: paths[t] for t in sorted(paths) if out_stats[t]},
            "schedule": {d: [k for k in sched[d] if k in ids] for d in sorted(sched)}}
    probs = shrink(committed(), data)
    if probs and "--allow-shrink" not in sys.argv:
        for line in probs:
            print(line, file=sys.stderr)
        print("data/prompts.json NOT written.", file=sys.stderr)
        sys.exit(1)
    (ROOT / "data/prompts.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    n = sum(len(p["items"]) for p in out)
    print("wrote data/prompts.json:", len(out), "categories,", n, "companies,", len(tickers), "tickers,", len(periods), "periods")
    for p in periods:
        short = [c["id"] for c in out if sum(1 for it in c["items"] if p["id"] in it[3]) < 8]
        if short:
            print(f"warning: under 8 playable companies in {p['id']}:", ", ".join(short))

if __name__ == "__main__":
    main()
