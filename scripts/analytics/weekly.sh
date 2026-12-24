#!/bin/sh
# Weekly private analytics: the miss report (last 7 days, with fix ideas) and the
# dashboard (last 90 days), both in the git-ignored reports/analytics/, then a
# macOS notification. It changes nothing in config or git: a person decides the fixes.
# Run by the LaunchAgent in docs/development.md ("Weekly report"); run it by hand any time.
cd "$(dirname "$0")/../.." || exit 1
export PATH="$HOME/.pyenv/shims:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
echo "== $(date '+%Y-%m-%d %H:%M')"
if python3 scripts/analytics/misses.py --days 7 && python3 scripts/analytics/dashboard.py --no-open; then
  msg="Misses and dashboard ready in reports/analytics/"
else
  msg="Failed: see reports/analytics/weekly.log"
fi
# The emailed rundown (docs/development.md "Weekly email"): skipped if not set up or unsubscribed.
python3 scripts/analytics/weekly_email.py --scheduled || msg="$msg. Email failed: see reports/analytics/weekly.log"
echo "$msg"
osascript -e "display notification \"$msg\" with title \"Stockpile weekly report\"" 2>/dev/null || true
