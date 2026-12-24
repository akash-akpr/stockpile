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

### More for "Your stats"

- **Why:** the first version is five colour bands: best Daily, best Vault run,
  streak, best answer, worst answer (user picked it from five layouts and asked
  to keep it minimal, 2026-12-24).
- **Evidence:** none yet. Check how many players open it (the `stats` event)
  and whether they come back more before adding to it.
- **Scope, to pick from:** a chart of every Daily against the $10,000 start, a
  list of past games, strongest and weakest categories, a score spread, a
  streak calendar, a shareable stats card (needs a change to the share-link
  rule if it names companies).
- **Effort:** small each. **Who:** builder, designer, tester, reviewer.
- **Measure:** share of players who open it, and 7-day return rate.

### Accounts, so stats follow the player

Follow-up to "Your stats", which is per browser for now (user, 2026-12-24).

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
- **Start when:** the `stats` event shows players open the screen.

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
