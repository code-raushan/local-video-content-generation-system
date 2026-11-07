#!/usr/bin/env bash
# Queue a night's production. Approvals still happen in the morning.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source .venv/bin/activate

# Launchd may fire, but nothing queues unless the UI setting is on.
ENABLED=$(.venv/bin/python -c 'from studio.config import settings; print("1" if settings().get("automation", {}).get("nightly_enabled", False) else "0")')
if [ "$ENABLED" != "1" ]; then
  echo "nightly automation is disabled in Settings; exiting"
  exit 0
fi

TODAY=$(date +%F)
if [ "$(cat var/nightly_queue_date 2>/dev/null || true)" = "$TODAY" ]; then
  echo "nightly queue already ran for $TODAY; exiting"
  exit 0
fi
mkdir -p var
echo "$TODAY" > var/nightly_queue_date

studio batch --channel tech-ai --queue --hero-safe
studio batch --channel money   --queue --hero-safe

echo
echo "Counts come from each channel's cadence.per_night."
echo "Queued. Keep the Mac awake:"
echo "  studio serve            # or launchd via scripts/install-daemon.sh"
echo "  caffeinate -s           # if running manually"
