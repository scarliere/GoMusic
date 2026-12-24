#!/bin/sh
set -eu
bin="$(dirname "$0")/../../.venv/bin"
if [ ! -x "$bin/gomusic" ]; then
    echo "Run scripts/linux/install.sh first." >&2
    exit 1
fi
exec "$bin/gomusic" "$@"
