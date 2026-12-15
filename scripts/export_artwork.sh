#!/bin/bash
# Export the square ART collection without changing the matrix assets.
set -euo pipefail
cd "$(dirname "$0")/.."
export target="$PWD/build/Art-2048x2048"
mkdir -p "$target"
export MAGICK_THREAD_LIMIT=1
command -v magick >/dev/null || { echo "ImageMagick 7 is required" >&2; exit 1; }
cd src/led_matrix/artwork
find . -mindepth 2 -name '*.png' ! -path '*/wide/*' ! -path '*/portrait/*' -print0 | xargs -0 -P 4 -n 1 bash -ec '
    out="$target/${1#./}"
    mkdir -p "$(dirname "$out")"
    if [[ "$out" -nt "$1" && "$out" -nt "$target/../../scripts/export_artwork.sh" ]]; then exit 0; fi
    size=$(magick identify -format "%w %h" "$1")
    read -r width height <<< "$size"
    [[ "$width" == "$height" ]] || { echo "Non-square artwork: $1" >&2; exit 1; }
    if [[ "$width" == 2048 ]]; then
        cp "$1" "$out.tmp"
    else
        magick "$1" -filter Lanczos -resize 2048x2048 -depth 8 -define png:compression-level=2 -define png:exclude-chunk=date,time "png:$out.tmp"
    fi
    mv "$out.tmp" "$out"
' export
