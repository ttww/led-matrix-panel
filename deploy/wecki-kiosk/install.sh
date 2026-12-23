#!/bin/sh
# Run on a dedicated Raspberry Pi OS Lite console over SSH.
set -eu
cd "$(dirname "$0")"

if [ "$(id -u)" != 0 ]; then
    echo "Run with sudo." >&2
    exit 1
fi

apt-get update
apt-get install -y --no-install-recommends \
    cage chromium chromium-sandbox libgl1-mesa-dri \
    alsa-utils libasound2-plugins fonts-liberation fonts-dejavu-core \
    curl avahi-daemon libnss-mdns dbus-user-session libpam-systemd

if ! id wecki-kiosk >/dev/null 2>&1; then
    useradd --create-home --shell /usr/sbin/nologin wecki-kiosk
fi
# Prepare the paths that systemd masks in the kiosk's mount namespace.
profile=/home/wecki-kiosk/.config/chromium
runuser -u wecki-kiosk -- mkdir -p "$profile/BrowserMetrics"
runuser -u wecki-kiosk -- touch "$profile/BrowserMetrics-spare.pma"
install -Dm 644 wecki-metrics.json /etc/chromium/policies/managed/wecki-metrics.json
install -m 755 launch.sh /usr/local/bin/wecki-kiosk
install -m 644 wecki-kiosk.service /etc/systemd/system/
if [ ! -e /etc/default/wecki-kiosk ]; then
    printf '%s\n' 'KIOSK_URL="http://ledi.local:8765/kiosk?width=800&height=480"' \
        'KIOSK_AUDIO=plughw:CARD=Headphones,DEV=0' > /etc/default/wecki-kiosk
fi

systemd-analyze verify /etc/systemd/system/wecki-kiosk.service
systemctl daemon-reload
systemctl enable --now avahi-daemon.service
systemctl disable --now getty@tty1.service
systemctl enable wecki-kiosk.service
systemctl restart wecki-kiosk.service
