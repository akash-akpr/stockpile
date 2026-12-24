# Design guide

How Stockpile should look and feel. The designer agent owns this file.
Every visual change is checked against it.

## What makes a game UI feel made by people

- **Restraint.** NYT Games call their work "an exercise in restraint"; Wordle
  is almost radically minimal. If a screen needs a lot of UI to explain
  itself, rethink the screen, not the styling.
- **One point of view, committed to.** Pick one aesthetic that comes from the
  subject and apply it everywhere through CSS variables. A dominant colour
  with one sharp accent beats an even, timid palette.
- **Type does the heavy lifting.** Pair contrasting faces (a serif or
  condensed display with a monospace for numbers). Use extreme weights (300
  next to 800), not 500 everywhere. Numbers that change get tabular figures.
- **Motion with a job.** One well-timed moment (the bank ticking up, a round
  reveal) beats animation on everything. Animate transform and opacity only,
  ease-out under ~250 ms, and respect reduced motion.
- **Real content.** Real company names, real percentages and the player's own
  picks are the decoration. The share text is one plain line that names no
  companies, so it can't spoil the day's set, and ends with the game's link.

## AI tells to avoid

Two or three of these on one screen make it read as generated:

- Inter, Roboto, Space Grotesk or system-ui as the display face.
- Purple or blue gradients, gradient headline text, glow, glassmorphism.
  (One exception, Akash's call on 2026-12-20: the halo on a 3x pick that
  pays, under Tokens.)
- Rounded cards around everything, all with the same radius and shadow.
- Everything centred and stacked; three equal cards in a row.
- Emoji used as icons or decoration.
- Fade-up on every element, spinners, linear easing, 600 ms transitions.
- Filler copy ("unlock", "empower", "leverage") and Title Case Everywhere.
- Hover-only states, missing focus and active states.

**Today's page hits several:** Inter body plus Space Grotesk display, 18 px
rounded cards on every screen, a hot-pink accent used for both the brand and
warnings, and emoji as round icons. It is clean, but generic.

## Direction: Bold poster (chosen 2026-12-16)

The subject gives us an identity: markets, tickers, the financial pages.

- **Newsprint and tape.** Warm off-white paper, near-black ink, hairline
  rules instead of cards, a condensed serif for headlines, a monospace for
  tickers and dollars. Gains and losses are the only strong colours.
- **Trading floor at night.** Dark ground, amber or phosphor-green
  monospace, a ticker tape that scrolls the player's picks, a split-flap
  style flip for the bank total.
- **Bold poster.** One flat colour per round, huge condensed numerals for the
  bank, black type, no borders at all.

**Chosen (2026-12-16): Bold poster.** Akash picked it from the five mocks in
`docs/mocks/styles.html` because it catches the eye and is the easiest to
build on. It is less on-theme than Newsprint, which stays on branch
`worktree-ui-newsprint` if we go back.

Tokens:

- **Colour:** one flat colour per screen, set through `--c`. Intro and results
  `#ffd23f`, rounds `#ff5a1f`, `#4cc3ff`, `#ff8fc7`, `#b9a6ff`, `#3fd6b6`. Ink
  `#111`. Light mode is ink on colour, dark mode is colour on ink. Ink on every
  colour is at least 6:1.
- **Gain and loss:** no red or green. A gain is plain ink with `+` and ▲; a
  loss is an inverted ink block with `−` and ▼. Your own picks get a 6 px bar
  on the left, a light tint and hidden "Your pick" text.
- **Type:** condensed heavy display (`Avenir Next Condensed` 800, fallbacks
  Arial Narrow, Impact, Roboto Condensed) for the clock, categories, totals and
  headings, uppercase. Helvetica Neue / Arial for body. Tabular figures on
  every number. To do: inline a subset woff2 of an OFL condensed face so it
  looks the same off Apple devices.
- **Scale:** clock 120–210 px, category 46–104 px, result 84–180 px.
- **Shape:** no borders, cards or radius. Buttons are ink blocks or a 5 px
  underline.
- **Motion:** the bank counts up over 300 ms, ease-out, and jumps straight to
  the value under reduced motion. New rows slide in 200 ms.
- **Price line on a guess** (the one longer moment): each accepted guess
  draws that stock's line over the period, wiped in left to right over
  500 ms with the same ease-out, since a line needs longer than ~250 ms to
  read as drawn. The dollar amount and end square then settle in 160 ms, and
  the bank ticks once the amount lands. A new guess jumps any line still
  drawing to its end, so fast typing never queues motion. Under reduced
  motion the line, amount and bank appear finished at once. The line is ink
  only, a dashed hairline marks the starting price, and the y range is at
  least ±10% so a small move looks small. Inline at the right of the row on
  wide screens; on a full-width line under the name at 420 px and below.

- **A 3x pick that pays:** the row gets a 3 px ink frame and a light halo
  (cream in light mode, the round colour in dark mode). As the guess lands
  the halo pulses twice over 1.1 s, then stays faint for the round and on
  your own picks in the results boards. It plays the "triple" chime (three
  rising notes into a chord) instead of the usual win sound. Reduced motion
  shows the faint halo at once. A 3x loss gets nothing extra. Chosen by
  Akash from the mockup on 2026-12-20, knowing glow is on the AI-tells list.

- **Your stats:** opened by a small underlined link under the bank total, on
  the start and result screens only (Akash's choice, 2026-12-24: quieter than a
  button). The sheet is one flat band per record in the round colours: best
  Daily, best Vault run, streak, best answer, worst answer. In dark mode the
  bands are ink with a 3 px rule and text in the band's colour.

## Constraints

- The page is one self-contained HTML file with no third-party requests
  (only our own Worker under `/api/`, see CLAUDE.md). A custom
  font must be inlined as a subset woff2 (keep it under ~60 KB total) or
  replaced with a good system fallback stack.
- Works at 375 px wide and by keyboard, with WCAG AA contrast in light and
  dark mode.
- Red and green carry meaning (gain or loss), so they also need a second cue
  such as a sign, an arrow or a weight.

## Sources

- Anthropic, "Improving frontend design through Skills": https://claude.com/blog/improving-frontend-design-through-skills
- Anti AI-slop ban list (ux-skill wiki): https://github.com/Laith0003/ux-skill/wiki/Anti-AI-slop-ban-list
- Creative Review on NYT Games design: https://www.creativereview.co.uk/new-york-times-games-wordle-crossplay-design-jonathan-knight/
