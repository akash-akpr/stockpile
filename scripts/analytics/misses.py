#!/usr/bin/env python3
"""Weekly miss report: guesses that didn't score, and what each one probably needs.

Pulls `guess` events from Cloudflare (see worker/README.md) for the last few days and
groups the misses by round and typed text, normalised like the page. Each one gets an
idea for a fix from config/categories.json. Nothing is changed: a person decides.

  Already fixed            the round accepts it today
  Add X to this round?     it's exactly a company's name in another round
  Says not US-listed       a no-stock brand: the page already explains it
  Alias for X?             a typo or short form of a name in the pool
  New?                     a new company, alias or no-stock brand, or not a fit

It also lists "Did you mean…?" offers the player didn't take (a wrong suggestion?).

    make misses                                   # last 7 days -> reports/analytics/misses-<date>.md
    python3 scripts/analytics/misses.py --days 30 --stdout

The report holds what players typed, so it stays in the git-ignored reports/analytics/.
Don't paste it into issues or PRs: the repo is public. A fix goes in config; its PR names
only the names it adds. Credentials as for dashboard.py.
"""
import argparse
import json
import sys
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard import ROOT, load_creds, fetch_events  # noqa: E402

JUNK = {"idk", "i dont know", "test", "testing", "asdf", "no", "yes", "none", "pass", "skip"}


def norm(s):
    """The page's norm(): lower case, no accents, & -> and, no ' . !, other symbols -> space, no leading 'the'."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("&", " and ")
    s = "".join(c for c in s if c not in "'’.!")
    s = "".join(c if c.isascii() and c.isalnum() else " " for c in s)
    s = " ".join(s.split())
    return s[4:] if s.startswith("the ") else s


def lev(a, b):
    """Edits between two names, a swap of neighbouring letters counting as one (as on the page)."""
    if abs(len(a) - len(b)) > 2:
        return 9
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        d[i][0] = i
    for j in range(len(b) + 1):
        d[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[len(a)][len(b)]


def load_pool():
    cats = json.loads((ROOT / "config" / "categories.json").read_text())
    keys = {}       # category id -> set of keys
    owners = defaultdict(set)   # key -> {(category id, ticker, display name)}
    brands = {}     # key -> no-stock brand as written
    for c in cats:
        ks = set()
        for co in c.get("companies", []):
            k = {norm(co["name"]), *map(norm, co.get("aliases", []))}
            if len(co["ticker"]) > 1:
                k.add(co["ticker"].lower())
            for x in k:
                owners[x].add((c["id"], co["ticker"], co["name"]))
            ks |= k
        for b in c.get("no_stock", []):
            ks.add(norm(b))
            brands.setdefault(norm(b), b)
        keys[c["id"]] = ks
    titles = {c["id"]: c.get("title", c["id"]) for c in cats}
    return keys, owners, brands, titles


def hint(cat, q, keys, owners, brands):
    if q in keys.get(cat, ()):  # letter rounds list no companies in config, so they never show this
        return "Already fixed"
    if q in owners:
        tick = {}
        for c, t, n in sorted(owners[q], key=lambda o: len(o[2])):
            tick.setdefault(t, [n, set()])[1].add(c)
        return "Add to this round? " + "; or ".join(f"{n} ({t}), in {len(cs)} round{'s' if len(cs) > 1 else ''}: "
                                         f"{', '.join(sorted(cs)[:3])}{'…' if len(cs) > 3 else ''}"
                                         for t, (n, cs) in tick.items())
    if q in brands:
        return f"Says not US-listed ({brands[q]})"
    if len(q) >= 4:
        # The page's own reach: a unique 4+ letter start, or 1 typo (2 from 9 letters; a swap is one).
        # 4-letter guesses get 1 typo here too, which the page doesn't allow: worth an alias.
        tol = 2 if len(q) >= 9 else 1
        here = lambda k: any(c == cat for c, _, _ in owners[k])  # a name in this round first
        ok = lambda k: len(k) >= 4 and (k.startswith(q) or lev(q, k) <= tol) and (len(q) >= 5 or here(k))
        near = sorted((k for k in owners if ok(k)),
                      key=lambda k: (not here(k), lev(q, k), k))
        if near:
            o = sorted(owners[near[0]], key=lambda o: (o[0] != cat, len(o[2])))[0]
            more = f" (+{len(near) - 1} more)" if len(near) > 1 else ""
            return f"Alias for {o[2]} ({o[1]})? Close to {near[0]!r}{more}"
    return "New company, alias or no-stock brand? Or not a fit"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--stdout", action="store_true", help="print the report instead of writing a file")
    a = ap.parse_args()

    account, token = load_creds()
    rows = fetch_events(account, token, a.days)
    keys, owners, brands, titles = load_pool()

    # rows: ts, blob1..9 (1 event, 2 day, 3 period, 4 cat, 5 player, 6 game, 7 typed, 8 outcome, 9 ticker), doubles, weight
    guesses = [r for r in rows if r[1] == "guess"]
    confirmed = {(r[6], r[9]) for r in guesses if r[8] == "confirm"}
    miss = defaultdict(lambda: {"n": 0, "players": set(), "typed": defaultdict(int)})
    nostock = defaultdict(lambda: {"n": 0, "players": set()})
    declined = defaultdict(lambda: {"n": 0, "players": set()})
    junk = 0
    for r in guesses:
        cat, player, game, typed, res, tk, w = r[4], r[5], r[6], r[7], r[8], r[9], r[-1]
        q = norm(typed or "")
        if res == "miss":
            if len(q) < 3 or q in JUNK:
                junk += w
                continue
            m = miss[(cat, q)]
            m["n"] += w; m["players"].add(player); m["typed"][typed.strip()] += w
        elif res == "nostock":
            m = nostock[(cat, q)]; m["n"] += w; m["players"].add(player)
        elif res == "ask" and (game, tk) not in confirmed:
            m = declined[(cat, q, tk)]; m["n"] += w; m["players"].add(player)

    order = lambda d: sorted(d.items(), key=lambda kv: (-len(kv[1]["players"]), -kv[1]["n"], kv[0]))
    out = [f"# Stockpile misses, last {a.days} days (to {date.today()})", "",
           f"{len(guesses)} guesses, {sum(v['n'] for v in miss.values())} misses "
           f"({len(miss)} distinct), {junk} junk misses skipped. Private: holds what players typed.", ""]
    if miss:
        out += ["## Misses", "", "| Players | Times | Round | Typed | Idea |", "| --: | --: | --- | --- | --- |"]
        for (cat, q), v in order(miss):
            shown = max(v["typed"], key=v["typed"].get)
            out.append(f"| {len(v['players'])} | {v['n']} | {titles.get(cat, cat)} | {shown} | {hint(cat, q, keys, owners, brands)} |")
        out.append("")
    if declined:
        out += ["## “Did you mean” not taken", "", "| Players | Times | Round | Typed | Offered (wrong suggestion? needs an alias?) |", "| --: | --: | --- | --- | --- |"]
        for (cat, q, tk), v in order(declined):
            out.append(f"| {len(v['players'])} | {v['n']} | {titles.get(cat, cat)} | {q} | {tk} |")
        out.append("")
    if nostock:
        out += ["## No-stock brands typed (working as meant)", "", "| Players | Times | Round | Typed |", "| --: | --: | --- | --- |"]
        for (cat, q), v in order(nostock)[:40]:
            out.append(f"| {len(v['players'])} | {v['n']} | {titles.get(cat, cat)} | {q} |")
        out.append("")
    text = "\n".join(out)
    if a.stdout:
        print(text)
        return
    path = a.out or ROOT / "reports" / "analytics" / f"misses-{date.today()}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    print(f"wrote {path}: {len(miss)} distinct misses, {len(declined)} declined offers")


if __name__ == "__main__":
    main()
