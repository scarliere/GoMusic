#!/bin/bash
set -euo pipefail

PLIST="$HOME/Library/LaunchAgents/com.gomusic.server.plist"
launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
rm -f "$PLIST"
echo "The GoMusic login service was removed. Music and database files were preserved."
read -r -p "Press Return to close."
