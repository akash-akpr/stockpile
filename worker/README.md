# Stockpile Worker: usage events, finished runs, share previews and puzzle data

A Cloudflare Worker on seven paths of `stockpilegame.app`: `/api/event` (below),
`/api/run` and `/api/runs` (see "Finished runs"), `/r/*`, the share links (see "Share links"),
`/api/day/*` and `/api/vault/*`, the puzzle data (see "Puzzle data"), and
`/api/report/*`, the weekly email's unsubscribe link (`src/report.js`).

## Usage events

On `/api/event`, the live page sends a
beacon at a few points in the game and on every guess. The Worker checks each one and
writes one row to the Workers Analytics Engine dataset `stockpile_events`.
GitHub Pages still serves the game; only this one path goes to the Worker.

## What is collected

Every event carries `u`, a random player ID (16 hex characters) the page
makes on its first send and keeps in localStorage as `hr_uid`, and `gm`, a
random ID made fresh for each game. Nothing ties `u` to a name, account or
device beyond that browser: clearing site data gives a new one. `guess`
events carry what the player typed, with control characters removed and cut to
40 characters. No cookies or IP addresses are stored (Cloudflare still sees
the IP in transit, as for any request). The page sends events only
when it is served from `stockpilegame.app`, so `dev.html`, `make dev` and
`tests/play.cjs` send nothing.

| Event (`blob1`) | When | Fields |
| --- | --- | --- |
| `start` | Start pressed | `d7`: days played in the last 7 on this device, counted in the browser |
| `guess` | Each guess entered, and each "Did you mean" confirmed | `r` round, `cat` category id, `q` text typed (empty for `confirm`), `res` outcome, `tk` ticker matched, `s` seconds into the round |
| `round` | A round's clock runs out | `r` round number, `cat` category id, `n` names given, `g` round result in dollars |
| `finish` | Result screen | `bank` final money, `broke` round the run ended in (0 = finished) |
| `share` | Share pressed (share sheet or copy) | none |
| `again` | Play again pressed | none |
| `stats` | Your stats opened | none |

Outcomes (`res`): `hit` scored, `ask` offered as "Did you mean…?",
`confirm` that offer taken, `dup` already named, `miss` not on the list,
`nostock` a known brand that isn't a stock in the game, `gone` a company no
longer listed for this period, `letter` wrong first letter in a letter round,
`example` a name the category's own rule gives as an example.

Columns: `blob1` event, `blob2` day, `blob3` period, `blob4` category,
`blob5` player ID, `blob6` game ID, `blob7` text typed, `blob8` outcome,
`blob9` ticker; `double1` r, `double2` n, `double3` g, `double4` bank,
`double5` broke, `double6` d7, `double7` seconds. `index1` is the player ID
(the event name for old rows and if the ID is missing), so sampling keeps or
drops a player's events together. Analytics Engine keeps rows for about three
months.

## Finished runs

When a game ends, the live page sends the whole run once to `/api/run`, and
`src/runs.js` keeps it as one row of the `runs` table in the D1 database
`stockpile-runs` (binding `DB`, table in `migrations/`). Unlike the usage
events, rows aren't sampled and don't expire. They feed the player's own "Your
stats" screen.

- A row holds the player and game IDs, Daily or Vault, date, period and its
  dates, final money, the round the money ran out in, and per round the
  category and each company matched (ticker, name, return, leverage, dollars,
  seconds). No typed text, cookie or IP.
- The same game sent twice is kept once. Only a player's first finished Daily
  for a date is kept; every finished Vault run is.
- The Worker refuses a run with a bad shape, a date that isn't current, or
  picks that don't add up to the total. It doesn't check the picks against the
  answer key, so the rows aren't proof of a score and can't feed a ranking.
- A failed send is lost: the page keeps no copy.

`POST /api/runs` with `{"u": "<player ID>"}` returns that player's history: each
run's mode, date, period, total and round it went broke in; their best answer
and their worst. Answers leave out `partial` runs. An unknown ID gets an empty
history. Whoever has a player's ID can read this, so the ID goes in the body and
never in an address. No IDs are returned and nothing is cached.

The database was created on 2026-12-24 (its ID is in `wrangler.toml`). After
adding a migration, apply it before deploying:

```sh
cd worker
npx wrangler d1 migrations apply stockpile-runs --remote
```

Games finished between 2026-12-21 and the launch on 2026-12-24 were filled in
from the usage events with `scripts/analytics/backfill_runs.py` (safe to run
again). Events are sampled, so about half of those runs have picks missing
(`partial` = 1); their totals are right.

## Share links

The end screen's Share button sends a link that carries the result in its path:

```
https://stockpilegame.app/r/d/12m/20261218/14820/82s/1960_-1240_3410_310_380
                            │ │   │        │     │   └ each round's result, _ between
                            │ │   │        │     └ beat 82% of (s)imulated or (r)eal players
                            │ │   │        └ final money
                            │ │   └ day played
                            │ └ period id (12m, a year, 5y)
                            └ d daily, v Vault
```

- `GET /r/<...>` returns a small page with Open Graph and Twitter preview
  tags, so iMessage, WhatsApp, Slack, X and others show a card. A person who
  opens it is sent straight on to the game (`location.replace('/')`).
- `GET /r/<...>.png` is that card, 1200 x 630, drawn in `src/share.js` with
  no libraries: `src/raster.js` fills polygons and writes a 4-bit palette PNG
  (about 20 KB), and the text comes from Barlow Condensed ExtraBold outlines
  in `src/glyphs.js` (SIL Open Font License, `fonts/OFL.txt`; rebuild with
  `scripts/build_glyphs.py`). Images are kept in Cloudflare's cache for a year,
  since the same link always draws the same card.
- Only digits, `_`, `-` and short period ids are accepted, so a link can't
  put words on the card. Anything else redirects to the game.
- Nothing is stored or logged: the result lives only in the link.
- A card takes about 8 to 9 ms of CPU once warm (measured in Node). The Workers
  Free plan allows 10 ms per request, so a cold start can go over and that one
  preview shows without its picture; the title and description still show.
  The Paid plan has no such limit.

Check it in Node (no account needed), saving the sample cards to look at:
`node worker/test.mjs /tmp/cards`

## Puzzle data

So the page doesn't have to carry every answer (docs/roadmap.md "Keep the
answer key out of the page"), `src/puzzle.js` serves the rounds from the
private R2 bucket `stockpile-data` (binding `KEYS`):

- `GET /api/day/<YYYY-MM-DD>`: that date's 5 Daily rounds (`keys/days/<date>.json`),
  only once the date has started somewhere on Earth (UTC+14). Earlier
  requests for a future date get 404 `{"error":"not yet"}`, so neither the
  page nor the Worker hands out days ahead. (The repo is public and still
  holds the full answer key and schedule; see the roadmap item.) Recent days are cached 5 minutes, older
  ones a day.
- `GET /api/vault/<period>`: 5 Vault rounds for that period, dealt here (at
  most one per group, from categories with 8+ answers in the period) with a
  fresh random seed, which is returned for the page's simulated crowd.
  Never cached. Repeated calls can collect a period's whole Vault pool;
  accepted, since past years have nothing at stake.

The files are built by `scripts/build_keys.py` and uploaded by
`scripts/publish_keys.py` in the daily workflow
(`.github/workflows/daily-publish.yml`), only when its checks pass. Once
a day file is up, it is never overwritten after its day has started anywhere
(UTC+14, as the Worker's own gate), so answers don't change mid-game. Nothing about a request is stored.
`node worker/test.mjs` checks both endpoints against `dist/keys/` (build it
first).

## Deploy

```sh
cd worker
npx wrangler login     # once, in the Cloudflare account that has stockpilegame.app
npx wrangler deploy
```

Deploy the Worker before merging a page change that sends events or share
links. Until it's deployed, beacons get an error from GitHub Pages and are
silently dropped, and share links open GitHub's 404 page with no preview.

Deploy the Worker, and let the deploy job upload the puzzle data, before
merging a page change that fetches `/api/day/` or `/api/vault/`.

Check it:
`curl -s -o /dev/null -w '%{http_code}' -X POST https://stockpilegame.app/api/run -d '{}'`
returns 400,
`curl -i -X POST https://stockpilegame.app/api/event -d '{"t":"share"}'`
returns 204,
`curl -s https://stockpilegame.app/api/day/$(date -u +%F) | head -c 80` shows
today's rounds, and
`curl -s https://stockpilegame.app/r/d/12m/20261218/14820/82s/1960_-1240_3410_310_380 | grep og:image`
shows the card's address.

## Query

Make an API token with "Account Analytics: Read", then:

```sh
curl "https://api.cloudflare.com/client/v4/accounts/$ACCOUNT_ID/analytics_engine/sql" \
  -H "Authorization: Bearer $TOKEN" --data "$SQL"
```

Use `SUM(_sample_interval)` rather than `COUNT()` to count rows, since rows
may be sampled at high volume.

```sql
-- Funnel per day: starts, finishes, shares
SELECT blob2 AS day, blob1 AS event, SUM(_sample_interval) AS n
FROM stockpile_events WHERE timestamp > NOW() - INTERVAL '7' DAY
GROUP BY day, event ORDER BY day, event

-- Categories that stump players: share of rounds with no names
SELECT blob4 AS cat, SUM(_sample_interval) AS rounds,
  SUM(IF(double2 = 0, _sample_interval, 0)) / SUM(_sample_interval) AS zero_rate
FROM stockpile_events WHERE blob1 = 'round'
GROUP BY cat ORDER BY zero_rate DESC

-- Coming back: starts by days played in the last 7
SELECT double6 AS days_in_7, SUM(_sample_interval) AS starts
FROM stockpile_events WHERE blob1 = 'start'
GROUP BY days_in_7 ORDER BY days_in_7

-- One player's guesses, newest first (put a player ID from blob5 in place of the one below)
SELECT timestamp, blob2 AS day, blob6 AS game, double1 AS round, blob4 AS cat,
  blob7 AS typed, blob8 AS outcome, blob9 AS ticker, double7 AS secs
FROM stockpile_events WHERE blob1 = 'guess' AND blob5 = '0123456789abcdef'
ORDER BY timestamp DESC LIMIT 200

-- Most active players this week
SELECT blob5 AS player, COUNT(DISTINCT blob6) AS games, SUM(_sample_interval) AS guesses
FROM stockpile_events WHERE blob1 = 'guess' AND timestamp > NOW() - INTERVAL '7' DAY
GROUP BY player ORDER BY guesses DESC LIMIT 50

-- Misses typed most often (missing aliases or companies)
SELECT blob4 AS cat, lower(blob7) AS typed, SUM(_sample_interval) AS n
FROM stockpile_events WHERE blob1 = 'guess' AND blob8 = 'miss'
GROUP BY cat, typed ORDER BY n DESC LIMIT 100
```
