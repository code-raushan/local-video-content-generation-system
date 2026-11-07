#!/usr/bin/env bash
# Install the studio as a launchd service so it survives logout and restarts.
# Usage: ./scripts/install-daemon.sh [port]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${1:-8787}"
LABEL="ai.local.reels.studio"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$ROOT/var/logs/studio.log"

mkdir -p "$ROOT/var/logs" "$HOME/Library/LaunchAgents"

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/caffeinate</string>
    <string>-s</string>
    <string>/bin/zsh</string>
    <string>-lc</string>
    <string>cd "$ROOT" &amp;&amp; exec .venv/bin/studio serve --port $PORT</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLIST

if [ "${DRY_RUN:-0}" = "1" ]; then
  plutil -lint "$PLIST" || true
  echo "dry run: wrote $PLIST (not installed)"
  exit 0
fi

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl enable "gui/$(id -u)/$LABEL"

echo "installed $LABEL"
echo "  ui:   http://127.0.0.1:$PORT"
echo "  logs: $LOG"
echo
echo "Remote access (recommended):"
echo "  brew install tailscale && tailscale up"
echo "  tailscale serve --bg $PORT"
echo "  then open the printed https://<machine>.<tailnet>.ts.net URL on your phone."
echo
echo "Keep the Mac plugged in. Closed-lid sleep still needs: sudo pmset disablesleep 1"
