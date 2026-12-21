#!/bin/sh
# Prepare the checkout as the current user, before any GPIO privilege change.
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
    ""|matrix) ;;
    *) echo "Usage: ./setup.sh [matrix]" >&2; exit 2 ;;
esac
python=.venv/bin/python
if [ ! -x "$python" ]; then
    "${PYTHON:-python3}" -m venv .venv
fi

# Editable installs pick up source edits without another package build.
stamp=.venv/led-matrix-pyproject
if ! cmp -s pyproject.toml "$stamp" ||
   ! "$python" -c 'from PIL import Image, ImageFont; from serial import Serial; import led_matrix; from paho.mqtt.client import CallbackAPIVersion; from websockets.sync.client import connect' 2>/dev/null; then
    "$python" -m pip install -e .
    cp pyproject.toml "$stamp"
fi

if [ "${1:-}" = matrix ] && ! "$python" -c 'import rgbmatrix.core' 2>/dev/null; then
    CMAKE_BUILD_PARALLEL_LEVEL="${CMAKE_BUILD_PARALLEL_LEVEL:-2}" "$python" -m pip install \
        'rgbmatrix @ git+https://github.com/hzeller/rpi-rgb-led-matrix.git@faa35bb36e7bccee78dd8b433216f172d4a1a2d2'
    "$python" -c 'import rgbmatrix.core'
fi
