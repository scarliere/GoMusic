#!/bin/sh
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd -P)
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
unit="$units/gomusic.service"
case "${1:-}" in
  install)
    room=$(cd "${2:?Pass an existing room directory}" && pwd -P)
    bind=${3:-127.0.0.1}
    port=${4:-5556}
    case "$bind" in 127.0.0.1|0.0.0.0) ;; *) echo 'Use 127.0.0.1 or 0.0.0.0' >&2; exit 1;; esac
    case "$port" in *[!0-9]*) exit 1;; esac
    [ "$port" -gt 0 ] && [ "$port" -le 65535 ] || exit 1
    case "$root$room" in *[!a-zA-Z0-9_./\ -]*) echo 'Use simple paths for systemd.' >&2; exit 1;; esac
    [ -f "$room/gomusic.db" ] && [ -x "$root/.venv/bin/gomusic" ] || {
      echo 'Install GoMusic and finish first-run setup first.' >&2; exit 1;
    }
    mkdir -p "$units"
    (set -C; cat > "$unit" <<EOF
[Unit]
Description=GoMusic room

[Service]
Environment=PYTHONUNBUFFERED=1
ExecStartPre=/usr/bin/test -f "$room/gomusic.db"
ExecStart="$root/.venv/bin/gomusic" --host $bind --port $port --data-dir "$room"

[Install]
WantedBy=default.target
EOF
    )
    systemctl --user daemon-reload
    systemctl --user enable gomusic.service
    ;;
  start|stop) systemctl --user "$1" gomusic.service ;;
  logs) journalctl --user -u gomusic.service -n 100 --no-pager ;;
  update)
    systemctl --user stop gomusic.service
    sh "$root/scripts/linux/install.sh"
    systemctl --user start gomusic.service
    ;;
  uninstall)
    grep -Fxq 'Description=GoMusic room' "$unit" || exit 1
    systemctl --user disable --now gomusic.service
    unlink "$unit"
    systemctl --user daemon-reload
    ;;
  *) echo "Usage: sh $0 install ROOM [BIND PORT] | start | stop | logs | update | uninstall" >&2; exit 1 ;;
esac
