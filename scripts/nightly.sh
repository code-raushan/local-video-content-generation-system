#!/usr/bin/env bash
# Queue a night's production. Approvals still happen in the morning.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source .venv/bin/activate

studio batch --channel tech-ai --count "${1:-3}" --queue
studio batch --channel money   --count "${2:-2}" --queue

echo
echo "Queued. Keep the Mac awake:"
echo "  studio serve            # or launchd via scripts/install-daemon.sh"
echo "  caffeinate -s           # if running manually"
