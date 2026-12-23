#!/bin/sh
set -eu

# The access point and the receiver may both boot later than the panel.
until curl -fsS --max-time 5 --output /dev/null "$KIOSK_URL"; do
    sleep 5
done

exec /usr/bin/chromium \
    --no-memcheck --ozone-platform=wayland --kiosk --no-first-run \
    --no-default-browser-check --noerrdialogs --incognito \
    --disable-gpu --renderer-process-limit=1 --enable-low-end-device-mode \
    --disable-background-networking --disable-sync --disable-extensions \
    --alsa-output-device="$KIOSK_AUDIO" --autoplay-policy=no-user-gesture-required \
    "$KIOSK_URL"
