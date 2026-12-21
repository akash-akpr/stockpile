"""Inline the data into src/index.html and write the pages in dist/.

  dist/index.html     the public page. It carries no answers: only the periods, and for the
                      "is this exactly another company's name?" check, hashes of every name
                      in the pool (DATA.pool) plus the generic first words (DATA.gen). Each
                      run's rounds come from our Worker (/api/day/, /api/vault/), see
                      docs/roadmap.md "Keep the answer key out of the page".
  dist/dev.html       the whole answer key inlined, plus src/dev.js pasted in at the
                      /*__DEV__*/ marker: a panel to jump between rounds, stop the clock, set
                      money or the date, and see (and play) every answer. Never deployed.
  dist/artifact.html  the whole answer key inlined, no dev panel: for running the game as a
                      Claude artifact, which can't reach our Worker. Never deployed.

All three are built from the same source, so they always match the game.
norm(), keys(), the generic-word rule and hash() below are twins of the page's; tests/play.cjs
checks DATA.pool and DATA.gen against what the page computes from the full key.
"""
import json, pathlib, re, unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
MARK = "/*__DATA__*/null"
DEV = "/*__DEV__*/"


def norm(s):
    # Python's lower() and unicodedata can differ from JS for rare characters (e.g. "İ"); the play test
    # compares every DATA.pool hash with the page's own computation, so CI catches any drift.
    """The page's norm(): lower, strip accents (U+0300-U+036F), & -> and, drop ' ’ . !, non-alphanumerics -> space, no leading 'the '."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(ch for ch in s if not 0x300 <= ord(ch) <= 0x36F).replace("&", " and ")
    s = re.sub(r"['\u2019.!]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^the ", "", s)


def keys(it):
    """The page's keys(it): normalised name and aliases, plus the ticker (lowercased, and normalised,
    so "SHOP.TO" also matches as "shop to") if longer than 1."""
    k = {norm(it[1]), *map(norm, it[2])}
    if len(it[0]) > 1:
        k.add(it[0].lower())
        k.add(norm(it[0]))
    return k


def fnv(s):
    """The page's hash(): FNV-1a over UTF-16 code units, 32-bit."""
    h, b = 2166136261, s.encode("utf-16-le")
    for i in range(0, len(b), 2):
        h = ((h ^ (b[i] | b[i + 1] << 8)) * 16777619) & 0xFFFFFFFF
    return h


def b36(n):
    out = ""
    while True:
        n, r = divmod(n, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
        if not n:
            return out


def shell(data):
    """The public page's DATA: periods, pool hashes, generic words, and the names of brands that are
    only no-stock brands (not answers: "Nordstrom isn't a stock"). No categories, answers or schedule."""
    owners = {}
    for p in data["prompts"]:
        for it in p["items"]:
            for k in keys(it):
                if k:
                    owners.setdefault(k, set()).add(it[0])
        for b in p.get("no_stock", []):
            k = norm(b)
            if k:
                owners.setdefault(k, set()).add("")
    pool = {b36(fnv(k)) for k in owners} | {b36(fnv(k + "|" + t)) for k, ts in owners.items() for t in ts if t}
    firsts = {}
    for p in data["prompts"]:
        for it in p["items"]:
            for n in [it[1], *it[2]]:
                w = norm(n).split(" ")
                if len(w) > 1 and len(w[0]) >= 4:
                    firsts.setdefault(w[0], set()).add(it[0])
    gen = sorted(w for w, ts in firsts.items() if len(ts) >= 3)
    # As the page's poolNS(): the first spelling seen per normalised brand, kept if no company has that name.
    shown = {}
    for p in data["prompts"]:
        for b in p.get("no_stock", []):
            k = norm(b)
            if k and k not in shown:
                shown[k] = b
    nsb = sorted(b for k, b in shown.items() if owners.get(k) == {""})
    return {"periods": data["periods"], "pool": " ".join(sorted(pool)), "gen": gen, "nsb": nsb}


def main():
    src = (ROOT / "src/index.html").read_text()
    assert src.count(MARK) == 1, "src/index.html must contain the data marker exactly once"
    assert src.count(DEV) == 1, "src/index.html must contain the dev marker exactly once"
    raw = (ROOT / "data/prompts.json").read_text()
    full = raw.replace("<", "\\u003c")
    public = json.dumps(shell(json.loads(raw)), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    dev = (ROOT / "src/dev.js").read_text()
    assert "</script" not in dev.lower(), "src/dev.js must not contain </script"
    (ROOT / "dist").mkdir(exist_ok=True)
    (ROOT / "dist/index.html").write_text(src.replace(MARK, public).replace(DEV + "\n", ""))
    (ROOT / "dist/dev.html").write_text(src.replace(MARK, full).replace(DEV, dev.rstrip("\n")))
    (ROOT / "dist/artifact.html").write_text(src.replace(MARK, full).replace(DEV + "\n", ""))
    sizes = ", ".join(f"{n} {(ROOT / 'dist' / n).stat().st_size / 1e3:.0f} KB" for n in ("index.html", "dev.html", "artifact.html"))
    print(f"wrote dist/index.html, dist/dev.html and dist/artifact.html ({sizes})")


if __name__ == "__main__":
    main()
