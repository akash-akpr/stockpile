#!/usr/bin/env python3
"""Email the maintainer a weekly usage rundown, with an unsubscribe link.

weekly.sh runs this every Sunday. It sends through Cloudflare Email Sending, and only
to REPORT_TO. Setup: docs/development.md "Weekly email".

    make weekly-email                    # send now
    make weekly-email ARGS=--preview     # write reports/analytics/weekly-email.html, send nothing
    make weekly-email ARGS=--off         # stop the emails (same as the unsubscribe link)
    make weekly-email ARGS=--on          # start them again

Settings, from the environment or ~/.config/stockpile/report.env (never in git: the repo is public):
    REPORT_TO       your address, a verified destination address in Cloudflare
    CF_EMAIL_TOKEN  a token that can send email (CF_API_TOKEN if unset)
CF_API_TOKEN, from cf.env as for dashboard.py, also needs R2 edit on the stockpile-data bucket.
Being unsubscribed is the R2 object report/unsubscribed, written by worker/src/report.js. If that
can't be checked, nothing is sent. The email has totals and typed guesses, never player IDs.
"""
import argparse
import json
import os
import secrets
import sys
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard import API, ROOT, category_titles, fetch_events, fetch_traffic, load_creds  # noqa: E402

BUCKET = "stockpile-data"
KEY, OFF = "report/key", "report/unsubscribed"
SITE = "https://stockpilegame.app"
FROM = {"address": "reports@stockpilegame.app", "name": "Stockpile"}
PREVIEW = ROOT / "reports" / "analytics" / "weekly-email.html"


def setting(name):
    if os.environ.get(name):
        return os.environ[name]
    path = Path.home() / ".config/stockpile/report.env"
    if path.exists():
        for line in path.read_text().splitlines():
            k, _, v = line.strip().partition("=")
            if k == name:
                return v.strip().strip("'\"")
    return ""


def call(method, url, token, body=None, ctype="application/json"):
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"Email not sent: Cloudflare said {e.code}: {e.read().decode()[:300]}")
    except OSError as e:
        sys.exit(f"Email not sent: {e}")


class Store:
    """The report/ objects in R2."""
    def __init__(self, account, token):
        self.base, self.token = f"{API}/accounts/{account}/r2/buckets/{BUCKET}/objects", token

    def names(self):
        d = json.loads(call("GET", f"{self.base}?prefix=report/", self.token))
        if not d.get("success"):
            sys.exit(f"Email not sent: couldn't check for an unsubscribe: {d.get('errors')}")
        return {o["key"] for o in d.get("result") or []}

    def get(self, name):
        return call("GET", f"{self.base}/{name}", self.token).decode().strip()

    def put(self, name, text):
        call("PUT", f"{self.base}/{name}", self.token, text.encode(), "text/plain")

    def delete(self, name):
        call("DELETE", f"{self.base}/{name}", self.token)


def day(ts):
    return datetime.fromtimestamp(ts).date()


def summarise(rows, today):
    """Totals for the 7 full days before today, and for the 7 before those."""
    first, days_played = {}, defaultdict(set)
    for r in rows:
        if r[5]:
            first.setdefault(r[5], day(r[0]))
            days_played[r[5]].add(day(r[0]))

    def week(start):
        end = start + timedelta(days=7)
        x = [r for r in rows if start <= day(r[0]) < end]
        players = {r[5] for r in x if r[5]}
        # Count games by ID: events can be sampled, so a game's start may be missing.
        games = {r[6] for r in x if r[6]}
        having = lambda ev: len({r[6] for r in x if r[1] == ev and r[6]})
        res = Counter()
        for r in x:
            if r[1] == "guess":
                res[r[8]] += r[-1]
        typed = sum(res.values()) - res["confirm"]  # a confirm follows its own "ask", so it isn't a new guess
        return {"rows": x, "players": len(players), "new": sum(first[p] >= start for p in players),
                "back": sum(any(d < max(e for e in days_played[p] if e < end) for d in days_played[p]) for p in players),
                "games": len(games), "finished": having("finish"), "shared": having("share"),
                "vault": len({r[6] for r in x if r[6] and r[3] != "12m"}),
                "guesses": typed, "scored": res["hit"] + res["confirm"], "miss": res["miss"], "nostock": res["nostock"]}

    start = today - timedelta(days=7)
    return start, week(start), week(start - timedelta(days=7))


def pct(a, b):
    return f"{a / b:.0%}" if b else "–"


IDS_BEGAN = date(2026, 12, 20)  # events before this carry no player or game ID
# The game's look (docs/design.md "Bold poster"): ink on yellow, condensed capitals, no red or green.
INK, SOFT, LINE, YELLOW = "#111111", "#5c5c5c", "#dddddd", "#ffd23f"
POSTER = "font-family:'Avenir Next Condensed','Roboto Condensed','Arial Narrow',Impact,sans-serif;font-weight:800;text-transform:uppercase"


def many(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def build(rows, traffic, titles, today):
    """Everything the email shows, most important first."""
    start, w, p = summarise(rows, today)
    end = today - timedelta(days=1)
    full = start - timedelta(days=7) >= IDS_BEGAN  # the week before was counted in full
    name = lambda c: titles.get(c, c)

    def change(k):
        if not full:
            return ""
        d = w[k] - p[k]
        return "same as last week" if not d else f"{'up' if d > 0 else 'down'} {abs(d)} from {p[k]}"

    def change_pct(k, of):
        return f"{pct(p[k], p[of])} last week" if full and p[of] else ""

    tiles = [("Players", str(w["players"]), change("players")),
             ("New players", str(w["new"]), change("new")),
             ("Games", str(w["games"]), change("games")),
             ("Games finished", pct(w["finished"], w["games"]), change_pct("finished", "games"))]

    rounds = defaultdict(list)
    for r in w["rows"]:
        if r[1] == "round":
            rounds[r[4]].append(r[11])
    hard = sorted(((sum(n == 0 for n in v), len(v), c) for c, v in rounds.items()), key=lambda t: (-t[0] / t[1], -t[1], t[2]))
    hard = [(name(c), z, n) for z, n, c in hard if z and n >= 2][:5]
    miss = Counter()
    for r in w["rows"]:
        if r[1] == "guess" and r[8] == "miss" and len(r[7].strip()) > 2:
            miss[(r[7].strip().lower(), r[4])] += r[-1]
    miss = [(t, name(c), n) for (t, c), n in miss.most_common(5)]

    per_player = defaultdict(set)
    for r in w["rows"]:
        if r[5] and r[6]:
            per_player[r[5]].add(r[6])
    top = max(map(len, per_player.values()), default=0)
    notes = []
    if w["players"]:
        notes.append(f"{w['back']} of {many(w['players'], 'player')} had also played on an earlier day.")
        notes.append(f"{w['shared']} of {many(w['games'], 'game')} {'was' if w['shared'] == 1 else 'were'} shared.")
    if len(per_player) > 1 and top >= 5 and top / w["games"] >= .25:
        notes.append(f"One player made up {top} of the {w['games']} games.")
    if hard:
        c, z, n = hard[0]
        notes.append(f"Hardest round: {c}. Nobody named a stock in {f'any of its {n} games' if z == n else f'{z} of its {n} games'}.")

    seen = {t[0]: t[3] for t in traffic}
    days = []
    for i in range(7):
        d = start + timedelta(days=i)
        x = [r for r in w["rows"] if day(r[0]) == d]
        counted = d >= IDS_BEGAN
        days.append((f"{d:%a} {d.day}", len({r[6] for r in x if r[6]}) if counted else None,
                     len({r[5] for r in x if r[5]}) if counted else None, seen.get(d.isoformat())))
    other = w["guesses"] - w["scored"] - w["miss"] - w["nostock"]
    return {
        "subject": f"Stockpile: {many(w['players'], 'player')}, {many(w['games'], 'game')} this week",
        "span": f"{start:%b} {start.day} to {end:%b} {end.day}",
        "tiles": tiles, "notes": notes, "days": days, "guesses": w["guesses"], "vault": w["vault"], "games": w["games"],
        "mix": [("Scored", w["scored"], INK), ("Not on the list", w["miss"], "#ff5a1f"),
                ("Brand with no stock", w["nostock"], "#ffd23f"), ("Other, such as repeats", other, "#b9bdb9")],
        "hard": hard, "miss": miss,
        "since": "" if full else "Players and games have only been counted since Dec 20, so there is no full week to compare with yet.",
    }


def render(b, link):
    """(html, text). Tables and inline styles only: mail apps drop most other layout."""
    e = escape
    table = '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse">'
    small = f"font-size:13px;line-height:18px;color:{SOFT}"
    head = lambda s: f'<h2 style="{POSTER};font-size:24px;line-height:28px;margin:34px 0 10px;color:{INK}">{e(s)}</h2>'

    def bar(share, colour):
        fill = max(2, round(share * 100)) if share else 0
        cells = f'<td width="{fill}%" bgcolor="{colour}" style="height:16px;font-size:0;line-height:0">&nbsp;</td>' if fill else ""
        rest = f'<td style="height:16px;font-size:0;line-height:0">&nbsp;</td>' if fill < 100 else ""
        return f"{table}<tr>{cells}{rest}</tr></table>"

    def tile(t):
        label, value, note = t
        return (f'<td width="50%" valign="top" style="padding:0 12px 14px 0">'
                f'<div style="font-size:15px;line-height:20px;color:{INK}">{e(label)}</div>'
                f'<div style="{POSTER};font-size:64px;line-height:62px;color:{INK}">{e(value)}</div>'
                + (f'<div style="font-size:14px;line-height:18px;color:{INK}">{e(note)}</div>' if note else "") + "</td>")

    td = f"padding:7px 0;border-bottom:1px solid {LINE};font-size:15px;line-height:20px"
    h = [f'<div style="font-family:system-ui,-apple-system,Segoe UI,Arial,sans-serif;max-width:560px;margin:0 auto;color:{INK};background:#ffffff">'
         f'{table}<tr><td bgcolor="{YELLOW}" style="background:{YELLOW};padding:20px 20px 8px">'
         f'<h1 style="{POSTER};font-size:32px;line-height:34px;margin:0 0 2px;color:{INK}">Your week on Stockpile</h1>'
         f'<p style="font-size:15px;margin:0 0 18px;color:{INK}">{e(b["span"])}</p>'
         f'{table}<tr>{tile(b["tiles"][0])}{tile(b["tiles"][1])}</tr><tr>{tile(b["tiles"][2])}{tile(b["tiles"][3])}</tr></table></td></tr></table><div style="padding:0 20px">']
    if b["since"]:
        h.append(f'<p style="{small};margin:12px 0 0">{e(b["since"])}</p>')
    if b["notes"]:
        h.append(head("Worth knowing") + '<ul style="margin:0;padding:0 0 0 20px;font-size:16px;line-height:24px">'
                 + "".join(f'<li style="margin:0 0 6px">{e(n)}</li>' for n in b["notes"]) + "</ul>")

    most = max((g or 0 for _, g, _, _ in b["days"]), default=0) or 1
    h.append(head("Games each day") + table)
    for d, g, _, _ in b["days"]:
        h.append(f'<tr><td width="70" style="padding:4px 0;font-size:15px">{e(d)}</td><td style="padding:4px 10px 4px 0">{bar((g or 0) / most, INK)}</td>'
                 f'<td width="80" style="padding:4px 0;font-size:15px;white-space:nowrap">{"<b>" + str(g) + "</b>" if g is not None else f"""<span style="{small}">not counted</span>"""}</td></tr>')
    h.append(f'</table><p style="{small};margin:6px 0 0">{b["vault"]} of {b["games"]} were Vault games; the rest were Daily.</p>')

    if b["guesses"]:
        h.append(head(f"How {b['guesses']:,} {'guess' if b['guesses'] == 1 else 'guesses'} went") + table)
        for label, n, colour in b["mix"]:
            if n:
                h.append(f'<tr><td width="165" style="padding:4px 8px 4px 0;font-size:15px;line-height:20px">{e(label)}</td><td style="padding:4px 10px 4px 0">{bar(n / b["guesses"], colour)}</td>'
                         f'<td width="44" style="padding:4px 0;font-size:15px"><b>{pct(n, b["guesses"])}</b></td></tr>')
        h.append("</table>")
    if b["hard"]:
        h.append(head("Rounds that stumped people") + table)
        h += [f'<tr><td style="{td}">{e(c)}</td><td align="right" style="{td}">no answer in <b>{z} of {n}</b></td></tr>' for c, z, n in b["hard"]]
        h.append("</table>")
    if b["miss"]:
        h.append(head("Most-typed misses") + table)
        h += [f'<tr><td style="{td}"><b>{e(t)}</b><br><span style="{small}">in {e(c)}</span></td><td align="right" style="{td}">{many(n, "time")}</td></tr>' for t, c, n in b["miss"]]
        h.append("</table>")
    visitors = [v for *_, v in b["days"] if v is not None]
    foot = ([f"Site traffic: {min(visitors)} to {max(visitors)} different IP addresses a day, including bots."] if visitors else []) \
        + ["For charts and each player's games, run make dashboard on your Mac."]
    h.append(f'<p style="{small};margin:32px 0 0;padding:14px 0 0;border-top:1px solid {LINE}">{"<br>".join(map(e, foot))}</p>'
             f'<p style="{small};margin:10px 0 20px">You get this every Sunday. <a href="{e(link)}" style="color:{INK}">Unsubscribe</a></p></div></div>')

    t = [f"YOUR WEEK ON STOCKPILE, {b['span']}", "", *(f"{l}: {v}" + (f" ({n})" if n else "") for l, v, n in b["tiles"])]
    t += [b["since"]] if b["since"] else []
    t += ["", "WORTH KNOWING", *("- " + n for n in b["notes"])] if b["notes"] else []
    t += ["", "GAMES EACH DAY", *(f"{d}: " + ("not counted" if g is None else f"{many(g, 'game')}, {many(pl, 'player')}") for d, g, pl, _ in b["days"])]
    if b["guesses"]:
        t += ["", f"HOW {b['guesses']:,} {'GUESS' if b['guesses'] == 1 else 'GUESSES'} WENT", *(f"{l}: {pct(n, b['guesses'])}" for l, n, _ in b["mix"] if n)]
    t += ["", "ROUNDS THAT STUMPED PEOPLE", *(f"{c}: no answer in {z} of {n}" for c, z, n in b["hard"])] if b["hard"] else []
    t += ["", "MOST-TYPED MISSES", *(f"{q} (in {c}): {many(n, 'time')}" for q, c, n in b["miss"])] if b["miss"] else []
    t += ["", *foot, "", f"You get this every Sunday. Unsubscribe: {link}"]
    return "".join(h), "\n".join(t)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--preview", action="store_true", help="write the email to a file and send nothing")
    g.add_argument("--off", action="store_true", help="unsubscribe")
    g.add_argument("--on", action="store_true", help="subscribe again")
    ap.add_argument("--scheduled", action="store_true", help="for weekly.sh: do nothing if email isn't set up")
    a = ap.parse_args()

    to = setting("REPORT_TO")
    if a.scheduled and not to:
        print("Weekly email not set up (no REPORT_TO)")
        return
    account, token = load_creds()
    store = Store(account, token)
    if a.off:
        store.put(OFF, datetime.now().isoformat())
        print("Weekly email is off")
        return
    if a.on:
        if OFF in store.names():
            store.delete(OFF)
        print("Weekly email is on")
        return

    link = f"{SITE}/api/report/unsubscribe?k=preview"
    if not a.preview:
        if not to:
            sys.exit("Email not sent: set REPORT_TO in ~/.config/stockpile/report.env")
        names = store.names()
        if OFF in names:
            print("Weekly email is off (unsubscribed); nothing sent")
            return
        if KEY not in names:
            store.put(KEY, secrets.token_hex(24))
        link = f"{SITE}/api/report/unsubscribe?k={store.get(KEY)}"

    report = build(fetch_events(account, token, 90), fetch_traffic(token, 15), category_titles(), datetime.now().date())
    html, text = render(report, link)
    if a.preview:
        PREVIEW.parent.mkdir(parents=True, exist_ok=True)
        PREVIEW.write_text('<!doctype html><meta charset="utf-8">' + html)
        print(text + f"\n\nwrote {PREVIEW}; nothing sent")
        return
    res = json.loads(call("POST", f"{API}/accounts/{account}/email/sending/send", setting("CF_EMAIL_TOKEN") or token, json.dumps({
        "to": to, "from": FROM, "subject": report["subject"], "html": html, "text": text,
        "headers": {"List-Unsubscribe": f"<{link}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
    }).encode()))
    r = res.get("result") or {}
    if not res.get("success") or not (r.get("delivered") or r.get("queued")):
        sys.exit(f"Email not sent: {res.get('errors') or 'the address bounced or is suppressed'}")
    print("Weekly email sent" if r.get("delivered") else "Weekly email queued")


if __name__ == "__main__":
    main()
