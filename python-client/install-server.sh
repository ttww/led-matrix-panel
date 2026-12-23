#!/bin/sh
# Run as root on the existing LEDI matrix host.
set -eu
cd "$(dirname "$0")/.."
if [ "$(id -u)" != 0 ]; then echo "Run with sudo." >&2; exit 1; fi
test -x .venv/bin/python
install -d /etc/systemd/system/led-matrix.service.d
printf '%s\n' '[Service]' 'Environment=LEDI_WS_PORT=8767' > /etc/systemd/system/led-matrix.service.d/ledi-client.conf
install -m 644 python-client/ledi-room.service /etc/systemd/system/
systemctl daemon-reload
systemd-analyze verify /etc/systemd/system/ledi-room.service
systemctl enable ledi-room.service
systemctl restart ledi-room.service
systemctl restart led-matrix.service
