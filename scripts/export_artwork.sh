#!/bin/sh
# Copy the verified square masters without resampling them.
set -eu
cd "$(dirname "$0")/.."
python3 src/led_matrix/art_catalog.py --export build/Art-2048x2048
