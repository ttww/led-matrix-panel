#!/bin/sh
set -eu

DEST_HOST=ledi.local

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
# A short, private path fits macOS Unix socket limits and rsync's -e syntax.
stage=$(mktemp -d /tmp/ledi.XXXXXXXX)
socket=$stage/ssh
remote=pi@$DEST_HOST
transport="ssh -S $socket -o BatchMode=yes -o ConnectTimeout=10"
cleanup() {
    if [ -S "$socket" ]; then
        ssh -S "$socket" -O exit "$remote" >/dev/null 2>&1 || :
    fi
    rm -rf -- "$stage"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

printf 'Source: %s\nDestination: pi@%s:~/led-matrix-panel\n' "$root" "$DEST_HOST"
printf '%s\n' '[1/5] Preparing layout and referenced images and fonts...'
# Validate user-edited catalogs before sending any files to the receiver.
python3 "$root/src/led_matrix/modules/sayings.py"
python3 "$root/src/led_matrix/art_catalog.py"
time -p python3 - "$root" "$stage" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

root, stage = map(Path, sys.argv[1:])
layout = json.loads((root / "layout.json").read_text(encoding="utf-8"))
assets_dir = stage / ".ledi-assets"
assets_dir.mkdir()
count = 0
scenes = [layout, *layout.get("sets", {}).values()]
for window in (window for scene in scenes for window in scene["windows"]):
    references = []
    if window["module"] == "photo" and window.get("content"):
        references.append((window, "content"))
    settings = window.get("settings", {})
    if window["module"] == "gallery":
        photos = settings.get("photos", [])
        references.extend((photos, index) for index in range(len(photos)))
    if settings.get("font_preset", "Built-in / custom") in ("Built-in / custom", "Custom file"):
        if settings.get("font"):
            references.append((settings, "font"))
    else:
        settings.pop("font", None)
    for owner, key in references:
        source = root / owner[key]
        if not source.is_file():
            raise FileNotFoundError(f"Referenced {key} file not found: {source}")
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        destination = assets_dir / digest
        if not destination.exists():
            destination.write_bytes(data)
        owner[key] = f".ledi-assets/{digest}"
        count += 1
(stage / "layout.json").write_text(
    json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(f"Prepared {count} referenced image(s) and font(s).")
PY

printf '%s\n' '[2/5] Connecting and checking the remote Git checkout...'
time -p ssh -S "$socket" -o ControlMaster=yes -o ControlPersist=60 \
    -o BatchMode=yes -o ConnectTimeout=10 "$remote" \
    'git -C "$HOME/led-matrix-panel" rev-parse --is-inside-work-tree >/dev/null'

printf '%s\n' '[3/5] Synchronizing source, configuration, firmware and assets...'
set --
if [ -d "$root/python-client" ]; then set -- "$root/python-client"; fi
time -p rsync -acv -e "$transport" \
    --exclude='__pycache__/' --exclude='.DS_Store' --exclude='.pio/' --exclude='.vscode/' \
    --include='/src/rgb_frame_driver/***' --include='/src/led_matrix/' --exclude='/src/*' \
    --include='*/' --include='*.py' --include='/src/led_matrix/web/***' --include='/src/led_matrix/fonts/***' \
    --include='/images/catalog.json' --include='/images/**/*.png' --exclude='/images/**' --include='/src/led_matrix/audio/*.wav' --include='/src/led_matrix/sayings/*.txt' --exclude='/src/**' \
    "$@" "$root/start.sh" "$root/setup.sh" "$root/src" "$root/images" "$root/pyproject.toml" "$root/.gitignore" \
    "$root/LICENSE" "$root/README.md" "$root/deploy" "$root/esp32-inputs" "$stage/.ledi-assets" "$remote:led-matrix-panel/"

printf '%s\n' '[4/5] Checking the receiver dependencies...'
time -p ssh -S "$socket" -o BatchMode=yes -o ConnectTimeout=10 "$remote" '
    cd "$HOME/led-matrix-panel" || exit 1
    if [ -x .venv/bin/python ] && ! .venv/bin/python -c "from serial.tools.list_ports import comports; from serial import Serial; from paho.mqtt.client import CallbackAPIVersion; from websockets.sync.client import connect" 2>/dev/null; then
        .venv/bin/python -m pip install "pyserial>=3.5" "paho-mqtt>=2.1,<3" "websockets>=15,<16"
    fi
'
printf '%s\n' '[5/5] Synchronizing the adjusted layout...'
time -p rsync -acv -e "$transport" \
    "$stage/layout.json" "$remote:led-matrix-panel/layout.json"
printf 'Copy to %s complete. Restart the application to load changed Python files.\n' "$DEST_HOST"
