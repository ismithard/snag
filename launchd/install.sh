#!/bin/bash
# Fallback runner: scans from this Mac every hour (at :30) using the same Python job and .env.
# Only needed if a site starts blocking GitHub's servers. Usage:
#   ./launchd/install.sh                    # scan all sites from the Mac
#   ./launchd/install.sh poshmark           # only Poshmark (then set repo variable SCAN_SITES=ebay)
#   ./launchd/install.sh --uninstall
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.snag.scan.plist"

if [ "${1:-}" = "--uninstall" ]; then
  launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
  rm -f "$PLIST"
  echo "Removed the Snag launchd job."
  exit 0
fi

SITE_ARGS=""
for s in "$@"; do SITE_ARGS="$SITE_ARGS<string>--site</string><string>$s</string>"; done

[ -x "$REPO/.venv/bin/python" ] || { echo "Run 'make install' first."; exit 1; }
mkdir -p "$HOME/Library/LaunchAgents"
sed -e "s#__REPO__#$REPO#g" -e "s#__SITE_ARGS__#$SITE_ARGS#" "$REPO/launchd/com.snag.scan.plist.template" > "$PLIST"
plutil -lint "$PLIST" >/dev/null
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed. Snag will scan from this Mac at :30 past every hour while you're logged in."
echo "Log: $REPO/launchd/scan.log"
