#!/bin/sh
# Weekly scheduled bench: run roster, commit dated results + leaderboard, push.
set -u
cd "$(dirname "$0")/.."
uv run llm-bench weekly
rc=$?
git add results/weekly README.md
git commit -q -m "Weekly bench run $(date +%Y-%m-%d) (rc=$rc)" -- results/weekly README.md && git push -q origin HEAD:main
exit $rc
