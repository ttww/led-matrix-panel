#!/bin/sh
# Refresh an installed client's runtime without changing its mode or service configuration.
set -eu
cd "$(dirname "$0")/.."
if [ "$(id -u)" != 0 ]; then echo "Run with sudo." >&2; exit 1; fi
test -d /opt/ledi-client/python-client/ledi_client
test -f /etc/default/ledi-client
rsync -a --chown=root:root --exclude='__pycache__' src/led_matrix /opt/ledi-client/src/
rsync -a --chown=root:root --exclude='__pycache__' python-client/ledi_client /opt/ledi-client/python-client/
rsync -a --chown=root:root images/catalog.json images/seasonal /opt/ledi-client/images/
install -m 755 python-client/ledi-mode /usr/local/bin/ledi-mode
systemctl restart ledi-client.service
systemctl is-active ledi-client.service
