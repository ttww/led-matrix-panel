#!/bin/sh
# Install from a staged client checkout on Raspberry Pi OS Lite (Trixie).
set -eu
cd "$(dirname "$0")/.."
if [ "$(id -u)" != 0 ]; then echo "Run with sudo." >&2; exit 1; fi
apt-get install -y --no-install-recommends python3-pygame python3-pil python3-websockets \
    libgl1-mesa-dri libegl1 libegl-mesa0 libgles2 alsa-utils libasound2-plugins avahi-daemon libnss-mdns rsync
if ! id ledi-client >/dev/null 2>&1; then
    useradd --system --home-dir /var/lib/ledi-client --shell /usr/sbin/nologin ledi-client
fi
install -d /opt/ledi-client/src /opt/ledi-client/python-client /opt/ledi-client/images
rsync -a --chown=root:root --exclude='__pycache__' src/led_matrix /opt/ledi-client/src/
rsync -a --chown=root:root --exclude='__pycache__' python-client/ledi_client /opt/ledi-client/python-client/
rsync -a --chown=root:root images/catalog.json images/seasonal /opt/ledi-client/images/
install -m 755 python-client/ledi-mode /usr/local/bin/ledi-mode
install -m 644 python-client/ledi-client.service /etc/systemd/system/
if [ ! -f /etc/default/ledi-client ]; then
    printf '%s\n' SERVER=ws://ledi.local:8767 CLIENT_ID=wecki WIDTH=800 HEIGHT=480 FPS=12 > /etc/default/ledi-client
fi
systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/ledi-client.service
systemctl enable --now avahi-daemon.service
if systemctl cat wecki-kiosk.service >/dev/null 2>&1; then
    systemctl disable --now wecki-kiosk.service
fi
systemctl disable --now getty@tty1.service
systemctl enable ledi-client.service
systemctl restart ledi-client.service
