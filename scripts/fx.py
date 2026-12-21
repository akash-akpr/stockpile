"""Exchange rates for stocks priced in other currencies.

Most of the pool trades in US dollars. Companies listed only abroad (Nestlé on the
Swiss exchange, NESN.SW; Samsung in Seoul, 005930.KS) use their home listing, priced
in their own currency. The build turns those prices into US dollars day by day, so
returns are what a US investor would have made (the stock's move times the currency's
move) and dollar volume, which sets leverage, is ranked alongside everyone else.

A rate is Yahoo's daily series "<CUR>USD=X" (dollars per unit), saved in data/raw/
next to the tickers as <CUR>USD=X.json. Yahoo quotes London stocks in pence ("GBp"),
Johannesburg in cents ("ZAc") and Tel Aviv in agorot ("ILA"); those are scaled to the
main unit first.

Shared by fetch_prices.py (which rates to download), build_data.py (the conversion)
and prices_snapshot.py (rates go into the snapshot with the tickers).
"""
import json, pathlib

SUBUNIT = {"GBp": ("GBP", 0.01), "GBX": ("GBP", 0.01), "ZAc": ("ZAR", 0.01), "ILA": ("ILS", 0.01)}


def unit(cur):
    """(ISO currency, factor to it) for a Yahoo currency code: "GBp" -> ("GBP", 0.01)."""
    return SUBUNIT.get(cur, (cur or "USD", 1.0))


def rate_ticker(iso):
    """Yahoo symbol of the daily dollars-per-unit rate, or None for US dollars."""
    return None if iso == "USD" else f"{iso}USD=X"


def currency(path):
    """The Yahoo currency code in a downloaded chart file, or None if unreadable."""
    try:
        res = json.loads(pathlib.Path(path).read_text())["chart"]["result"]
        return res[0]["meta"].get("currency") if res else None
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def needed(raw, tickers):
    """Rate symbols the given tickers' files in raw need (empty when all trade in dollars)."""
    out = set()
    for t in tickers:
        r = rate_ticker(unit(currency(pathlib.Path(raw) / f"{t}.json"))[0])
        if r:
            out.add(r)
    return out
