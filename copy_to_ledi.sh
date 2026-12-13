#!/bin/sh
set -eu

DEST_HOST=ledi.local

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 1' HUP INT TERM

printf 'Source: %s\nDestination: pi@%s:~/led-matrix-panel\n' "$root" "$DEST_HOST"
printf '%s\n' '[1/5] Preparing layout and referenced images and fonts...'
python3 - "$root" "$stage" <<'PY'
import hashlib
import json
import shutil
import sys
from pathlib import Path

root, stage = map(Path, sys.argv[1:])
data = json.loads((root / "layout.json").read_text(encoding="utf-8"))
layout = data
assets_dir = stage / ".ledi-assets"
assets_dir.mkdir()
count = 0
scenes = [layout, *layout.get("sets", {}).values()]
for window in (window for scene in scenes for window in scene["windows"]):
    references = []
    if window["module"] == "photo" and window.get("content"):
        references.append((window, "content"))
    settings = window.get("settings", {})
    if settings.get("font_preset", "Built-in / custom") in ("Built-in / custom", "Custom file"):
        if settings.get("font"):
            references.append((settings, "font"))
    else:
        settings.pop("font", None)
    for owner, key in references:
        source = root / owner[key]
        if not source.is_file():
            raise FileNotFoundError(f"Referenced {key} file not found: {source}")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        destination = assets_dir / digest
        shutil.copyfile(source, destination)
        owner[key] = f".ledi-assets/{digest}"
        count += 1
(stage / "layout.json").write_text(
    json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(f"Prepared {count} referenced image(s) and font(s).")
PY

printf '%s\n' '[2/5] Checking the remote Git checkout and preparing directories...'
ssh -o BatchMode=yes -o ConnectTimeout=10 "pi@$DEST_HOST" 'git -C "$HOME/led-matrix-panel" rev-parse --is-inside-work-tree >/dev/null && mkdir -p "$HOME/led-matrix-panel/src/led_matrix" "$HOME/led-matrix-panel/.ledi-assets"'
printf '%s\n' '[3/5] Synchronizing Python source and bundled fonts...'
rsync -acv -e 'ssh -o BatchMode=yes -o ConnectTimeout=10' \
    --exclude='__pycache__/' --include='*/' --include='*.py' --include='/fonts/***' --include='/artwork/***' --exclude='*' \
    "$root/src/led_matrix/" "pi@$DEST_HOST:led-matrix-panel/src/led_matrix/"
printf '%s\n' '[4/5] Synchronizing project configuration, ESP32 sources and referenced assets...'
rsync -acv -e 'ssh -o BatchMode=yes -o ConnectTimeout=10' \
    "$root/pyproject.toml" "$root/.gitignore" "pi@$DEST_HOST:led-matrix-panel/"
rsync -acv -e 'ssh -o BatchMode=yes -o ConnectTimeout=10' \
    --exclude='.pio/' --exclude='.vscode/' \
    "$root/esp32-inputs/" "pi@$DEST_HOST:led-matrix-panel/esp32-inputs/"
rsync -acv -e 'ssh -o BatchMode=yes -o ConnectTimeout=10' \
    "$stage/.ledi-assets/" "pi@$DEST_HOST:led-matrix-panel/.ledi-assets/"
printf '%s\n' '[5/5] Synchronizing the adjusted layout...'
rsync -acv -e 'ssh -o BatchMode=yes -o ConnectTimeout=10' \
    "$stage/layout.json" "pi@$DEST_HOST:led-matrix-panel/layout.json"
printf 'Copy to %s complete. Restart the application to load changed Python files.\n' "$DEST_HOST"
