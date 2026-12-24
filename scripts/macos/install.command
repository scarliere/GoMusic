#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This installer is for macOS."
  exit 1
fi

if [[ "$(uname -m)" != "arm64" ]]; then
  echo "Warning: this package was prepared for Apple Silicon (M1 or newer)."
fi

if ! xcode-select -p >/dev/null 2>&1; then
  echo "Apple Command Line Tools are required. Opening Apple's installer..."
  xcode-select --install || true
  echo "After the Command Line Tools finish installing, run install.command again."
  read -r -p "Press Return to close."
  exit 1
fi

if [[ -x /opt/homebrew/bin/brew ]]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
elif ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew is missing. Starting the official interactive installer..."
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  if [[ -x /opt/homebrew/bin/brew ]]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
  fi
fi

if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew could not be found after installation."
  exit 1
fi

for formula in python ffmpeg deno; do
  if brew list --versions "$formula" >/dev/null 2>&1; then
    echo "$formula is already installed."
  else
    if ! brew install "$formula"; then
      if [[ "$formula" == python ]]; then exit 1; fi
      echo "$formula unavailable. Continuing with local playback." >&2
    fi
  fi
done

PYTHON="$(command -v python3)"
if [[ ! -x .venv/bin/python ]]; then
  "$PYTHON" -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install --upgrade '.[youtube]'
mkdir -p "$HOME/Library/Application Support/GoMusic"
chmod +x scripts/macos/*.command run.command

echo
echo "GoMusic installation is complete."
echo "Run run.command, or run install-service.command to start automatically at login."
read -r -p "Press Return to close."
