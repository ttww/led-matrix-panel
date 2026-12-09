# LED Matrix Panel

Python project for the Raspberry Pi `ledi` and local development. Open
`/home/pi/led-matrix-panel` using VS Code's Remote - SSH extension, or open
`led-matrix-panel.code-workspace` in either the remote or local window.

The intended display consists of four 64 × 64 RGB modules arranged as a
128 × 128 display. The local simulator renders the same logical resolution with Pillow.

## Local simulator

After the Python setup below, run `.venv/bin/python -m led_matrix` from the
project directory. The desktop preview requires Tk (`python -m tkinter` can
check the active interpreter). Press **E** to enter or leave the layout editor.

- Select a window on the preview or in the list. Drag its blinking top-left
  handle to move it, or the bottom-right handle to resize it in matrix pixels.
- Toggle visibility with the checkbox beside each layer. Select its name to move it.
- Select the photo layer and browse for an image to replace the demo landscape.
- **Save layout** writes `layout.json`. **Reload layout** discards current edits
  and restores the saved version. Closing the window discards unsaved edits.

Use `--layout PATH` to choose another layout. A missing file starts the demo.
Window order in the JSON array is back to front. Add another window by copying
an entry and assigning a unique ID. Each entry has a module (`clock`, `date`, `weather`, `photo`,
or `ticker`), integer pixel bounds, and a visibility flag. The ticker's
`content` is its message. Photo paths are relative to the layout file, so
copy referenced photos alongside the layout when moving it to another device.

The **Properties** pane beside the layer list follows the selection. Drag the selected layer on the preview to reposition it while editing. Missing keys
use module defaults. Valid edits update the preview immediately. **Revert edits** restores values from when the layer was selected, and **Save layout** writes them to disk. Built-in modules missing from an older layout appear as unchecked layers.

- Photos support **fit** (whole image) and **fill** (center crop), plus centered
  zoom from 10% to 400%. PNG alpha is respected.
- Each text window has its own RGB text color and opacity (0–100%), a transparent or solid background, font
  size in pixels (0 for automatic sizing), and a TrueType/OpenType font file.
  A bold or italic font file selects that face. Paths are relative to the
  layout. An unavailable font falls back to the built-in face.
- Enable **weather** and set latitude and longitude in its properties (default:
  Tübingen). It displays current temperature in Celsius and a weather icon.
  The simulator refreshes every 15 minutes, retries after a minute on failure,
  and keeps the last successful reading for that location until it closes.
  Before the first reading it shows `--°C`. PNG export fetches once per visible
  weather layer. Weather data by [Open-Meteo](https://open-meteo.com/).
- Enable **forecast** for a dated daily minimum/maximum in °C and a weather
  symbol. Choose today, tomorrow (default), or the following day at the
  configured coordinates. The provider returns dates in the location's time zone.
- **analog** draws a circular clock with hour and minute hands and optional seconds.
- **display** controls the complete output. Its position and bounds are ignored.
  Select it in the layer list. Switch Output to **test** for four numbered RGB
  and white quadrants. Brightness applies to both the layout and the test image.
  Manual sets a fixed percentage. Solar estimates daylight from the UTC instant
  and coordinates, rising from minimum at −6° solar elevation to maximum at 20°.
  Lux reads a nonnegative illuminance value from a text file once per second
  (relative to the layout or absolute, e.g. a sensor's Linux sysfs input).
  Zero lux selects the minimum; the configured full-lux value selects the maximum.
  Missing or invalid readings fall back to solar. Sensor integration must supply
  the file in lux. The simulator and PNG output currently dim RGB pixel values.
- Clock and date support German or English names. For example, use
  `%A, %d. %B` for full names or `%a, %d. %b` for abbreviations.
  Supported tokens include `%Y %y %m %d %H %I %M %S %p` and `%%`.
- The editor lists front layers first. **Up** and **Down** move the
  selected window one layer per click. A transparent background reveals lower
  layers. The saved JSON array retains its back-to-front ordering.

For a single 128 × 128 frame without a GUI, run:

```sh
.venv/bin/python -m led_matrix --output png --png preview.png
```

The simulator, PNG output and matrix driver share `render()`, which returns a
Pillow RGB image. Editor handles are drawn separately in the desktop preview.

## Live sync to ledi

Install this project on both devices. On the Pi, start the headless receiver
from the repository root (no Tk required).

```sh
.venv/bin/python -m led_matrix --output receiver
```

Start the Mac simulator (F5), press **E** and choose a **Live sync** mode.
Set the receiver HTTP port (default 8765) and check **Connect**. The editor
immediately publishes its layout. Uncheck **Connect** before switching targets.

- **SSH tunnel** defaults to `pi@ledi`. The editor starts OpenSSH using your
  SSH configuration and key or agent. Verify that `ssh pi@ledi` works without
  prompts first. The connected status shows the local preview address.
  Disconnecting or closing the editor closes its tunnel.
- **Direct (LAN)** defaults to `127.0.0.1` for a receiver on the same machine
  or a manually forwarded port. For direct network access, start the receiver
  with `--output receiver --bind 0.0.0.0` and enter `ledi` or its IPv4 address
  in the editor. This exposes unauthenticated HTTP reads and writes to anyone
  who can reach the port. Use this mode only on a trusted network.
  Open `http://ledi:8765/` for the direct preview.

The editor samples edits about ten times per second, retries failed transfers
and periodically resends the current layout. Use one editor per receiver.
The receiver writes a separate `.receiver/layout.json` after two seconds of
inactivity, and reopens it at startup. Use `--receiver-dir` to change that
directory. **Save layout** saves the local file separately. Disabling sync
leaves the last received state active. Managed assets remain in the receiver
cache, including files referenced by hidden layers. The lux source stays on
the receiver at `ambient-lux.txt` inside its directory. Clocks, ticker phase
and weather updates run independently on each machine.

The API accepts raw files up to 32 MiB at
`PUT /assets/<sha256>` (check with `HEAD`), then a JSON snapshot up to
512 KiB at `PUT /layout`. Use `assets/<sha256>` for font and image paths,
and omit `lux_file`. Successful writes
return 204. `GET /frame.png` returns the current RGB frame. The receiver
presents the frame via HTTP. Start hardware output separately with
`.venv/bin/python -m led_matrix --output matrix`; the matrix options default to
four 64 × 64 panels as a 2 × 2 arrangement. Use `--rows`, `--cols`, `--chain`
and `--parallel` to match verified panel wiring, and `--hardware-mapping` for
the adapter. The driver claims the GPIO pins, so stop other matrix processes
first. These defaults are a starting point for later hardware testing, not
confirmed wiring settings.

## What the previous setup shows

The Pi is a Raspberry Pi 3 Model B Plus running Debian 11 with Python 3.9.
The user shell history contains experiments with
[rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix), including
its demo and image viewer. A copy exists under `/opt/rpi-rgb-led-matrix`, but
this project does not depend on that copy.

The later repeated commands used `--led-rows=64 --led-cols=32 --led-chain=4
--led-parallel=2 --led-scan-mode=0`. These settings describe a logical
128 × 128 canvas, but `cols=32` conflicts with the stated 64 × 64 physical
module size. The history also contains many different experiments, including
conflicting and invalid arguments. A command in the history does not prove
that it worked or that it describes the current wiring.

The existing `/home/pi/art-net.py` is a separate historical experiment. It
uses the `rgbmatrix` Python bindings, Twisted and UDP port 6454 to receive
Art-Net and calls `SetPixel` for RGB data. Its configuration is for a single
64 × 64 panel, not the four-module display. It specifies regular GPIO
mapping, BGR color order, multiplexing 6, GPIO slowdown 1 and disabled
hardware pulsing. These values are evidence of an experiment, not confirmed
settings for the current display. Its sequence and universe handling are
limited, and its display loop excludes the last row. It should not be treated
as a finished receiver.

Before enabling hardware, verify the panel model, adapter, power supply,
connection order, orientation, GPIO mapping, panel dimensions and scan and
multiplexing settings. Do not copy the contradictory experimental settings
into production as if they were confirmed.

## Python setup

Create a Python 3.9 or newer virtual environment, then install this project:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m led_matrix
```

Debian may require its `python3-venv` package for the first command. On this
Pi it was unavailable. For a fresh environment on Python 3.9, the following
alternative uses the [official pip bootstrap script](https://bootstrap.pypa.io/pip/3.9/get-pip.py):

```sh
python3 -m venv --without-pip .venv
mkdir -p .build
curl -fsSL https://bootstrap.pypa.io/pip/3.9/get-pip.py -o .build/get-pip.py
.venv/bin/python .build/get-pip.py
.venv/bin/python -m pip install -e .
```

Do not overwrite an existing environment without checking it first.
Local preview and PNG export run without GPIO access.
The VS Code workspace selects `.venv/bin/python` as its default interpreter.

## Matrix driver

The `rgbmatrix` binding used by the historical code comes from the
upstream C++ library, not from a verified PyPI distribution. The current
upstream Python package requires Python 3.11 or newer, while this Pi has
Python 3.9. The older upstream revision used on the Pi was built from a
separate source checkout and installed into this project's virtual environment.
Importing the binding and checking its native dependencies succeeded without
using `/opt`. Hardware access and display settings still need separate testing.

To reproduce the driver build in a new environment on this Pi, first create the
virtual environment above. The build also needs Git, make, a C++ compiler and
the Python development headers. Then run:

```sh
.venv/bin/python -m pip install wheel "Cython==0.29.37"
mkdir -p .build
git clone https://github.com/hzeller/rpi-rgb-led-matrix.git .build/rpi-rgb-led-matrix
git -C .build/rpi-rgb-led-matrix checkout --detach e2570789feeea77fbe24a36dd7aaefa496e13d3d
make -C .build/rpi-rgb-led-matrix build-python \
  PYTHON="$PWD/.venv/bin/python" CYTHON="$PWD/.venv/bin/cython"
.venv/bin/python -m pip install --no-build-isolation ./.build/rpi-rgb-led-matrix/bindings/python
.venv/bin/python -c 'import rgbmatrix; print(rgbmatrix.__file__)'
```

The clone command expects `.build/rpi-rgb-led-matrix` not to exist. Neither
the source checkout nor the virtual environment is committed. This legacy
revision is pinned for compatibility, not asserted to be up to date; review
its maintenance and security before relying on it.
