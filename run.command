#!/bin/bash
# Existing macOS login services reference this path.
exec /bin/bash "$(dirname "$0")/scripts/macos/run.command" "$@"
