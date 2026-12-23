#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
host=${1:-wecki}
ssh "$host" 'mkdir -p ledi-client-stage'
rsync -arR --exclude=__pycache__ --exclude=web --exclude=.DS_Store src/led_matrix images/catalog.json \
    images/seasonal python-client LICENSE "$host:ledi-client-stage/"
echo "Staged the client. Install with ssh -t $host 'sudo ./ledi-client-stage/python-client/install.sh'"
