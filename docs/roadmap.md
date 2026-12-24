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

### Save every finished run on Cloudflare

First step of "Your stats page", worth doing well ahead of it.

- **Decided (user, 2026-12-24):** a player's history lives on Cloudflare and
  the page fetches it. Runs are not saved in the browser. We add a database
  for this.
- **Why:** the stats page needs a complete, lasting record of each player's
  runs.
- **Evidence** (checked 2026-12-24): the usage events already hold most of it.
  Since 2026-12-21 (UTC) they carry a player ID, each guess's ticker, each
  round's result and each final total. But they are a log, not a database:
  some rows are sampled out (729 of about 799 guesses stored) and rows expire
  after about three months. A best run from spring would be gone by summer.
- **Scope:**
  - A Cloudflare D1 database (SQL) behind our existing Worker, one row per
    finished run: player ID, game ID, mode, date, period, categories, total,
    round it went broke in, and each pick's ticker, return, leverage and
    payout as played.
  - The page sends the whole run once, at the finish, to our own origin. The
    Worker checks its shape and size and ignores a repeat of the same game ID.
    One Daily per player per date counts. Live site only; a failed send never
    affects the game.
  - Fill in the runs since 2026-12-21 once from the usage events and the
    published day files, before the oldest rows expire around March 2027.
    Sampled-out guesses leave gaps: keep the total, mark the picks incomplete.
  - Keep the usage events as they are, for the dashboard and miss report.
- **Effort:** medium. **Who:** builder (database, Worker, page), tester,
  reviewer (privacy and abuse).
- **Measure:** tester finishes a Daily and a Vault run against a local Worker
  and finds exactly two rows that match the result screens; a repeated send
  adds none; a malformed one is refused; the game plays on with the Worker
  down.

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
  and result screens), in this order:
  1. **Best runs** (first: user decision 2026-12-24): best Daily total, and
     best Vault total for each year, each with its date. Never add or average
     Daily and Vault together: they play different returns and categories.
  2. **Best answers:** your top 5 picks by payout, each with company, return,
     date and period. Then your one worst pick.
  3. **Habit:** games played, days played, current and longest Daily streak.
  4. **Recent runs:** the last 10, with mode, period and total.
- **Can wait:** categories you're strongest and weakest in, averages and a
  score spread, a streak calendar, a shareable stats card, and moving
  history to another device.
- **Data:** a new Worker endpoint returns the runs for one player ID, and the
  page works out the figures. The ID goes in the request body, never in a URL
  or a share link, because anyone who has it can read that player's history.
  If the fetch fails, the screen says so and the game still works.
- **Rules:** needs a third same-origin exception in CLAUDE.md, made in the PR
  that builds it. "Beat X%" on the public site is against simulated players,
  so the first version leaves it out. Past returns only, nothing that reads as
  advice.
- **Decided (user, 2026-12-24):** stats are per browser for now, with no
  login. The history is on Cloudflare, looked up by the random player ID the
  browser already keeps (`hr_uid`). Clearing the browser or changing device
  starts a new, empty history, and the screen says so. Accounts are the
  follow-up ("Accounts, so stats follow the player").
- **Effort:** medium, on top of the saved runs. **Who:** builder (endpoint,
  page), designer (layout and copy), tester, reviewer.
- **Measure:** tester checks every figure against a set of played runs,
  including the empty state (a first-time player), a failed fetch and a phone
  screen; an unknown ID returns nothing. A new `stats` event shows what share
  of players open it, and the usage dashboard shows whether they come back
  more over 7 days.
- **Depends on:** "Save every finished run on Cloudflare". Easier after the
  module split.
- **Open decision (user):** shareable stats? Recommendation: not in the first
  version. Share links carry only numbers and period ids, so a card naming
  companies would need a rule change.

### Accounts, so stats follow the player

Follow-up to "Your stats page" (user, 2026-12-24). Not needed for its first
version.

- **Why:** without a login, a player's history is lost to them when they clear
  the browser or change device.
- **Evidence:** the player ID lives only in one browser's localStorage.
- **Scope:** optional sign-in; the game stays playable without it. Signing in
  attaches this browser's player ID, and the runs already saved under it, to
  the account. Players can sign out and delete their account and its runs.
- **Needs first:** a choice of sign-in method (email link, or Google / Apple),
  a privacy notice, since we would hold personal details for the first time,
  and a change to CLAUDE.md's no-account, no-cookie rules.
- **Effort:** large. **Who:** builder, designer, tester, reviewer (security
  and privacy).
- **Measure:** a player signs in on a second device and sees the same runs;
  one player can't read another's; deleting an account removes its runs.
- **Depends on:** "Save every finished run on Cloudflare" and "Your stats
  page". Worth starting once the `stats` event shows players open the page.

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
  as R2 is not a database; the one for player runs is separate), or more agents. The agent setup already has more
  process than the code has automated checks. CI now runs on every PR, so look
  at slimming the merge gates.
- Obfuscating answer data. It deters nobody who opens dev tools and adds build
  complexity.
