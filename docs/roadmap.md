# Roadmap

What Stockpile should do next. Only open work is listed: finished items are
removed (git history and [development.md](development.md) keep the record).
Each item lists why it matters, the evidence, rough effort, who does it, and
how we'll measure it.

Status: **Next** = do first. **Then** = before any big new feature. **Later** =
agreed but not started.

Updated 2026-12-24.

## Next

### Make `checks` a required check on `main`

- **Why:** the tests run on every PR, but GitHub will still let a failing PR
  merge, and merging can republish the live game.
- **Evidence:** `main` has no branch protection (GitHub API, 2026-12-24).
- **Scope:** Settings > Branches: protect `main` and require the `checks` job.
- **Effort:** small. **Who:** user.
- **Measure:** a PR with a failing `checks` job can't be merged.

### Start saving run history

First step of "Your stats page", worth doing well ahead of it.

- **Why:** the page needs a complete record of each player's runs, and the
  browser doesn't keep one.
- **Evidence:** the browser keeps only one finished Daily run (`hr_daily`,
  overwritten by the next day's) and the days played in the last 7
  (`hr_days`). Vault runs are never saved.
- **What the Cloudflare logs already hold** (checked 2026-12-24): since
  2026-12-21 (UTC), events carry a player ID, with each guess's ticker, each
  round's result and each final total. The published day files can turn Daily
  tickers back into returns. So past runs are mostly recoverable, but the logs
  don't replace saving: some rows are already sampled out (729 of about 799
  guesses stored), rows expire after about three months, and the page can't
  read them. They use the same browser-held ID, so they don't survive a
  cleared browser either.
- **Scope:**
  - A list in localStorage with one entry per counted run: mode, date played,
    period and its dates, categories, total, whether it went broke, and each
    pick's company name, ticker, return, leverage and payout. Save the numbers
    as played, because the Daily's returns move every day.
  - Count each date's finished Daily run and every finished Vault run. Each
    run is saved once, even after a refresh. Dev runs are not saved.
  - Device only, never sent. No visible change and no rule change.
  - A full or broken store never affects the game. Cap the list, and keep
    personal bests and days played outside the cap.
- **Effort:** small. **Who:** builder, tester, reviewer.
- **Measure:** tester plays a Daily, reopens its result and plays a Vault
  run, and finds exactly two entries that match the result screens; a corrupted entry
  doesn't break the game; no new network requests.
- **Open decisions (user):**
  1. Do this now, ahead of the page? Recommendation: yes.
  2. Also fill in earlier runs from the logs? It needs a new Worker endpoint
     that returns a player's own runs by player ID, and an exception to the
     page's request rule in CLAUDE.md. Recommendation: skip it if saving starts
     soon (13 players and 31 finished games so far); otherwise do it once,
     before the oldest rows expire around March 2027.

### Honest "Beat X%" comparison (scoring change: ask the user first)

- **Why:** guesses are free and the average payout is positive in every
  period and leverage tier, so naming many valid companies beats most of the
  simulated crowd.
- **Evidence:** 2026-12-17 review: 8 random valid companies per round beat
  80 to 100% of the crowd, which names only 1 to 4 mostly famous companies.
- **Scope (options to choose from):**
  - Make the simulated crowd closer to real play (more picks, less fame
    bias).
  - Close the Daily restart gap. A finished Daily can't be replayed, but one
    left before the end can be started again from a new tab, with the answers
    from its finished rounds already seen. Save the run after each round and
    resume it.
  - Put a cost or cap on guesses. This changes the scoring rules, so it needs
    the user's sign-off.
- **Effort:** medium. **Who:** game-balance (measure), product-manager (pick
  an option), builder.
- **Measure:** a random-valid-picks player lands near the middle of the
  crowd, not the top.

### Keep the answer key out of the page

The public page no longer carries answers: it fetches each run's rounds from
our Worker (user decision 2026-12-20). What's left:

- **Why:** the GitHub repo is public and holds every answer and every
  scheduled day, so a curious player can still read ahead and spoil the Daily.
- **Evidence:** repo checked public on 2026-12-24; `data/prompts.json` and
  `config/schedule.json` are committed.
- **Scope:** make the repo private, which means a paid GitHub plan for Pages
  or moving the page to Cloudflare. Or accept it while nothing is at stake.
- **Effort:** small (paid plan) to medium (move the page). **Who:** user
  (decision), builder.
- **Measure:** signed out, the repo and its answer files can't be opened, and
  the game still deploys.
- **Open decision (user):** close the repo or accept? Recommendation: accept
  until real rankings, a streak board or a prize is planned.
- **Also accepted:** repeated `/api/vault/` calls can collect a past year's
  whole pool. Having the Worker score every guess is only needed for "Real
  rankings with a small score service".

### Daily publish: on time, with a fallback price source

- **Why:** GitHub starts scheduled runs hours late, which leaves the Daily on
  older prices. All prices come from one unofficial Yahoo endpoint that can
  change or block us without notice.
- **Evidence:** scheduled runs have started 8 to 9 hours late
  (development.md, "Hosting, daily publish and monthly refresh").
- **Scope:** trigger the workflow on time from our Worker. Add a second price
  source for when Yahoo fails. Data still publishes on its own only when every
  check passes, and one bad stock doesn't stop it (user decisions 2026-12-20
  and 2026-12-24).
- **Effort:** small (on-time start), medium or more (fallback source).
  **Who:** builder, market-data, reviewer (a token that can start workflows).
- **Measure:** runs start within 15 minutes of schedule; tester runs a build
  with Yahoo blocked and it publishes from the fallback or publishes nothing.

## Then: structure, before more features

### Split the game file into modules, with unit tests

- **Why:** `src/index.html` holds the rules, matching, schedule, simulation
  and UI in one file. Name normalising has copies in the page and in the
  Python scripts that agree only by care. Raw data uses positional arrays
  whose fields change meaning.
- **Scope:** separate modules for rules, matching, schedule, simulation and
  UI, inlined by esbuild so the page stays one self-contained file. Rules
  become pure functions with unit tests. One normaliser, shared with the
  Python scripts or checked against a shared fixture. Named fields instead of
  positional arrays.
- **Effort:** large. **Who:** builder, tester.
- **Measure:** unit tests run in CI, the play test still passes, and the page
  still rebuilds byte for byte apart from the planned changes.

## Later

### Your stats page

User request, 2026-12-24: every player can see how they've done, their best
runs and their best answers.

- **Why:** a reason to come back, and a record of the calls you got right
  ("I knew that one would rip"), which is the fun of the game.
- **Evidence:** the user request. The page keeps no history today, and we
  have no data yet on whether players would open it.
- **Scope, first version** (a screen inside the game, opened from the start
  and result screens, labelled "on this device"), in this order:
  1. **Best runs** (first: user decision 2026-12-24): best Daily total, and
     best Vault total for each year, each with its date. Never add or average
     Daily and Vault together: they play different returns and categories.
  2. **Best answers:** your top 5 picks by payout, each with company, return,
     date and period. Then your one worst pick.
  3. **Habit:** games played, days played, current and longest Daily streak.
  4. **Recent runs:** the last 10, with mode, period and total.
- **Can wait:** categories you're strongest and weakest in, averages and a
  score spread, a streak calendar, a shareable stats card, and history across
  devices.
- **Rules:** built from this browser only, so no rule changes. It doesn't
  claim anything about real players: "Beat X%" on the public site is against
  simulated ones, so the first version leaves it out. Past returns only,
  nothing that reads as advice.
- **Limits:** history is lost if the player clears their browser, and doesn't
  follow them to another device or in-app browser. Safari can also delete a
  site's storage after about a week of Safari use without a visit.
- **Effort:** medium, on top of the saved history. **Who:** builder,
  designer (layout and copy), tester, reviewer.
- **Measure:** tester checks every figure against a set of played runs,
  including the empty state (a first-time player) and a phone screen. A new
  `stats` event shows what share of players open it, and the usage dashboard
  shows whether they come back more over 7 days.
- **Depends on:** "Start saving run history". Easier after the module split.
- **Open decisions (user):**
  1. This device only, or across devices? Recommendation: this device only.
     Across devices needs accounts or a server read of player data, and our
     player ID is unauthenticated.
  2. Show streaks, given that the browser can lose them? Recommendation: yes,
     labelled "on this device".
  3. Shareable stats? Recommendation: not in the first version. Share links
     carry only numbers and period ids, so a card naming companies would need
     a rule change.

### Show the sharer's score to the friend who opens the link

- **Why:** turns a share into a challenge ("Beat $14,820").
- **Evidence:** share links already carry the total, but the friend sees it
  only on the preview card, not in the game.
- **Scope:** the Worker passes the mode, date and total on to the page, which
  shows them on the start screen when the friend is playing the same Daily.
  The number can be typed into a URL, so present it as fun, not verified.
- **Effort:** small to medium. **Who:** builder, designer, reviewer.
- **Measure:** `/r/` visitors who start and finish a game, before and after.

### Real rankings with a small score service (only if wanted)

- **Why:** the only way "Beat X% of players" can mean real players on the
  public site.
- **Scope:** the Worker checks each guess and scores it, so the page never
  gets a key, and counts the first attempt only. It could also sign the total,
  so a shared card can't be typed by hand. This adds a network call per guess
  and makes the game depend on the Worker, so it needs the user's decision.
  Until then, no "verified" or "leaderboard" wording and no prizes.
- **Effort:** large. **Who:** builder, reviewer, game-balance.
- **Measure:** a player can't read answers from the page or network before
  guessing, and a made-up total is rejected.
- **Depends on:** "Honest 'Beat X%' comparison", a private repo ("Keep the
  answer key out of the page") and, in practice, the module split.
- **Open decision (user):** do we want a real leaderboard in the next six
  months?

### License and data terms

- **Why:** the repo has no license, and Yahoo's terms on redistributing its
  price data haven't been checked. The page ships returns derived from it, and
  we store the full price history in our own private bucket.
- **Scope:** pick a license for the code. Check whether shipping returns (not
  raw prices) is allowed, and note the answer in docs/development.md.
- **Effort:** small (mostly reading). **Who:** product-manager, user (picks
  the license).
- **Measure:** a LICENSE file is in the repo and development.md states the
  answer on data terms.

### Small fixes

- `make prices` never refreshes existing files unless `--force` is passed, so
  local refreshes go stale (CI starts empty, so it isn't affected). Add a
  `make prices-refresh` target or refresh files older than the newest period.
  **Effort:** small. **Who:** builder. **Measure:** running it on an old
  `data/raw/` brings every file up to date.

## Not doing

- React or another framework, a database for prices (a plain file store such
  as R2 is not a database), or more agents. The agent setup already has more
  process than the code has automated checks. CI now runs on every PR, so look
  at slimming the merge gates.
- Obfuscating answer data. It deters nobody who opens dev tools and adds build
  complexity.
