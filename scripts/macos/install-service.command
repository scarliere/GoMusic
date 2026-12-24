#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.gomusic.server.plist"
DOMAIN="gui/$(id -u)"

if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "Run install.command before installing the service."
  exit 1
fi

mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs/GoMusic"
launchctl bootout "$DOMAIN" "$PLIST" >/dev/null 2>&1 || true
rm -f "$PLIST"

defaults write "${PLIST%.plist}" Label -string "com.gomusic.server"
defaults write "${PLIST%.plist}" ProgramArguments -array "/bin/bash" "$ROOT/scripts/macos/run.command"
defaults write "${PLIST%.plist}" RunAtLoad -bool true
defaults write "${PLIST%.plist}" KeepAlive -bool true
defaults write "${PLIST%.plist}" ProcessType -string "Background"
defaults write "${PLIST%.plist}" StandardOutPath -string "$HOME/Library/Logs/GoMusic/server.log"
defaults write "${PLIST%.plist}" StandardErrorPath -string "$HOME/Library/Logs/GoMusic/server-error.log"
plutil -lint "$PLIST"
launchctl bootstrap "$DOMAIN" "$PLIST"

echo "GoMusic is installed as a headless login service."
echo "Open http://localhost:5555 or use the Mac's LAN address from another device."
read -r -p "Press Return to close."
