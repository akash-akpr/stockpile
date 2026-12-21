<h1 align="center">STOCKPILE</h1>

<p align="center">
  <b>5 rounds. 30 seconds each. Name stocks fast, get paid in real returns.</b>
</p>

<p align="center">
  <a href="https://stockpilegame.app"><b>▶ Play now at stockpilegame.app</b></a>
</p>

<p align="center">
  <img src="docs/img/start.png" width="200" alt="Start screen: play the Daily or open the Vault">
  <img src="docs/img/round.png" width="200" alt="A round in progress: each guess draws its price line and payout">
  <img src="docs/img/board.png" width="200" alt="End of a round: every answer ranked best to worst">
  <img src="docs/img/results.png" width="200" alt="Results: final money, where you landed and money by round">
</p>

---

**Stockpile** is a daily trivia game where your answers are investments. Each round names a category, like *Things that fly* or *Retail stores*, and gives you 30 seconds to type every company you can think of. Each name puts $2,500 of your $10,000 into that stock, and you get its **real return**.

- **Brands count.** Type *Chili's*, *Brinker* or *EAT*. *Cheetos* is PepsiCo.
- **Deep cuts pay.** Lesser-known stocks carry **2x or 3x leverage**. Big wins, bigger risks. A name can lose at most $2,500, and if you hit $0 your run is over.
- **Watch it land.** Each guess draws the stock's price line before its payout shows up.
- **Daily:** everyone gets the same 5 categories, picked from more than 100, with returns over the last 12 months. New set every day.
- **Vault:** pick a past year (or the last 5 years) and get 5 random categories, new every run. How would you have done in 2022?
- **Brag about it.** The end screen shows your total, where you landed against a crowd of simulated players, every answer ranked and a one-line result to share.

No sign-up, no ads, no app. One HTML page.

## Under the hood

Prices are adjusted daily closes (splits and dividends included), refreshed every month. The whole game is a single HTML file built by a few dependency-free Python scripts; each day's puzzle comes from a small Cloudflare Worker, so the page never carries the answers:

```sh
make prices-pull  # fetch the pinned price snapshot (or `make prices` to download from Yahoo)
make          # build the answer key and dist/index.html
make dev      # serve it locally with a dev panel
```

Scoring rules, name matching, the daily rotation, hosting and the monthly refresh are all in the **[development guide](docs/development.md)**.
