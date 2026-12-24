# Stockpile

A 5-round stock trivia game built on real returns. See docs/development.md for the
layout, build commands and scoring rules.

## Agent team

Agents live in `.claude/agents/`. Start the main session with
`claude --agent coordinator`; it hands work to:

| Agent | Does | Edits |
| --- | --- | --- |
| product-manager | Roadmap: what to build next, sharing and replay | docs/roadmap.md |
| market-data | Categories, tickers, aliases, periods, prices | config/, data/ |
| game-balance | Fairness and score spread; proposes tuning | scripts/analysis/, reports/balance/ |
| builder | Game page logic and scripts | src/, scripts/ |
| designer | Look and feel, design review against docs/design.md | docs/design.md, CSS and copy in src/ |
| tester | Builds and plays the page headless; PASS / FAIL | tests/ |
| reviewer | Reads a branch diff before merge; APPROVE / CHANGES | nothing |

A change merges to main only after tester PASS and reviewer APPROVE, plus
designer PASS for anything players see. Small changes (copy, a one-line CSS
fix, an alias, docs) only need tester PASS; see coordinator.md.
Every agent is on Sonnet except reviewer and game-balance (Opus), to keep usage
down. Reviewer is the last gate before merge; game-balance does statistics no
test can check, and runs rarely.
Ask the user before republishing the live game or changing scoring rules.
One exception (user decision 2026-12-20): `.github/workflows/daily-publish.yml`
publishes fresh puzzle data (prices, day and Vault files in R2) on its own when
its checks pass. A few bad stocks are left out, and a problem only in past
years holds back just the Vault files (user decision 2026-12-24). It never
changes the page or git; code still goes through PRs.

## Conventions

- `make` rebuilds data/prompts.json and dist/index.html. Never hand-edit those two.
  dist/ isn't in git (CI builds it). The prices behind data/prompts.json are
  pinned in data/prices.lock.json: `make prices-pull` fetches them into
  data/raw/; after downloading new prices, `make snapshot` and commit the lock
  (docs/development.md "Price snapshot").
- The page stays one self-contained HTML file: no external scripts, fonts,
  trackers or third-party requests. Three exceptions, all to our own origin.
  First, puzzle data: the public page (dist/index.html) carries no answers
  (only periods, name hashes and why each no-stock brand has no
  stock: user decision 2026-12-22, they aren't answers)
  and fetches each run's rounds with `fetch` from `/api/day/<date>` and
  `/api/vault/<period>` on our Worker (user decision 2026-12-20; if that
  fails it says so and nothing else happens). dist/dev.html and
  dist/artifact.html inline the whole key and fetch nothing; neither is
  deployed. Second, pseudonymous game events sent
  with `navigator.sendBeacon` to our own `/api/event`, only when
  `location.hostname` is `stockpilegame.app`. Events carry a random player
  ID kept in localStorage (no cookie, no IP, no account) and a per-game ID,
  and `guess` events carry what the player typed, cut to 40 characters
  (decided 2026-12-20). A failed send never affects the game. dev.html, local
  serving and tests/play.cjs send nothing. See worker/README.md "Usage
  events".
  Third, each finished run, sent whole with `navigator.sendBeacon` to our own
  `/api/run` and kept in a Cloudflare D1 database for the player's stats
  (user decision 2026-12-24): player and game IDs, categories, companies
  matched and what they paid, never typed text. Live site only, and a failed
  send never affects the game; tests/play.cjs records these instead of
  sending them. See worker/README.md "Finished runs".
  Share links (`stockpilegame.app/r/...`) are not requests from the page: the
  player sends them. They carry only the result as numbers and our period ids,
  never company names, typed text or an ID; our Worker draws the preview card
  from the link and stores nothing (worker/README.md "Share links").
- Git remote: GitHub repo `origin` (akash-akpr/stockpile). Work on a
  branch and open a PR; never push to main directly. On the shared mount, git may
  need `-c safe.directory='*'`.
- `.github/workflows/pr-agents.yml` runs the tester, designer and reviewer
  agents on a PR only when the `run-agents` label is added (changes are
  already checked locally before the PR). Each posts a verdict comment, and
  its check fails on FAIL / CHANGES. It needs the repo secret
  CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY.
- When you open a PR, add the `run-agents` label (`gh pr create --label
  run-agents`) unless there's a reason not to, and say which in the PR body:
  you already ran tester, reviewer (and designer, if players see it) locally
  and got PASS / APPROVE, or it's a small change that only needs tester PASS
  (copy, one-line CSS, an alias, docs, agent instructions). The label costs
  API usage, so don't spend it twice.
- `.github/workflows/pages.yml` builds dist/index.html and publishes it to GitHub Pages on merge;
  `.github/workflows/monthly-refresh.yml` opens a price-refresh PR on the 1st of each
  month, and `.github/workflows/daily-publish.yml` publishes the puzzle data to R2 every
  day when its checks pass (see docs/development.md "Hosting, daily publish and monthly
  refresh"). Merging a PR that changes src/, data/prompts.json or scripts/build_page.py
  republishes the live game.
- Tests: `tests/play.cjs` plays the whole game headless (about 30 seconds).
  Run it; don't write a new test script each time.
- Don't read data/raw/ (big price files), dist/index.html (generated; read
  src/index.html) or .claude/worktrees/ (copies of the repo).
