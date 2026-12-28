# Stockpile: development guide

How the game is built, hosted and scored. For what the game is, see the [README](../README.md); play it at [stockpilegame.app](https://stockpilegame.app).

There are two modes. **Daily**: everyone gets the same 5 categories each day, with returns over the last 12 months. **Vault**: the player picks a past year (or the last 5 full years) and gets 5 random categories, new every run.

## Layout

| Path | What it is |
| --- | --- |
| `src/index.html` | The game: one HTML file with all CSS and JS. The data goes in at the `/*__DATA__*/null` marker. |
| `config/categories.json` | The category pool. Each has a `rule`, an optional `group` for the daily set (see [Daily set](#daily-set)) shown under the round title, an `examples` list of the names its `rule` gives away (they can't score, see [How scoring works](#how-scoring-works)), a `no_stock` list of brands with no stock in the game (private, or listed somewhere the pool doesn't cover), written as players should see them ("M&M's", "OpenAI"), and companies with display names (brands people know), typing aliases, an optional `stretch` flag and an optional `relisted` flag (the ticker's price history starts later than the company was actually public, so its first trading day isn't an IPO date), and an optional `listed` date (the day a company that went public through a SPAC merger started trading as itself; earlier prices are ignored, since they belong to the shell company). Both apply to the ticker in every category. The same ticker can appear in several categories with its own name and aliases there. |
| `config/schedule.json` | The daily schedule: the 5 category ids for each date, written ahead by `scripts/schedule.py`. Days already in it never change (see [Daily set](#daily-set)). |
| `config/periods.json` | The periods, written by `scripts/roll_periods.py`: one with `"mode": "daily"` ("Last 12 months", id `12m`, the daily game's only period) and the Vault's full years and 5-year span (`"mode": "vault"`). An optional `phrase` names a period inside a sentence ("the last 12 months"). |
| `config/no_stock_notes.json` | One line per `no_stock` brand saying why it has no stock: who owns it, or when it stopped trading and who bought it. Starts with the brand (or "The" and the brand), at most 80 characters, no full stop; the validator checks this and that every brand has one. Ownership changes often, so check before writing one, and when unsure write "is a private company, so it has no stock". `build_page.py` puts these in every page, the public one too: they are not answers. |
| `scripts/letters.py` | Fills letter categories ("Starts with C"): a category with a `letter` field lists no companies; the build adds every ticker in the pool whose company name or one of its brands starts with that letter, named like "Cheetos (PepsiCo)", plus the pool's no-stock brands with that letter. Used by `build_data.py` and `validate_categories.py`. Parent names come from the display names, with a short override list (`PARENT`) where that picks a brand. |
| `scripts/fetch_prices.py` | Downloads daily prices from Yahoo Finance into `data/raw/` (git-ignored), with dividend events, plus the daily exchange rate (`EURUSD=X` and so on) for every currency a stock in the pool is priced in. |
| `scripts/fx.py` | Which exchange rates the pool needs, shared by the fetch, the build and the price snapshot (see [Stocks listed abroad](#stocks-listed-abroad)). |
| `scripts/schedule.py` | Extends (`extend`), repairs (`repair`) and checks (`check`) `config/schedule.json`. |
| `scripts/prices_snapshot.py` | Packs `data/raw/` into a reproducible snapshot, uploads it and pins it in `data/prices.lock.json`, or pulls the pinned one back (see [Price snapshot](#price-snapshot)). |
| `data/prices.lock.json` | Which price snapshot `data/prompts.json` was built from: bucket, key, sha256, ticker count. Written by `prices_snapshot.py pack`. |
| `scripts/build_data.py` | Computes each ticker's return and leverage per period into `data/prompts.json`, plus a 32-point price path per ticker and period for the chart drawn on each guess. |
| `src/dev.js` | Dev tools, pasted into `dist/dev.html` only (see [Dev build](#dev-build)). |
| `scripts/build_keys.py` | Splits `data/prompts.json` into the puzzle files the Worker serves: one per scheduled day and, per Vault period, an index plus one file per category, in `dist/keys/`. |
| `scripts/publish_keys.py` | Uploads `dist/keys/` to R2 (`keys/`) in the daily workflow: only new or changed files, and never a day that has started anywhere (UTC+14) once it's up. |
| `scripts/data_guard.py` | The daily workflow's last data check before publishing: priced answers per category and period against main's answer key, impossible returns, cut price histories, and days left in the schedule. `--daily` skips a few bad stocks and holds the Vault instead of failing. |
| `worker/` | The Cloudflare Worker: usage events, finished runs and each player's history (`/api/run`, `/api/runs`, kept in a D1 database), share-link previews and the puzzle data endpoints `/api/day/` and `/api/vault/` (see `worker/README.md`). |
| `scripts/build_page.py` | Writes `dist/index.html` (the public page: periods, name hashes, generic words and no-stock notes only), and `dist/dev.html` and `dist/artifact.html` (the whole key inlined). |
| `scripts/check_public_page.py` | Fails if the public page inlines any data field not on its allowed list (so no answers leak). Run by `checks.yml` on PRs and by `pages.yml` before deploying. |
| `scripts/validate_categories.py` | Checks the category config against downloaded prices: dead or delisted tickers, names or aliases that mean two companies in one round, and thin rounds. `--names` lists every ticker with Yahoo's name for it; `--no-prices` runs only the checks that don't need `data/raw/` (as CI does). Run after `make prices`; exits 1 on any FAIL. |
| `scripts/analysis/balance.py` | Flags thin or lopsided rounds per category and period in `data/prompts.json` and compares returns and leverage with an older build. Run from the repo root after `make` (see below). |
| `reports/balance/` | Saved balance reports. |
| `dist/index.html` | The public page (not in git: `make` writes it, CI builds it). It carries no answers: each run's rounds come from the Worker (`/api/day/`, `/api/vault/`), so served from anywhere but stockpilegame.app it shows "Couldn't load today's set". It inlines only the periods and, for the cross-pool name check, hashes of every name (`DATA.pool`) plus the generic first words (`DATA.gen`). |
| `dist/artifact.html` | The game with the whole answer key inlined and no dev panel, for running as a Claude artifact (which can't reach the Worker). Never deployed. |
| `dist/dev.html` | The game with the whole answer key inlined, plus a dev panel. Not for players, never deployed. `make dev` serves it. |
| `.github/workflows/checks.yml` | On every PR and push to main: the shrink guard against the base branch, the validator (`--no-prices`), the answer key against the pinned price snapshot (with the full validator; needs the Cloudflare R2 secrets), the page build and `tests/play.cjs`. |
| `.github/workflows/pages.yml` | Runs `checks.yml`, then builds `dist/index.html`, uploads only the puzzle files R2 doesn't have yet (`--only-new`) and publishes the page (only) to GitHub Pages when `src/`, `data/prompts.json` or the build or publish scripts change on main. |
| `.github/workflows/monthly-refresh.yml` | On the 1st of each month: rolls the periods, downloads prices, validates, rebuilds, plays the page, stores a new price snapshot and opens a PR. |

## Build

Needs Python 3.9 or later and no packages.

```sh
make prices-pull  # fetch the pinned price snapshot into data/raw/ (needs `npx wrangler login` once)
make prices   # download price history from Yahoo (skips tickers already downloaded)
make          # build data/prompts.json and dist/index.html (and dist/dev.html)
make snapshot # after downloading prices: pack and upload them, repoint data/prices.lock.json
make dev      # rebuild the page, serve it locally and open dist/dev.html
```

To add a company or category, add it to `config/categories.json`, run `make prices-pull` and `make prices`, then `python3 scripts/validate_categories.py --names` (fix every FAIL and check the names), then `make` and `make snapshot`, and commit `data/prices.lock.json` with `data/prompts.json`. To add a period, add it to `config/periods.json` (widen `--start`/`--end` in `fetch_prices.py` if needed) and run `make`.

`build_data.py` refuses to write `data/prompts.json` if the answer count falls below 95% of the committed one (or to 0), which is what happens when `data/raw/` is empty, for example on a fresh clone. It lists the categories that lost answers and exits 1. Pass `--allow-shrink` when the drop is on purpose; on a PR, add the `allow-shrink` label so CI's guard skips it.

To check balance against the previous build, save the old answer key and compare:

```sh
git show main:data/prompts.json > /tmp/old.json
python3 scripts/analysis/balance.py /tmp/old.json
```

## Hosting, daily publish and monthly refresh

The live game is `dist/index.html` on GitHub Pages. `dist/` isn't in git: `pages.yml` builds it from `src/` and `data/prompts.json` and deploys it whenever a merge to main changes one of them or `scripts/build_page.py` (or from the Actions tab: "Deploy to GitHub Pages" > Run workflow). `dist/dev.html` is never deployed.

The puzzle data the page fetches is published every day by `daily-publish.yml`, at 00:15 UTC (with retries at 06:30 and 12:30 that do nothing if a run already passed that UTC day) and after a merge to main that changes categories, the schedule, the answer key or its build scripts. It moves "Last 12 months" to end yesterday (the Vault years roll only with the monthly PR, which also redeploys the page that labels them), and downloads every ticker. It then runs the validator and `scripts/data_guard.py` with `--daily` (against main's committed answer key), the build, the Worker tests and `tests/play.cjs`. Only if none fails does it upload the day and Vault files to R2 (`scripts/publish_keys.py`); a file is uploaded only if it's new or its content changed. (The deploy, `pages.yml`, also uploads, but only files R2 doesn't have yet, so a period a new page names exists before the page does.) The page's own `DATA.pool` name hashes come from main's committed answer key, not the daily data; they only decide when to skip a "Did you mean", so a small difference between the two doesn't matter. The deploy never changes a puzzle file that's already up, so a change to the day or Vault file format must stay readable by the old page and the new one: files already in R2, and frozen days, keep the old format. No PR, no human step (user decision 2026-12-20), and nothing changes in git or on the page. A failed run publishes nothing; the game keeps serving what's up (day files go up weeks ahead) and GitHub emails the failure, with reports in the run's "daily-publish-reports" artifact. A day locks once it has started anywhere (UTC+14), so a run that uploads before 09:00 UTC refreshes tomorrow onward and the Daily is built from prices two days old. GitHub has started scheduled runs 8 to 9 hours late; a run that misses 09:00 refreshes the day after tomorrow onward, so prices are three days old. Run it by hand from the Actions tab: "Daily puzzle publish" > Run workflow. One bad stock doesn't stop it. A stock with no usable prices (dead, delisted, no exchange rate), an absurd 12-month return, or a history Yahoo has cut to its last days is left out of the Daily (`SKIP`); the page still knows the name and says we don't have prices for it, and its Vault returns stay as main has them. A problem only in past years, such as Yahoo correcting an old dividend, holds back the Vault files (`HOLD`), which keep their last good data while the Daily goes out. Both are listed in a GitHub issue, "Daily publish needs attention", which closes itself after a clean run. For a `SKIP`, remove or fix the ticker in a category PR; for a `HOLD`, if the new numbers are right, run "Monthly price refresh" early and merge it so the guard's baseline catches up (until then, alias fixes don't reach the Vault). The run still stops, publishing nothing, when more than 10 stocks are left out, more than 25 downloads fail, a category loses over half its answers, or a test fails.

The committed baseline (periods, answer key, price snapshot) still moves monthly: `monthly-refresh.yml` runs at 14:00 UTC on the 1st of every month. It runs `scripts/roll_periods.py` ("Last 12 months" ends yesterday; each January the finished year joins the Vault, the oldest Vault year drops off and the 5-year window moves on), downloads every ticker, runs the validator, `make`, `tests/play.cjs` and the balance comparison, stores the new prices as a snapshot (see [Price snapshot](#price-snapshot)), then opens a PR "Monthly price refresh: prices through …". Merging it updates the site and the baseline the daily guard compares with; the daily workflow then runs and republishes the puzzle files. A day file never changes once its day has started anywhere, so for that day it keeps its own 12-month window, and the page shows that file's own dates. If the validator or the play test fails, the PR is still opened with the output, and the run is marked failed: fix the PR branch (often a delisted ticker to remove from `config/categories.json`) or close it. Run it early from the Actions tab: "Monthly price refresh" > Run workflow.

One-time setup: Settings > Pages > Source "GitHub Actions"; Settings > Actions > General > tick "Allow GitHub Actions to create and approve pull requests". GitHub turns off scheduled workflows after 60 days with no commits, so merge the monthly PRs.

## Price snapshot

`data/raw/` holds Yahoo's raw prices (about 57 MB packed) and isn't in git. So that any build of `data/prompts.json` can be repeated, the prices it was built from are kept as one snapshot in our Cloudflare R2 bucket `stockpile-data` (key `prices/prices-<sha12>.tar.gz`), and `data/prices.lock.json` pins it by sha256. The bucket has no public access because the files are Yahoo's raw prices, which the page never ships (see the roadmap's "License and data terms").

- `make prices-pull` downloads the pinned snapshot, checks its sha256 and unpacks it into `data/raw/`. It overwrites those tickers' files and leaves any others alone. In a fresh clone or a worktree, this is the first step before `make`.
- `make snapshot` packs the files in `data/raw/` for every ticker in `config/categories.json`, writes `data/prices.lock.json` and uploads the snapshot. The tarball is byte-for-byte reproducible and its key is its hash, so the same prices always give the same key and an upload never replaces different content. Commit the lock with the `data/prompts.json` built from those prices.
- `python3 scripts/prices_snapshot.py status` says whether `data/raw/` matches the lock.
- Both use Wrangler (`wrangler r2 object get/put --remote`): locally your `npx wrangler login`, in CI the repo secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`.
- CI (`checks.yml`) pulls the pinned snapshot into an empty `data/raw/`, runs the full validator, rebuilds `data/prompts.json` and fails if it differs from the committed file. So a PR that changes the answer key must also change the lock, and the prices behind every live build stay on record. Without the secrets (PRs from forks), or before the first snapshot exists, the step says so and is skipped.
- The monthly refresh downloads fresh prices, then packs and uploads a new snapshot and puts the new lock in its PR. If that PR is closed, its snapshot stays in the bucket unused (a few tens of MB; R2's free tier is 10 GB). If the upload fails (R2 down, token expired), the run fails and opens no PR, on purpose: a PR whose lock names a missing snapshot would fail the answer key check. Rerun it from the Actions tab.

One-time setup:

1. Turn on R2 in the Cloudflare dashboard (R2 Object Storage), then create the bucket: `npx wrangler r2 bucket create stockpile-data`.
2. Pin the first snapshot from a full `data/raw/`: `make snapshot`, then commit `data/prices.lock.json`.
3. Create a Cloudflare API token with "Workers R2 Storage: Edit" on this account, and add it to the GitHub repo as the Actions secret `CLOUDFLARE_API_TOKEN`, with the account ID as `CLOUDFLARE_ACCOUNT_ID`.

To use another bucket, run `python3 scripts/prices_snapshot.py pack --bucket NAME` once. The lock remembers it.

## Dev build

`make` also writes `dist/dev.html`: the game built from the same `src/index.html` and data, plus a panel from `src/dev.js` pasted in at the `/*__DEV__*/` marker. Because it is built from the same source, it always matches what's on main. `dist/index.html` never contains it.

Run `make dev` to rebuild the page, serve `dist/` on 127.0.0.1 (port 8765; change it with `make dev PORT=9000`) and open `dev.html` in your browser. Ctrl-C stops the server. It rebuilds only the page; after a data change, run `make` first.

The panel is docked on the right on wide screens. On narrow screens it is a DEV tab. Press `` ` `` to show or hide it. It can:

- **Go to** the intro, any round or the results screen.
- **Round:** stop the clock, end the round now ("Time's up"), or play the 3 best (or all) remaining answers.
- **Money:** set your money to any amount, or to $1 to test going broke.
- **Day:** play as another date to get that day's 5 categories (or open `dev.html?day=2026-01-02`).
- **Answers:** every answer for the current round, best to worst, with ticker, aliases, return, leverage and payout, plus the names with no prices and the no-stock brands. Click one to play it through the real name matcher.

Dev runs never save scores.

## Daily set

There are 108 categories. Each date plays 5 of them, looked up in the frozen schedule `config/schedule.json` by the player's local calendar date. The public page asks the Worker for that date's rounds (`/api/day/<date>`), which it hands out only once the date has started somewhere; dev.html and artifact.html carry the schedule and look it up themselves. Either way it's the player's local calendar date (`YYYY-MM-DD`), so everyone playing on the same date gets the same 5, and replaying that day gives the same 5.

`scripts/schedule.py` writes the schedule ahead, 90 days past today, and **never changes a day already in it**: adding a category only affects days appended later. The pick is a rotation: walking forward a day at a time, it never picks a category played in the previous 7 days (14 days from 2026-12-18) and draws the rest weighted by how long each has been idle, so every category comes round regularly. From 2026-12-18 a day also takes at most one category from each `group` in `config/categories.json`: `hard` (niche categories such as Landlords or Tickers that spell words), `food` (food categories that share most of their answers), `apps`, `screen` and `sports`. The page used to compute this rotation live; the script reproduces its arithmetic exactly, so the days frozen on 2026-12-20 are the days players had already seen. Daily returns are always over the last 12 months. The date shows on the start and result screens.

- `make schedule` (`schedule.py extend`) appends days. The monthly refresh runs it, so the schedule stays about 60 to 90 days ahead.
- `schedule.py check`, in CI on every PR, fails if a day in the base branch's schedule changed, if fewer than 30 days are left, or if a day from the day after tomorrow on names a category that no longer exists.
- Removing or renaming a category: run `python3 scripts/schedule.py repair`. On days from the day after tomorrow on, it swaps the missing id for another category (a seeded pick, at most one per group), and the check accepts exactly those swaps. Today and tomorrow aren't touched; if they name a missing category, the page fills that slot with a seeded pick.
- A date past the end of the schedule (only if it isn't extended for a month) gets a seeded draw of 5, one per group, so the page never breaks.

## Vault

The Vault plays the 5 most recent full calendar years one at a time, or all 5 together ("5 years"). The player picks one on the start screen, and each run draws 5 categories at random (a fresh random seed every run) from those with at least 8 priced answers in that period, at most one per `group`. Vault runs compare against simulated players on the same 5 categories, never save scores, and share as "I turned $10,000 into … in the Stockpile Vault (2023)". Prices are downloaded from 2020-01-01 and a full-year return needs a close before the year starts, so 2021 is the oldest year possible without fetching older prices.

## Refresh

A refresh comes back to the screen the tab was on: the start screen (Daily or Vault, with its year; once today's Daily is played its button reads "View results"), a round (the clock keeps running while the page reloads), a round recap or a result. The current screen and run are kept in `sessionStorage` (`hr_here`: this tab only, never sent). Opening the game afresh still starts at the Daily, or today's Daily result once it's played. See `here()` and `resume()` in `src/index.html`.

## How scoring works

- **Return:** the adjusted close on the period's last trading day divided by the adjusted close just before it starts, minus 1. Splits and dividends are included. A stock that started trading partway through (an IPO, spin-off or relisting) counts from the close of its first trading day, and the page says so ("since Jun 12, 2026"). A stock counts only if it was still trading at the end of the period: now for the Daily, December 31 for a Vault year (user decision 2026-12-21). Stocks listed abroad are converted to US dollars first (see [Stocks listed abroad](#stocks-listed-abroad)).
- **Leverage:** average daily dollar volume in the period (for a stock listed abroad, its home exchange's volume in dollars), ranked across every distinct ticker in the game (a ticker listed in several categories counts once): top 25% get 1x, the next 35% get 2x and the bottom 40% get 3x. This stands in for how famous a stock is until there are real answer counts, which would allow Krillion-style rarity scoring.
- **Payout per name:** `$2,500 × return × leverage`, rounded to the dollar, with a floor of −$2,500. Return and leverage belong to the ticker, so they're the same in every category that lists it.
- **Going broke:** your money can't go below $0. A loss larger than what you have left takes only what is left, and hitting $0 ends the run and goes straight to the results. Simulated players follow the same rule.
- **Stretch answers:** a company marked `stretch` is a looser fit for its category. It scores exactly like any other answer; the answer list just labels it "stretch".
- **No-stock brands:** typing a brand on the round's `no_stock` list (brands with no stock in the game, mostly private companies) says why it has no stock ("Skechers was a stock until 2025, when 3G Capital took it private") and records nothing, which is different from a name that isn't on the list. A guess that is exactly a no-stock brand from any other round (and no company's name anywhere) gets the same message, so Nordstrom needn't be listed in every round it could be typed in. In a year the brand still had a stock, the message adds "Only stocks that still trade today count". The end-of-round screen lists the reasons again. A brand the page has no reason for (the published rounds are newer than the page) falls back to "X isn't a stock in the game, so it can't count". The reasons live in `config/no_stock_notes.json`.
- **Examples in the prompt:** a name the category's rule gives as an example ("like CAKE or LUV") can't score. Typing it, or a typo of it, says "LUV is the example, so it can't count. Name another one" and records nothing. List every such name in the category's `examples` in `config/categories.json`; the build takes them out of the answers, so the answer list and the simulated players leave them out too, and the validator fails a rule that gives an example without one. The whole company is out (Southwest too, for LUV), except in letter rounds, where only that brand is: Cheetos doesn't count in "Starts with C", Cap'n Crunch still does.
- **Missing prices:** a company that wasn't trading at the end of a period (for example, it went public later) is left out of that period. The page still recognises its name and says why it can't count, such as "wasn't public yet in 2023", and records nothing. For a company marked `relisted` it says only that there are no prices for that period, since the first trading day isn't when it went public. A company with no prices for any period is dropped at build time.
- **Letter rounds:** in a letter category ("Starts with C"), what you type has to start with the letter, so a ticker like PEP can't score there; a brand counts for the company that owns it (Cheetos for PepsiCo). There are 7: C, A, S, B, T, M and P, the letters with the most companies. Their answer lists are much longer than other rounds' (about 100 to 200).
- **Name matching:** ticker, display name or alias, ignoring case, punctuation and "the". It also accepts a unique 4+ letter prefix, 1 to 2 typos on longer names (two neighbouring letters swapped, "ceasars", count as one), and a name followed by extra words ("diet coke", "coors light"), except a single word that starts many companies' names ("american", "first"). No-stock brands also match a unique 4+ letter start or their last word ("kaiser", "yankees"). Matching only looks at the current round's companies and no-stock brands, with two guards:
  - A guess that is exactly the name, alias or ticker of another company, or a no-stock brand, anywhere in the pool is a miss, never a near match ("apple" is Apple, so it doesn't count as Applebee's). The one exception is when the near match is the same company (same ticker).
  - A typo match doesn't score straight away. It asks "Did you mean …?", and the player confirms with Enter on the empty box or a tap on the name. Typing anything else drops the question.

  `tests/play.cjs` types every name, alias and ticker in the pool into every category (through `devMatch` in `dist/dev.html`) and fails if one scores, or is offered, as a different company.

## Player comparison

On the public site, and in an artifact until 20 real scores exist for a day's set, period and stake, players are compared with 2,000 simulated players who name 1 to 4 mostly famous companies per round, and the page says so. The end screen leads with "Beat X% of … today" ("… on this set" in the Vault), and the share text says "Beat X% of players" (or "simulated players"). The simulated crowd plays the run's 5 categories; daily it is seeded by date and period, so a replay gets the same percentage, and in the Vault by the run's seed. When it runs as a Claude artifact (publish `dist/artifact.html`, which carries the whole key, since an artifact can't reach our Worker), each player's best score is saved through the artifact database (`scores/<user id>`, field `best_<date>_<period>_s<stake>`), and the comparison switches to real players at 20. Only the artifact build mentions real players; the public site always says the comparison is with simulated players. On claude.ai only people with edit access can save scores, so a public launch needs its own small backend for scores.

## Usage dashboard

`make dashboard` pulls the last 90 days of game events (Analytics Engine
dataset `stockpile_events`, see worker/README.md) and daily site traffic from
Cloudflare, writes `reports/analytics/dashboard.html` and opens it. It shows
players per day, games, finishes and shares, returning players, guess
outcomes, top misses (alias candidates), categories, a players table and the
full guess log; click a player to filter the page to them.

`make misses` writes `reports/analytics/misses-<date>.md`: the last 7 days'
misses grouped by round and typed text, most players first, each with an idea
for a fix (add a company that's already in another round, an alias for a
close name, or "new?"), plus "Did you mean" offers players didn't take.
Nothing is changed automatically: a person picks the fixes. The report holds
what players typed, so it stays git-ignored; the repo is public, so a fix's
PR names only what it adds, never the report. Options:
`make misses ARGS="--days 30"`.

### Weekly report

`scripts/analytics/weekly.sh` runs `misses.py` and `dashboard.py --no-open`
and posts a macOS notification. A LaunchAgent on the maintainer's Mac runs it
from the main checkout every Sunday at 9:07, logging to
`reports/analytics/weekly.log`:

```sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/app.stockpilegame.weekly.plist  # turn on
launchctl kickstart gui/$(id -u)/app.stockpilegame.weekly                             # run now
launchctl bootout gui/$(id -u)/app.stockpilegame.weekly                               # turn off
```

The plist runs `/bin/sh <checkout>/scripts/analytics/weekly.sh` with
`StartCalendarInterval` Weekday 0, Hour 9, Minute 7. It needs the credentials
in `~/.config/stockpile/cf.env`, which stay on that machine.

It needs `CF_ACCOUNT_ID` and `CF_API_TOKEN` (Account Analytics: Read; Zone
Analytics: Read adds traffic) in the environment or in
`~/.config/stockpile/cf.env`. The output holds player IDs and typed guesses,
so `reports/analytics/` is git-ignored: keep it on your machine and don't
publish it. Options: `make dashboard ARGS="--days 30 --no-open"`.

### Weekly email

The same Sunday job then runs `scripts/analytics/weekly_email.py`, which emails
the maintainer the last 7 full days against the 7 before: players, games,
finishes, shares, hardest rounds and top misses. It has typed guesses but no
player IDs; unlike the dashboard, those guesses leave the Mac for your inbox.
It goes through Cloudflare Email Sending, which is free to a verified
address. The Mac has to be on; a job missed while it sleeps runs when it wakes.

Set up once:

1. Cloudflare dashboard, Email Service: onboard `stockpilegame.app` under Email
   Sending (it adds DNS records on `cf-bounce` and `_dmarc`), and add your address
   as a destination address, then click the link Cloudflare emails you.
2. Create an API token with Email Sending: Edit. The `CF_API_TOKEN` in `cf.env` also
   needs R2 edit on the `stockpile-data` bucket, to read and set the unsubscribe switch.
3. Put both in `~/.config/stockpile/report.env` (chmod 600), never in the repo:
   `REPORT_TO=<your address>` and `CF_EMAIL_TOKEN=<token>`.
4. Deploy the Worker (`worker/README.md`), so the unsubscribe link works.
5. `make weekly-email` sends one now; `ARGS=--preview` only writes it to a file.

**Unsubscribe:** use the link in any email, your mail app's own Unsubscribe
button, or `make weekly-email ARGS=--off`. `ARGS=--on` starts it again. The
switch is the R2 object `report/unsubscribed`; if the script can't check it,
it doesn't send. The local reports still run.

## Stocks listed abroad

Most of the pool trades on US exchanges. About 100 well-known companies that don't (Nestlé, LVMH, Samsung, Nintendo, Hyundai, Inditex (Zara)) use their home listing, written as Yahoo spells it: `NESN.SW`, `MC.PA`, `005930.KS`, `7974.T`. Their US over-the-counter tickers (NSRGY and the like) trade a tenth as much or less, so ranked by dollar volume nearly all of them would be 3x, Nestlé included. A company whose only listing is a US over-the-counter ticker (Luckin Coffee, LKNCY) uses that.

- **Prices:** `fetch_prices.py` reads each file's currency and downloads that currency's daily rate to US dollars (`CHFUSD=X`, `JPYUSD=X`, ...) into `data/raw/`. London prices are in pence (`GBp`) and are scaled to pounds. The rate files go into the price snapshot with the tickers.
- **Conversion:** `build_data.py` dates each bar in the exchange's time zone and multiplies the close and adjusted close by that day's rate (the last one before it when currency markets were shut). Returns are what a US investor would have made: the stock's move times the currency's.
- **Dividends:** for these stocks the build works out the adjusted close itself from the close and Yahoo's dividend events, because Yahoo's own adjusted close leaves dividends out for some foreign listings (Reckitt, `RKT.L`, in 2026: −14.5% instead of −7.5%).
- **Leverage:** the home exchange's dollar volume, ranked with everyone else. Big names land where you'd expect (Nestlé, Samsung, Nintendo 1x; LVMH, Adidas, BMW 2x), but volume isn't fame: Heineken, H&M and Burberry trade lightly at home and pay 3x.
- **Where they're answers:** a parent joins a category when one of its brands fits it ("Purina (Nestlé)" in Pets). In Made in Europe, Big in China, Made in Canada and Big in Latin America any brand the parent owns counts.
- **Checks:** `validate_categories.py` fails a stock priced abroad whose rate file is missing or stale. To compare a conversion, check the stock's return against its US over-the-counter ticker over the same period; within a few percent is normal.

## Known limits

- Companies come from a hand-picked list of current listings: US exchanges, plus about 100 big companies listed only abroad. Delisted names (Skechers, Foot Locker, Walgreens) aren't in it.
- Returns of stocks listed abroad use each exchange's own last close, so on a period's last day a Tokyo close comes about 14 hours before New York's. Their returns can differ by a few percent from their US over-the-counter tickers'.
- Prices come from Yahoo Finance's unofficial chart endpoint, which may change without notice. The monthly refresh stops if more than 25 tickers fail to download.
