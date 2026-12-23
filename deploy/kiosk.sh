#!/bin/sh
# Start from the Pi desktop session, with the receiver running separately.
set -eu
browser=$(command -v chromium || command -v chromium-browser) || {
    echo 'Chromium is required for kiosk mode.' >&2
    exit 1
}
url="http://127.0.0.1:${PORT:-8765}/kiosk?width=${1:-800}&height=${2:-480}&mouse=0"
exec "$browser" --kiosk --no-first-run --user-data-dir="$HOME/.config/led-matrix-kiosk" "$url"
