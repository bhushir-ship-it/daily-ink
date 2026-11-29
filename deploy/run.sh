#!/usr/bin/env bash
# Build and send today's paper. Called by launchd (macOS), systemd or cron (Linux).
# Uses the repo's .venv and appends output to logs/YYYY-MM.log.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs
# Schedulers start with a minimal PATH; make sure Calibre is found if installed.
export PATH="$PATH:/usr/local/bin:/opt/homebrew/bin:/Applications/calibre.app/Contents/MacOS:/opt/calibre"
exec .venv/bin/dailyink run --config config.yaml "$@" >> "logs/$(date +%Y-%m).log" 2>&1
