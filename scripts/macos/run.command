#!/bin/bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

if [[ -x /opt/homebrew/bin/brew ]]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
fi

if [[ ! -x .venv/bin/python ]]; then
  echo "GoMusic is not installed yet. Run install.command first."
  exit 1
fi

# Existing Mac installations keep their virtual environment across app updates.
if ! .venv/bin/python -m pip install --disable-pip-version-check --quiet --retries 1 --timeout 5 'yt-dlp[default]>=2026.12.6'; then
  echo "Could not update yt-dlp. Starting GoMusic with existing packages." >&2
fi

if ! .venv/bin/python -c "from PIL import Image" 2>/dev/null; then
  .venv/bin/python -m pip install --disable-pip-version-check --quiet --retries 1 --timeout 5 'Pillow>=11.3' ||
    echo "Artwork processing unavailable. Starting GoMusic with fallback covers." >&2
fi

if ! .venv/bin/python -c "import filelock, qrcode" 2>/dev/null; then
  .venv/bin/python -m pip install 'filelock>=3.16,<4' 'qrcode>=8,<9'
fi

export GOMUSIC_DATA="$HOME/Library/Application Support/GoMusic"
exec .venv/bin/python launcher.py "$@"
