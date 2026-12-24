.PHONY: all prices prices-pull snapshot data page schedule dev clean-worktrees dashboard misses weekly-email
all: data page
prices: ; python3 scripts/fetch_prices.py
# The pinned prices (data/prices.lock.json) into data/raw/, from the R2 bucket stockpile-data.
prices-pull: ; python3 scripts/prices_snapshot.py pull
# Pack data/raw/, upload it and repoint data/prices.lock.json (commit that file).
snapshot: ; python3 scripts/prices_snapshot.py pack && python3 scripts/prices_snapshot.py push
data: ; python3 scripts/build_data.py
# Append days to config/schedule.json (90 past today); days already there never change.
schedule: ; python3 scripts/schedule.py extend
page: ; python3 scripts/build_page.py && python3 scripts/build_keys.py
# Rebuild the page, serve dist/ on this machine only and open the dev build. Ctrl-C stops it.
PORT ?= 8765
OPEN ?= $(shell command -v open || command -v xdg-open)
dev: page
	@echo "Dev build: http://127.0.0.1:$(PORT)/dev.html (Ctrl-C to stop)"
	@(sleep 1; $(OPEN) http://127.0.0.1:$(PORT)/dev.html >/dev/null 2>&1) &
	@python3 -m http.server $(PORT) --bind 127.0.0.1 -d dist
clean-worktrees: ; bash scripts/clean_worktrees.sh $(ARGS)
# Private usage dashboard from Cloudflare (players, shares, guesses) -> reports/analytics/, git-ignored.
dashboard: ; python3 scripts/analytics/dashboard.py $(ARGS)
# Guesses that didn't score, with a hint for each (alias? company from another round?) -> reports/analytics/, git-ignored.
misses: ; python3 scripts/analytics/misses.py $(ARGS)
# Emails you the weekly rundown now (ARGS=--preview, --off or --on). Setup: docs/development.md "Weekly email".
weekly-email: ; python3 scripts/analytics/weekly_email.py $(ARGS)
