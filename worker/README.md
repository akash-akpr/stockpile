# Stockpile Worker: usage events and share previews

A Cloudflare Worker on two paths of `stockpilegame.app`: `/api/event` (below)
and `/r/*`, the share links (see "Share links").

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

Outcomes (`res`): `hit` scored, `ask` offered as "Did you mean…?",
`confirm` that offer taken, `dup` already named, `miss` not on the list,
`nostock` a known brand that isn't a US-listed stock, `gone` a company no
longer listed for this period, `letter` wrong first letter in a letter round.

Columns: `blob1` event, `blob2` day, `blob3` period, `blob4` category,
`blob5` player ID, `blob6` game ID, `blob7` text typed, `blob8` outcome,
`blob9` ticker; `double1` r, `double2` n, `double3` g, `double4` bank,
`double5` broke, `double6` d7, `double7` seconds. `index1` is the player ID
(the event name for old rows and if the ID is missing), so sampling keeps or
drops a player's events together. Analytics Engine keeps rows for about three
months.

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

## Deploy

```sh
cd worker
npx wrangler login     # once, in the Cloudflare account that has stockpilegame.app
npx wrangler deploy
```

Deploy the Worker before merging a page change that sends events or share
links. Until it's deployed, beacons get an error from GitHub Pages and are
silently dropped, and share links open GitHub's 404 page with no preview.

Check it:
`curl -i -X POST https://stockpilegame.app/api/event -d '{"t":"share"}'`
returns 204, and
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
