"""Fill letter categories ("Starts with C") from the rest of the category pool.

A category in config/categories.json with a "letter" field lists no companies of its
own. Every ticker anywhere in the pool whose company name or one of its brands starts
with that letter becomes an answer: "Cheetos" counts for PepsiCo in the C round. So
the letter rounds grow and shrink with the pool and never need hand editing.

For each ticker:
  keys     = its display names (without the part in brackets) and its aliases,
             kept when their normalised form starts with the letter
  name     = the shortest qualifying display name, or the brand as written in a
             display name; followed by "(Company)" when that's a brand of a
             company with another name, e.g. "Cheetos (PepsiCo)"
  listed / relisted are copied from the pool, as they are per ticker anyway.
A key that would mean two tickers in one round goes to the ticker whose company
name it is, or is dropped when neither has it as its name.
no_stock is every no_stock brand in the pool that starts with the letter and isn't
an answer in the round.

Examples: a category's "examples" are the names its rule gives away ("like CAKE or LUV").
expand() takes them out of the answers and hands them on as "ex": [[example, ticker,
[every name that means it]], ...], so the page can say why they don't count. In a normal
category the whole company goes (LUV, Southwest); in a letter round only that brand does,
so Cap'n Crunch still counts for PepsiCo when Cheetos is the example.

The page checks that what the player types starts with the letter, so a ticker
like PEP can't score in the C round.
"""
import re
import unicodedata
from collections import Counter, defaultdict


def norm(s):
    """Python twin of the page's norm()."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).replace("&", " and ")
    s = re.sub(r"['\u2019.!]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^the ", "", s)


def base(name):
    return re.sub(r"\s*\(.*?\)", "", name).strip()


def expand(cats):
    """Return cats with each letter category's companies and no_stock filled in, and every category's
    examples moved from its companies to "ex"."""
    pool = [c for c in cats if not c.get("letter")]
    names, aliases, flags = defaultdict(Counter), defaultdict(set), defaultdict(dict)
    for c in pool:
        for co in c["companies"]:
            t = co["ticker"]
            names[t][co["name"]] += 1
            aliases[t].update(co.get("aliases", []))
            for k in ("listed", "relisted"):
                if co.get(k):
                    flags[t][k] = co[k]
    company = {t: parent(t, ns) for t, ns in names.items()}
    return [fill(c, pool, names, aliases, flags, company) if c.get("letter") else without_examples(c) for c in cats]


def without_examples(cat):
    """A normal category with its examples' companies moved to "ex"."""
    if not cat.get("examples"):
        return cat
    companies, ex = list(cat["companies"]), []
    for e in cat["examples"]:
        co = next((c for c in companies if norm(e) in {norm(x) for x in (c["ticker"], c["name"], *c.get("aliases", []))}), None)
        if co is None:
            raise ValueError(f"{cat['id']}: example {e!r} isn't a company in the category")
        companies.remove(co)
        ex.append([e, co["ticker"], [co["name"], *co.get("aliases", []), *([co["ticker"]] if len(co["ticker"]) > 1 else [])]])
    return {**cat, "companies": companies, "ex": ex}


# Where the scoring in parent() picks a brand, not the company that owns it.
PARENT = {
    "ALGN": "Align", "AXON": "Axon", "BEKE": "KE Holdings", "BLMN": "Bloomin' Brands", "BRBR": "BellRing",
    "BRK-B": "Berkshire Hathaway", "BUD": "AB InBev", "CAR": "Avis Budget", "CC": "Chemours", "CHTR": "Charter",
    "CCEP": "Coca-Cola Europacific", "CPRI": "Capri", "CRM": "Salesforce", "DBI": "Designer Brands",
    "DHX": "DHI Group", "DIN": "Dine Brands", "EAT": "Brinker", "EIX": "Edison", "ELV": "Elevance",
    "EMN": "Eastman", "EPC": "Edgewell", "EYE": "National Vision", "FBIN": "Fortune Brands",
    "FIZZ": "National Beverage", "FLUT": "Flutter", "FMX": "Femsa", "GEN": "Gen Digital",
    "GM": "General Motors", "GOLF": "Acushnet", "GPC": "Genuine Parts", "HAIN": "Hain Celestial",
    "IRTC": "iRhythm", "JJSF": "J&J Snack Foods", "KDP": "Keurig Dr Pepper", "LRN": "Stride",
    "LYV": "Live Nation", "MED": "Medifast", "MTCH": "Match Group", "NXST": "Nexstar", "OMC": "Omnicom",
    "OSK": "Oshkosh", "PG": "P&G", "PRKS": "United Parks", "PVH": "PVH", "QSR": "Restaurant Brands",
    "ROL": "Rollins", "RSI": "Rush Street", "SAM": "Boston Beer", "SSP": "Scripps",
    "STZ": "Constellation Brands", "TEX": "Terex", "THO": "Thor Industries", "TPR": "Tapestry",
    "YUMC": "Yum China",
}


def parent(t, ns):
    """The company behind a ticker, from its display names: the name part used most often,
    counting both "Brand (Company)" and "Company (Brand)"; bracketed descriptions in lower
    case ("(flooring)") and lists ("(Pace, Rao's)") don't count. Ties go to a part that is a
    whole display name on its own, then to the shorter."""
    score, alone = Counter(), set()
    for n, k in ns.items():
        score[base(n)] += k
        m = re.search(r"\((.*?)\)", n)
        if m and "," not in m.group(1) and m.group(1)[:1].isupper():
            score[m.group(1).strip()] += k
        else:
            alone.add(base(n))
    return PARENT.get(t) or sorted(score.items(), key=lambda x: (-x[1], x[0] not in alone, len(x[0]), x[0]))[0][0]


def titled(s):
    """Typing aliases are lower case: "mariano's" -> "Mariano's", "stp" -> "STP"."""
    if len(s) <= 3 and s.isalpha():
        return s.upper()
    return " ".join(w if w in ("of", "and", "the", "&") and i else w[:1].upper() + w[1:] for i, w in enumerate(s.split()))


def cased(key, t, names):
    """The brand as written in one of the ticker's display names, else title case."""
    for n in names[t]:
        m = re.search(r"(?<![\w])" + re.escape(key) + r"(?![\w])", n, re.I)
        if m:
            return m.group(0)
    return titled(key)


def fill(cat, pool, names, aliases, flags, company):
    L = cat["letter"].lower()
    starts = lambda s: norm(s).startswith(L)
    keys = {}  # ticker -> {norm key: text as written}
    for t in sorted(names):
        ks = {}
        for n in names[t]:
            if starts(base(n)):
                ks.setdefault(norm(base(n)), base(n))
        for a in sorted(aliases[t]):  # sorted: a set's order changes run to run
            if starts(a):
                ks.setdefault(norm(a), a)
        if ks:
            keys[t] = ks
    # Settle keys that would mean two tickers in this round.
    owners = defaultdict(set)
    for t, ks in keys.items():
        for k in ks:
            owners[k].add(t)
    for k, ts in owners.items():
        if len(ts) > 1:
            own = [t for t in ts if norm(company[t]) == k]
            for t in ts:
                if len(own) != 1 or t != own[0]:
                    del keys[t][k]
    # The page always matches a ticker, so a ticker beats another company's alias ("cw": Curtiss-Wright, not The CW).
    tick = {t.lower() for t in keys if len(t) > 1}
    for t, ks in keys.items():
        for k in [k for k in ks if k in tick and k != t.lower()]:
            del ks[k]
    # The rule's examples don't count: take out the brand and anything that starts with it ("taco bell chihuahua").
    ex = []
    for e in cat.get("examples", []):
        k0 = norm(e)
        t = next((t for t, ks in keys.items() if k0 in ks), None)
        if t is None:
            raise ValueError(f"{cat['id']}: example {e!r} isn't an answer in the round")
        out = [k for k in keys[t] if k == k0 or k.startswith(k0 + " ")]
        ex.append([e, t, [keys[t].pop(k) for k in out]])
    companies = []
    for t, ks in keys.items():
        if not ks:
            continue
        shown = sorted((base(n) for n in names[t] if norm(base(n)) in ks), key=lambda s: (len(s), s))
        if norm(company[t]) in ks:
            name = company[t]
        elif shown:
            name = shown[0]
        else:
            name = cased(min(ks.values(), key=lambda s: (len(s), s)), t, names)
        if norm(name) != norm(company[t]) and not starts(company[t]):
            name = f"{name} ({company[t]})"
        co = {"ticker": t, "name": name, "aliases": sorted(v for k, v in ks.items() if k != norm(name))}
        co.update(flags[t])
        companies.append(co)
    taken = {k for ks in keys.values() for k in ks} | {norm(n) for x in ex for n in x[2]} | {t.lower() for t in keys}
    seen, no_stock = set(), []
    for c in pool:
        for b in c.get("no_stock", []):
            k = norm(b)
            if k.startswith(L) and k not in taken and k not in seen:
                seen.add(k)
                no_stock.append(b)
    return {**cat, "companies": companies, "no_stock": sorted(no_stock, key=str.lower), **({"ex": ex} if ex else {})}
