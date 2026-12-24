#!/usr/bin/env python3
"""Email the maintainer a weekly usage rundown, with an unsubscribe link.

weekly.sh runs this every Monday. It sends through Cloudflare Email Sending, and only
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


def build(rows, traffic, titles, today):
    """(subject, [(heading, header row or None, rows)])"""
    start, w, p = summarise(rows, today)
    end = today - timedelta(days=1)
    span = f"{start:%b} {start.day} to {end:%b} {end.day}"
    line = lambda name, k: [name, str(w[k]), str(p[k])]
    sections = [("This week", ["", "This week", "Week before"], [
        line("Players", "players"), line("New players", "new"), line("Played on an earlier day too", "back"),
        line("Games", "games"),
        ["Games finished", f"{w['finished']} ({pct(w['finished'], w['games'])})", f"{p['finished']} ({pct(p['finished'], p['games'])})"],
        line("Games shared", "shared"), line("Vault games", "vault"), line("Guesses", "guesses"),
        ["Guesses that scored", pct(w["scored"], w["guesses"]), pct(p["scored"], p["guesses"])],
        ["Guesses not on the list", pct(w["miss"], w["guesses"]), pct(p["miss"], p["guesses"])],
        ["Brands with no stock", pct(w["nostock"], w["guesses"]), pct(p["nostock"], p["guesses"])],
    ])]
    seen = {t[0]: t[3] for t in traffic}
    daily = []
    for i in range(7):
        d = start + timedelta(days=i)
        x = [r for r in w["rows"] if day(r[0]) == d]
        daily.append([f"{d:%a} {d:%b} {d.day}", str(len({r[5] for r in x if r[5]})), str(len({r[6] for r in x if r[6]})),
                      str(seen.get(d.isoformat(), "–"))])
    sections.append(("Day by day", ["", "Players", "Games", "Site visitors*"], daily))
    rounds = defaultdict(list)
    for r in w["rows"]:
        if r[1] == "round":
            rounds[r[4]].append(r[11])
    hard = sorted(((sum(n == 0 for n in v), len(v), c) for c, v in rounds.items()), key=lambda t: (-t[0] / t[1], -t[1], t[2]))
    hard = [[titles.get(c, c), f"{z} of {n}"] for z, n, c in hard if z and n >= 2][:5]
    if hard:
        sections.append(("Hardest rounds", ["", "Rounds with no answer"], hard))
    miss = Counter()
    for r in w["rows"]:
        if r[1] == "guess" and r[8] == "miss" and len(r[7].strip()) > 2:
            miss[(r[7].strip().lower(), r[4])] += r[-1]
    if miss:
        sections.append(("Top guesses not on the list", ["Typed", "Round", "Times"],
                         [[t, titles.get(c, c), str(n)] for (t, c), n in miss.most_common(8)]))
    many = lambda n, word: f"{n} {word}{'' if n == 1 else 's'}"
    if start - timedelta(days=7) <= IDS_BEGAN:
        sections[0] += ("Players, games and guesses have only been counted since Dec 20.",)
    return f"Stockpile, {span}: {many(w['players'], 'player')}, {many(w['games'], 'game')}", sections


NOTE = "* Different IP addresses Cloudflare saw, by UTC day. Includes bots."
IDS_BEGAN = date(2026, 12, 20)  # events before this carry no player or game ID


def render(subject, sections, link):
    cell = 'style="padding:4px 16px 4px 0;text-align:left;border-bottom:1px solid #ddd"'
    h = [f'<div style="font:15px/1.5 system-ui,sans-serif;max-width:560px"><h1 style="font-size:20px">{escape(subject)}</h1>']
    t = [subject, ""]
    for title, head, body, *note in sections:
        h.append(f'<h2 style="font-size:16px;margin:24px 0 4px">{escape(title)}</h2><table style="border-collapse:collapse"><tr>'
                 + "".join(f"<th {cell}>{escape(c)}</th>" for c in head) + "</tr>"
                 + "".join("<tr>" + "".join(f"<td {cell}>{escape(c)}</td>" for c in r) + "</tr>" for r in body) + "</table>"
                 + "".join(f'<p style="color:#666;font-size:13px">{escape(n)}</p>' for n in note))
        t += [title.upper(), *(f"{r[0]}: " + ", ".join(f"{v} ({c.lower().rstrip('*')})" for c, v in zip(head[1:], r[1:])) for r in body), *note, ""]
    more = "For charts, run make dashboard on your Mac."
    h.append(f'<p>{more}</p><p style="color:#666;font-size:13px">{NOTE}</p>'
             f'<p style="color:#666;font-size:13px">You get this every Monday. <a href="{escape(link)}">Unsubscribe</a></p></div>')
    t += [more, NOTE, "", f"You get this every Monday. Unsubscribe: {link}"]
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

    subject, sections = build(fetch_events(account, token, 90), fetch_traffic(token, 15), category_titles(), datetime.now().date())
    html, text = render(subject, sections, link)
    if a.preview:
        PREVIEW.parent.mkdir(parents=True, exist_ok=True)
        PREVIEW.write_text('<!doctype html><meta charset="utf-8">' + html)
        print(text + f"\n\nwrote {PREVIEW}; nothing sent")
        return
    res = json.loads(call("POST", f"{API}/accounts/{account}/email/sending/send", setting("CF_EMAIL_TOKEN") or token, json.dumps({
        "to": to, "from": FROM, "subject": subject, "html": html, "text": text,
        "headers": {"List-Unsubscribe": f"<{link}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
    }).encode()))
    r = res.get("result") or {}
    if not res.get("success") or not (r.get("delivered") or r.get("queued")):
        sys.exit(f"Email not sent: {res.get('errors') or 'the address bounced or is suppressed'}")
    print("Weekly email sent" if r.get("delivered") else "Weekly email queued")


if __name__ == "__main__":
    main()
