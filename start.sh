#!/bin/sh
set -eu
cd "$(dirname "$0")"
mode=web
case "${1:-}" in
    web|room|png|matrix) mode=$1; shift ;;
    -h|--help)
        echo "Usage: ./start.sh [web|room|png|matrix] [led_matrix options]"
        echo "Default: local web editor at http://127.0.0.1:8765/editor"
        exit 0 ;;
    ""|-*) ;;
    *) echo "Unknown mode: $1. Run ./start.sh --help." >&2; exit 2 ;;
esac

if [ "$mode" = matrix ]; then
    if command -v systemctl >/dev/null && systemctl is-active --quiet led-matrix.service; then
        echo "led-matrix.service is already running. Use sudo systemctl restart led-matrix.service to reload the application." >&2
        exit 1
    fi
    ./setup.sh matrix
    exec sudo "$PWD/.venv/bin/python" -m led_matrix --output matrix --run-as "$(id -un)" --bind 0.0.0.0 "$@"
fi

./setup.sh
case "$mode" in
    web) export LEDI_DISPLAYS_FILE="${LEDI_DISPLAYS_FILE:-$PWD/.receiver/shared-displays.json}"; set -- --output receiver --layout layout.json --receiver-dir .receiver/web "$@" ;;
    room) export LEDI_ROOM_ID=wecki LEDI_DISPLAYS_FILE="${LEDI_DISPLAYS_FILE:-$PWD/.receiver/shared-displays.json}"; set -- --output receiver --layout deploy/room.json --receiver-dir .receiver/room "$@" ;;
    png) set -- --output png "$@" ;;
esac
exec .venv/bin/python -m led_matrix "$@"
