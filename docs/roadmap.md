# Roadmap

What Stockpile should do next. Each item lists why it matters, the
evidence, rough effort, who does it, and how we'll measure it.

Status: **Now** = small, do first (none left). **Next** = after Now. **Then** = before
any new features. **Later** = agreed but not started. **In review** = PR
open. **Done** = merged.

Updated 2026-12-17 after an external code review. The review's main point:
the game is well made, but the release process around it is fragile. Fix
pipeline safety and scoring honesty first, then split up the game file.
Items marked *(checked)* were confirmed in the code on 2026-12-17.

## In review: pipeline safety and honest copy (PR #24)

All five "Now" items from the 2026-12-17 review, in one PR.

- **Build fails when the answer key shrinks.** `build_data.py` writes
  nothing and exits 1 if answers fall below 95% of the committed key (or to
  0), and lists the categories that lost answers. `--allow-shrink` writes
  anyway; `--check OLD NEW` runs the guard alone. Also fixed: letter
  categories picked alias spellings in random order (`letters.py` looped
  over a set), so two rebuilds never matched. Rebuilds are now byte for byte.
- **Tests on every PR and before every deploy.** New `checks.yml` runs on
  every PR and push to main: shrink guard against the base branch,
  `validate_categories.py --no-prices` (new: the config checks that don't
  need prices), a `dist/` up-to-date check, and `tests/play.cjs`.
  `pages.yml` runs it first and doesn't deploy on a failure.
  **Still to do (user):** make the `checks` job a required check on `main`
  (Settings > Branches).
- **Stale link in the going-broke test.** `tests/play.cjs` reads `GAME_URL`
  from the page (now a global next to `DATA`).
- **No "real players" promise on the public site.** The sentence shows only
  in the Claude artifact build, where scores are saved. The play test
  checks the public page never mentions real players.
- **Agent docs and balance script.** `tester.md` has the $2,500 stake and
  one-line share text. The reviewer runs on Opus in `pr-agents.yml`, as
  `reviewer.md` and CLAUDE.md say. `balance.py` reads START, STAKE and the
  crowd weights from `src/index.html`, samples daily sets (52 MB peak, about
  20 s, was ~11.6 GB) and skips renamed categories with a warning.

## Next: fair days and fair scoring

### Freeze the daily schedule *(In review)*

- **Why:** the daily set is computed from the category pool, so adding a
  category reshuffles every day, including today. In the review's test,
  all of the next 60 days changed. Players before and after a merge get
  different sets for the same day.
- **Scope:** generate the schedule ahead (for example 90 days) into a
  committed file. New categories are only ever appended to future days,
  and past and current days never change. The page and `tests/play.cjs`
  both read that file, so the test checks the schedule instead of
  repeating its logic.
- **Effort:** medium. **Who:** builder, market-data.
- **Measure:** adding a category leaves today and all already-scheduled
  days unchanged (a test checks this).
- **Built:** `scripts/schedule.py` writes `config/schedule.json` 90 days
  ahead with the page's exact old rotation (all 110 days from 2026-12-01
  match what players saw). The page and `tests/play.cjs` read it from the
  data. `schedule.py check` in CI fails if a scheduled day changes, under
  30 days are left, or a future day names a removed category (`repair`
  swaps those). The monthly refresh extends it.
- **Related:** "Keep the answer key out of the page" (the frozen schedule
  is also what lets a server hand out one day at a time).

### Keep the answer key out of the page *(Level (b): built, PRs #39, #41 and #47; the public repo still exposes the key)*

- **Why:** `build_page.py` inlines all of `data/prompts.json` into the
  page: every one of the 108 categories, every accepted company with its
  ticker, aliases, and return and leverage per period. The daily set is
  computed in the browser from the date. So "View page source" shows
  today's categories, the best companies in each, and every future day's
  set too. Anyone can type only the winners.
- **Evidence:** user reaction on hearing it, 2026-12-18 ("holy moly that's
  bad"). Confirmed in the build: the whole key ships at 1.3 MB of data
  (322 KB compressed). The share link `/r/<mode>/<period>/<day>/<total>/<beat>/<rounds>`
  is also forgeable by design: the Worker draws a card from whatever
  numbers are in the URL, so a "Beat 99%" card needs no cheating at all,
  only a typed URL. Hiding the answers would not fix that.
- **Severity (honest read):** real, but not urgent today.
  - Today nothing is at stake. There is no leaderboard, no account and no
    prize, and "Beat X%" compares against 2,000 simulated players. A cheater
    fools only themselves, and a faked score in a group chat is a joke, not
    a harm.
  - What does hurt now is the spoiler: curious players can read ahead and
    ruin the daily for themselves or friends. That is a small fun cost, and
    the people who go looking are few.
  - It becomes serious the day a real ranking, a streak board or a prize
    exists. Then it blocks launch. So it gates "Real rankings with a small
    score service" and should be settled before any competitive promotion,
    not before everything else.
  - Browser-held answers can never be fully hidden in a one-file game. The
    game must show you the answer after you guess, so the honest goal is
    "you can't see answers you haven't earned and can't browse other days",
    not "unreadable".
- **Scope (levels of fix; pick one, they build on each other):**
  - **(a) Obfuscate the inlined data.** Encode or compress the key in the
    page. Cheap (small) and keeps the one-file rule. Stops only someone
    reading page source; anyone with dev tools reads the decoded object in
    seconds. **Recommendation: skip it.** It looks like a fix and isn't, and
    it makes the build and tester harder to read.
  - **(b) Worker serves only today's answers.** The page carries category
    names and the matching names for lookup only if needed, and fetches the
    day's key from our own Worker (same origin, `/api/day/<date>`) at start.
    The Worker refuses other days (future days never leave the server) and
    Vault rounds fetch one category-and-period at a time. Stops look-ahead
    and browsing the whole pool. Today's answers still reach the browser, so
    a player who opens dev tools can read them. That is fine while nothing is
    at stake. Medium effort. The daily files can be written by the daily
    pipeline into R2 (one object per day) so the Worker only reads and
    serves; no new compute. Needs the frozen schedule, because the server
    has to know what "today" is, not the browser's clock.
  - **(c) Worker checks every guess and scores it.** The browser sends the
    guess (category id, text); the Worker matches it and returns the
    result (company, return, payout) and never ships a key. Real protection,
    and what a real leaderboard needs anyway (it can also reject a
    replayed day and sign the final score, which makes shared "Beat X%"
    verifiable). Cost: a network round trip per guess (30 seconds a round
    with typing means latency matters; show the result optimistically or
    keep it under about 150 ms), a failure mode (offline or Worker down
    means no play), and the end of the single-file offline game. Large
    effort. Matching code moves from the page to the Worker, which makes the
    "split the game file into modules" item a prerequisite in practice.
- **Decided (user, 2026-12-20):** level (b). The page may fetch today's
  puzzle from our own Worker (a second same-origin exception to the
  one-file rule), and data goes live automatically when every check passes.
  Store: R2.
- **Built, server half:** `scripts/build_keys.py` writes one file per
  scheduled day and, per Vault period, an index plus one file per category.
  The daily workflow uploads them to R2 (`scripts/publish_keys.py`; a day
  file is never overwritten once its day has started anywhere). The Worker
  serves `/api/day/<date>` only once the date has started somewhere (UTC+14)
  and deals `/api/vault/<period>` itself with a fresh seed (same rule as the
  page's `vaultSet`; 1,800 deals compared, 0 differ).
- **Built, page half:** `dist/index.html` inlines no answers, schedule or
  names (166 KB, 87 KB compressed, was 1.4 MB / 322 KB). It fetches each
  run's rounds, keeps only hashes of the pool's names for the cross-pool
  check (built by a Python twin of the page's norm/keys/hash; the play test
  compares all 14,300 against the full key), and if the Worker can't be
  reached shows "Couldn't load today's set. Check your connection and try
  again." (assumed; no old key shipped as a fallback). `dist/dev.html` and
  the new `dist/artifact.html` (for Claude artifacts) inline the full key.
  CLAUDE.md names the fetch as the second same-origin exception.
- **Limit found in review (PR #39):** the GitHub repo is public, and
  `data/prompts.json`, `config/schedule.json` and `config/categories.json`
  hold every answer and every scheduled day. So (b) keeps answers out of
  the page and the Worker, not out of reach. Closing that needs the repo
  private (GitHub Pages then needs a paid plan, or the page moves to
  Cloudflare). Decision for the user. Repeated `/api/vault/` calls can also
  collect a period's whole pool; accepted (past years, nothing at stake).
- **Recommended path:** do (b) as part of the hosted price store work, since
  that pipeline already writes a daily artifact and the Worker already runs
  on our domain. Do (c) only if and when real rankings are wanted, and fold
  it into "Real rankings with a small score service". Until then, keep the
  public copy honest (no "verified" or "leaderboard" words, no prizes) and
  treat "Beat X%" as for fun.
- **Open decisions (user):**
  1. Is (b) worth the exception to the one-file rule? The page would make
     one same-origin request to our own Worker at start (still no third
     party, but CLAUDE.md allows only `/api/event` today, so the rule needs
     a second exception). If not, accept the spoiler risk and keep (a) off.
  2. Offline and failure behaviour: if the Worker is down, show "can't load
     today's puzzle, try again" (simple) or fall back to a bundled copy of
     yesterday's set (keeps playing but ships an old key, a leak by design)?
  3. Do we intend a real leaderboard at all in the next six months? If
     yes, plan (c) now and skip (b) as a stepping stone; if no, (b) is the
     right stopping point.
  4. Should future days stay secret (a "come back tomorrow" feature) or is
     a public schedule fine? Secret needs (b) at minimum.
  5. Faked share links: accept (it is just a link), or have the Worker sign
     a result (needs (c)) and show an unsigned card as "unverified"?
- **Effort:** small for (a) (not recommended), medium for (b), large for
  (c). **Who:** builder (page loader, Worker endpoints, key-file build),
  market-data (the pipeline writes one key file per day), game-balance
  (re-run the spread check against what the page now fetches), reviewer
  (what the page and Worker expose; CLAUDE.md rule change).
- **Measure:** (b) tester loads the page and finds no future day's answers
  and no other category's answers in the HTML, the network log or `DATA`;
  a request for tomorrow's key returns an error; the play test still passes
  with the Worker running locally or stubbed; load time stays within 200 ms
  of today on a throttled connection; the share of sessions that fail to
  load the key (a `load_error` event) stays under 0.5%. (c) a random-picks
  bot cannot read answers from the page or network before guessing, and a
  submitted total that does not match recomputed picks is rejected.
- **Related:** "Hosted price store and a daily, automated data pipeline",
  "Freeze the daily schedule", "Honest 'Beat X%' comparison" (decide the
  crowd first; real players need (c)), "Real rankings with a small score
  service", "Share link with a chat preview" (forgeable by design), and
  "Split the game file into modules".

### Name matching: exact match first, then "Did you mean…?" *(In review, PR #27)*

- A guess that exactly names another company, alias, ticker or no-stock
  brand anywhere in the pool is a miss instead of a fuzzy hit, unless the
  near match is the same ticker. Re-measured on 2026-12-17: 1,182
  category-and-guess pairs (535 distinct guesses) used to score a different
  company. That's more than the review's 261, probably from PR #21's looser
  matching. Now 0.
- Typo matches ask "Did you mean …?" and score on Enter or a tap.
- `tests/play.cjs` checks the whole pool every run, rather than a frozen
  list of 261, so new categories are covered too.

### Honest "Beat X%" comparison (scoring change: ask the user first)

- **Why:** guesses are free and the average payout is positive in every
  period and leverage tier. Naming 8 random valid companies per round
  beats 80–100% of the simulated crowd, which names only 1 to 4 mostly
  famous companies. You can also replay after seeing every answer.
- **Scope (options to choose from):**
  - Make the simulated crowd closer to real play (more picks, less fame
    bias).
  - Count only the first play of a day. Mark replays as practice and
    leave them out of the share text.
  - Look at a cost or cap on guesses. This changes the scoring rules, so
    it needs the user's sign-off.
- **Effort:** medium. **Who:** game-balance (measure), product-manager
  (pick an option), builder.
- **Measure:** a random-valid-picks player lands near the middle of the
  crowd, not the top.
- **Related:** "Keep the answer key out of the page" (answers readable in
  the page make a top score trivial, which is the extreme case of this).

### Score stocks that stop trading mid-period correctly

- **Why:** a stock that stops trading partway through a period is scored
  as if it ran to the end. The validator flags these, but the game still
  scores them that way.
- **Scope:** score to the last trading day (or to the deal price for
  buyouts), or leave such companies out of that period.
- **Effort:** small. **Who:** market-data, builder.

### Hosted price store and a daily, automated data pipeline *(Daily publish built, PRs #45 and #47)*

- **Decided (user, 2026-12-20):** data goes live automatically when every
  check passes; code still goes through PRs. Store: R2.
- **Built:** `.github/workflows/daily-publish.yml` runs at 06:30 UTC (and on
  a merge that changes categories, the schedule, the answer key or its build
  scripts). It moves "Last 12 months" to end yesterday, downloads every
  ticker in full, and runs the validator, `make` (with its shrink guard), the
  new `scripts/data_guard.py` (priced answers per category and period against
  main's answer key, impossible returns, schedule runway), the Worker tests
  and the play test. Only if all pass does it upload the day and Vault files
  to R2. It changes nothing in git and never republishes the page, so no
  auto-merged PR was needed. The deploy (`pages.yml`) only uploads puzzle files R2 doesn't have yet,
  because its committed data can be weeks older.
- **Changed from the plan below:** full download, not incremental (about 10
  minutes, and Yahoo's adjusted history is always current), and no daily
  snapshot in R2 (56 MB a day would pass the free 10 GB in six months; each
  published day file is itself the record). The freeze rule now matches the
  Worker: a day locks once it has started anywhere (UTC+14), so the Daily
  is built from prices about two days old.
- **Changed 2026-12-24 (user decision):** one stock can no longer stop the
  publish. Bad stocks are left out, a problem only in past years holds back
  just the Vault files, both are reported in a GitHub issue, and the run is
  retried twice a day.
- **Still open:** an on-time start from our Worker instead of GitHub's late
  scheduler; "prices through <date>" on the page; a fallback price
  source if Yahoo blocks us.

Original proposal:

- **Why:** the live game only changes when a person merges the monthly
  refresh PR. Daily mode is the "Last 12 months" period, so between
  refreshes it doesn't roll: players on the 20th see the 1st's window. A
  daily update makes Daily true to its name and gives people a reason to
  return. It also fixes how history is kept today: ~231 MB in git-ignored
  `data/raw/` on whichever machine builds, so every CI run starts empty.
- **Evidence:** user request, 2026-12-18. `monthly-refresh.yml` (14:00 UTC
  on the 1st) re-downloads every ticker from scratch via
  `scripts/fetch_prices.py` (Yahoo's unofficial chart endpoint), then
  validates, builds, runs `tests/play.cjs` and the balance comparison, and
  opens a PR. Its first scheduled run is 2027-01-01 and hasn't happened yet.
  `build_data.py` turns the raw prices into `data/prompts.json` (1.3 MB,
  committed), which is baked into the self-contained `dist/index.html`
  (1.4 MB).
- **Scope:**
  1. **Price store.** Keep the price history in Cloudflare R2 (we already
     run a Worker on stockpilegame.app). `fetch_prices.py` reads the stored
     history, downloads only new trading days and appends. Gains: no full
     re-download per run, less chance Yahoo blocks us, one source of truth,
     and local dev can pull it instead of fetching 231 MB. Alternative: the
     GitHub Actions cache (free, no new service, but entries expire and
     can't be read from a laptop).
  2. **Daily workflow.** A separate scheduled workflow every weekday after
     the US close: incremental fetch, roll the 12-month period, validate,
     `make`, `tests/play.cjs`, balance guard (including the shrink guard).
     All green: publish with no human merge. Any failure: don't publish,
     open a PR or alert a person. Keep `monthly-refresh.yml`, or fold it
     in, for the January Vault roll.
  3. **Page stays one self-contained HTML file**, rebuilt daily. Serving
     `prompts.json` separately from our own domain is an option only if the
     page grows a lot, because it breaks the one-file rule. (If the user
     picks level (b) in "Keep the answer key out of the page", this step
     changes: the pipeline also writes one answer-key object per day to R2.)
- **Open decisions (user):**
  - **Publishing policy.** Auto-publishing conflicts with CLAUDE.md ("never
    push to main directly", "ask before republishing"). It needs an
    explicit rule change. Suggested: a bot opens a data-only PR and
    auto-merges it when checks pass, and the data-only limit is enforced (the
    PR may touch only `data/prompts.json` and `dist/index.html`).
  - R2 or the Actions cache.
  - Whether the daily score and share text should show "prices through
    <date>", so a score is tied to the data it was played on.
  - Yahoo's endpoint is unofficial and can change or block us without
    notice. Consider a fallback source, and make a failed fetch fail loud
    rather than publish stale or partial data. See also "License and data
    terms" below.
  - Cost: R2's free tier (10 GB, no egress fees) should cover this; the
    store is a few hundred MB.
- **Risks:** a bad day of data going live unseen (hence the guards above and
  no publish on any failure); a daily rebuild changes the Daily answers
  mid-day for players who started before it (rebuild after the close, and
  see "Freeze the daily schedule"); delisted tickers that download "ok"
  with one data point (the validator must stay in the pipeline).
- **Effort:** large. **Who:** builder (workflow, incremental fetch, R2
  access), market-data (fetch and validate rules, fallback source), tester
  (dry run on a branch), reviewer (secrets and permissions).
- **Measure:** the live page's data date is never more than one trading day
  old; the share of daily runs that publish with no human step; failed runs
  alert within the hour; tester confirms a run that fails a guard publishes
  nothing; game-balance reruns the spread check on a few daily snapshots.
- **Related:** "Stop committing dist/; build it in CI from a price
  snapshot" (PR #35 builds the snapshot part, in R2), the monthly refresh, "Usage
  analytics" (same Cloudflare account and Worker), and "Keep the answer key
  out of the page" (same R2 and Worker).

## Then: structure, before more features

### Split the game file into modules, with unit tests

- **Why:** `src/index.html` holds the rules, matching, schedule, simulation
  and UI in one file. Name normalising exists in four places. They agree on
  all 6,285 names today, but only because everyone has been careful. Raw
  data uses positional arrays whose fields change meaning: `it[3]` is a
  map of periods in the raw data but a return once loaded.
- **Scope:** separate modules for rules, matching, schedule, simulation
  and UI, inlined into one file by esbuild so the page stays one
  self-contained file. Rules become pure functions with unit tests. One
  normaliser, shared by the page and the Python scripts (or checked
  against a shared fixture). Named fields instead of positional arrays.
- **Effort:** large. **Who:** builder, tester.
- **Measure:** unit tests run in CI, the play test still passes, and the
  page still rebuilds byte for byte apart from the planned changes.
- **Related:** level (c) of "Keep the answer key out of the page" moves
  matching into the Worker, which is much easier from separate modules.

### Stop committing dist/; build it in CI from a price snapshot *(In review, PR #35)*

- **Why:** a bad download can currently replace good data in a committed
  build. Building in CI from a saved snapshot makes deploys reproducible.
- **Built:**
  - `scripts/prices_snapshot.py` packs `data/raw/` into a byte-for-byte
    reproducible tarball (1,348 tickers, about 57 MB). It's stored in the
    Cloudflare R2 bucket `stockpile-data` with no public access, because
    it's Yahoo's raw prices (see "License and data terms"), and pinned by sha256 in the committed
    `data/prices.lock.json`. `make prices-pull` and `make snapshot` wrap it.
    Checked: a pulled snapshot rebuilds the committed `data/prompts.json`
    byte for byte.
  - `checks.yml` pulls the pinned snapshot, runs the full validator and
    fails if `data/prompts.json` isn't what those prices build.
  - `dist/` is no longer in git. `pages.yml` builds it in the deploy job
    and deploys when `src/`, `data/prompts.json` or `scripts/build_page.py`
    changes. The monthly refresh uploads a new snapshot and commits the lock
    instead of `dist/`.
  - **Set up 2026-12-20:** R2 on, bucket `stockpile-data` created, first
    snapshot `prices-7592c9eb569c` pinned, and the `CLOUDFLARE_API_TOKEN` /
    `CLOUDFLARE_ACCOUNT_ID` secrets added. CI's answer key check runs and
    passes.
  - **Relation to the hosted price store (Next):** this is the R2 store
    half of that item (the user chose R2 on 2026-12-20). Incremental fetch
    and the daily workflow are not built here.
- **Effort:** medium. **Who:** builder, market-data.
- **Depends on:** the build guard and CI items above.

## Later

### Share link with a chat preview, and a pinned Share bar *(In review, PR #32)*

- **Why:** sharing was one plain line behind a button at the very bottom of
  the phone end screen, under the whole ledger. A shared link showed nothing
  of the run.
- **Evidence:** user request, 2026-12-18. The user picked option D (link
  preview) and end-screen layout 2 (sticky share bar) from the share mocks.
- **Scope:**
  - The copied line ends with `stockpilegame.app/r/<mode>/<period>/<day>/<total>/<beat>/<rounds>`:
    numbers and our period ids only, no company names, nothing typed, no ID.
  - The Worker answers `/r/*` with preview tags and a 1200 x 630 card drawn
    with no libraries (`worker/src/share.js`), then sends people to the game.
    Nothing is stored. See `worker/README.md` "Share links".
  - One Share button: the share sheet on touch screens, copy elsewhere. On
    screens under 1000 px it sits in a bar pinned to the bottom, with a small
    card of the total.
  - Deploy the Worker before merging, or shared links open GitHub's 404.
- **Effort:** medium. **Who:** builder, designer (bar and card), reviewer
  (privacy of the link).
- **Measure:** share rate (the `share` event) before and after, and whether
  shared links bring new players (Cloudflare traffic on `/r/`).
- **Later:** show the sharer's score to the friend who opens the link
  ("Beat $14,820"), which turns a share into a challenge.
- **Note:** the link carries plain numbers, so anyone can type a card with
  any score. Fine for fun; see "Keep the answer key out of the page" for
  signing results if that ever matters.

### Usage analytics: page views and pseudonymous game events *(In review)*

- **Why:** we can't see how many people play, finish all five rounds, share
  or come back, or which categories stump players. game-balance has only
  simulated players to work from.
- **Evidence:** user request, 2026-12-17. Nothing on the page reports usage
  today.
- **Scope:**
  - Step 1 (no code): use Cloudflare's dashboard traffic analytics for the
    proxied stockpilegame.app. It's counted from Cloudflare's logs, with no
    script. Don't turn on Cloudflare Web Analytics' injected script.
  - Step 2: a Cloudflare Worker on `stockpilegame.app/api/event` (GitHub
    Pages keeps serving the page) writing to Workers Analytics Engine. The
    page sends `navigator.sendBeacon` events: `start` (day, period),
    `round_end` (category id, answer count, round result), `finish` (total),
    `share`, `again`. No cookies, no IP stored. For returns, send a coarse
    count the page keeps locally (days played in the last 7).
  - Changed 2026-12-20 (user decision): every event now carries a random
    player ID kept in localStorage and a per-game ID, and a `guess` event
    logs each guess as typed (40 characters at most) with its outcome and
    matched ticker, so we can see what each player guesses. See
    `worker/README.md` for columns and queries.
  - Only `location.hostname === 'stockpilegame.app'` sends. dev.html, local
    serving and tests/play.cjs send nothing, and a failed send is ignored.
  - The CLAUDE.md page rule allows exactly this call (changed 2026-12-17).
  - Built in PR #25: `worker/` and the `ev()` hook in `src/index.html`.
    The Worker still has to be deployed (`worker/README.md`).
- **Effort:** small (step 1), medium (step 2: Worker, deploy, page hook).
- **Who:** builder (Worker, page hook), game-balance and product-manager
  (reading the data), reviewer (privacy check).
- **Measure:** a week of live data gives the finish rate, share rate,
  rounds with no answers per category and the 7-day return rate. The play
  test still passes and sends no events.
- **Later use:** the same Worker can host the score service below.

### Trace the stock's chart on each guess

- **Why:** a correct guess now shows a number. Drawing that company's price
  line over the period makes each hit a small reveal: you see the crash, the
  run-up or the slow grind behind the return. That makes the game feel more
  rewarding and easier to remember, and it fits the design rule of one
  well-timed moment.
- **Evidence:** user request, 2026-12-16. The page already draws the
  bankroll curve in SVG, so the drawing approach exists.
- **Scope:**
  - On each accepted guess, draw a small line chart of that stock over the
    round's period, then settle on the return and dollar result.
  - The page carries only each company's return today (`data/prompts.json`).
    It needs a downsampled price path per answer (for example 20 to 40
    points) built by `scripts/build_data.py` from the raw prices. The page
    stays one self-contained file, so check the size it adds (the page is
    already 859 KB, 322 KB compressed).
  - Quick typing must not queue up animations. A new guess finishes or skips
    the one still playing.
  - Under reduced motion, show the finished line with no trace.
  - `docs/design.md` caps motion at about 250 ms, ease-out. A line trace
    probably needs a bit longer (around 400 to 600 ms), so the designer
    should agree on a timing and update the doc.
- **Effort:** medium (data step plus page animation).
- **Who:** market-data and builder (price paths in the build), builder
  (animation), designer (timing, look, review).
- **Depends on:** the module split, ideally.
- **Measure:** tester plays a full game with fast typing and no stuck or
  overlapping animations, and checks reduced motion. The designer passes
  screenshots. The page size increase is reported in the PR.

### Real rankings with a small score service (only if wanted)

- **Why:** the only way "Beat X% of players" can mean real players on the
  public site.
- **Scope:** a small service that recomputes each score from the submitted
  picks (never trusts a submitted total) and counts the first attempt
  only. Needs the frozen schedule and honest comparison first. This adds
  a network call, so it is an exception to the one-file rule and needs the
  user's decision.
- **Effort:** large.
- **Depends on:** level (c) of "Keep the answer key out of the page". With
  answers in the page, a real ranking is meaningless, so do not launch one
  (or any prize or streak board) before that.

### Load answers by day *(Moved)*

- Folded into "Keep the answer key out of the page" under Next (level (b)),
  which adds the evidence and the other fix levels.

### License and data terms

- **Why:** the repo has no license, and Yahoo's terms on redistributing its
  price data haven't been checked. The page ships returns derived from it.
  Storing the full history in our own bucket (see the daily pipeline item)
  makes this check more pressing.
- **Scope:** pick a license for the code. Check whether shipping returns
  (not raw prices) is allowed, and note the answer in docs/development.md.
- **Effort:** small (mostly reading). **Who:** product-manager.

### Small fixes

- `make prices` never refreshes existing files unless `--force` is passed.
  The monthly refresh is fine (CI starts with an empty `data/raw/`), but
  local refreshes go stale. Add a `make prices-refresh` target or refresh
  files older than the newest period. (The incremental fetch in the daily
  pipeline item would cover this.)

## Not doing

- React or another framework, a database for prices (a plain file store
  such as R2, per the daily pipeline item, is not a database), or more
  agents. The agent setup already has more process than the code has
  automated checks. Once CI runs on every PR, look at slimming the merge
  gates.
- Obfuscating the inlined answer data (level (a) in "Keep the answer key
  out of the page"). It deters nobody who opens dev tools and adds build
  complexity.

## Done

### Many more categories, with checked answers (Done, PR #21)

- Pool grown from 15 to 101 categories. The daily set rotates so no
  category repeats within 7 days and is grouped by theme.
  `scripts/validate_categories.py` checks tickers, dead listings and
  price coverage. The category audit widened answer lists and loosened
  name matching (see the name-matching item above for the side effects).

### Stockpile name and custom domain (Done, PRs #20, #22)

- Renamed to Stockpile. Live at stockpilegame.app via GitHub Pages and
  Cloudflare. Monthly price-refresh PR and Pages deploy added in PR #18.
