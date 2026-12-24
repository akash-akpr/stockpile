-- One row per finished run (worker/src/runs.js). rounds is JSON:
--   [[category id, [[ticker, name, return, leverage, dollars, seconds into the round], ...]], ...]
CREATE TABLE runs (
  game      TEXT PRIMARY KEY,           -- the page's random per-game ID
  player    TEXT NOT NULL,              -- the page's random player ID (hr_uid)
  mode      TEXT NOT NULL,              -- d Daily, v Vault
  day       TEXT NOT NULL,              -- date played, in the player's time zone
  per       TEXT NOT NULL,              -- period id (12m, a year, 5y)
  per_start TEXT NOT NULL,              -- the dates the returns cover
  per_end   TEXT NOT NULL,
  bank      INTEGER NOT NULL,           -- final money
  broke     INTEGER NOT NULL,           -- round the money ran out in, 0 if it didn't
  rounds    TEXT NOT NULL,
  partial   INTEGER NOT NULL DEFAULT 0, -- 1: filled in from the usage events with picks missing
  at        INTEGER NOT NULL            -- when it finished, ms since 1970
);
CREATE INDEX runs_player ON runs (player, at);
-- One Daily per player per date: the first one saved counts.
CREATE UNIQUE INDEX runs_daily ON runs (player, day) WHERE mode = 'd';
