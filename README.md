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
- Choose a font from the **Font** dropdown for text layers, Flip clock digits, and Ocean or
  Amber dial numerals. **Silkscreen** and **Press Start 2P** are pixel-style
  fonts. **Barlow Condensed** fits narrow layouts and **IBM Plex Mono** has
  fixed-width characters. Their OFL notices are next to the files in
  `src/led_matrix/fonts/`. For a custom TrueType or OpenType font choose
  **Custom file** and browse for a file. Paths are relative to the layout.
  An unavailable custom font falls back to the built-in face.
- Set **Antialiasing** to **Pixel** to draw hard-edged text and shapes directly
  at panel resolution, or to **Smooth** to enable smoothing. For pixel fonts,
  start with an explicit size such as 8 or 16 px. The Text clock uses native
  font proportions in Pixel mode.
- Set **Display → Overrender resolution** to **128**, **256** or **512**
  (default). Smooth layers render at 1×, 2× or 4× and return to 128×128 for
  composition. At 128, Smooth text still uses grayscale font rasterization.
  Pixel layers, Life, photos and test patterns bypass overrendering.
  **Display → Downscale filter** selects BOX (default), Bilinear, Hamming,
  Bicubic, Lanczos or Nearest for the final reduction of overrendered layers.
  The visible Display layer controls the resolution, including in live sync.
- Enable **weather** and set latitude and longitude in its properties (default:
  Tübingen). It displays current temperature in Celsius and a weather icon.
  The simulator refreshes every 15 minutes, retries after a minute on failure,
  and keeps the last successful reading for that location until it closes.
  Before the first reading it shows `--°C`. PNG export fetches once per visible
  weather layer. Weather data by [Open-Meteo](https://open-meteo.com/).
- Enable **forecast** for a dated daily minimum/maximum in °C and a weather
  symbol. Choose today, tomorrow (default), or the following day at the
  configured coordinates. The provider returns dates in the location's time zone.
- Enable **tesseract** for a rotating 4D hypercube projected onto the display.
  Its full-screen layer starts disabled. Properties controls the rotation
  speed, line width and the colors and opacity of both cubes, their connecting
  edges and the background. Smooth edges use the Display overrender resolution.
- **life** simulates Conway's Game of Life. Enable the Life layer in the
  editor. The default layer fills the display and starts disabled. Dying cells
  fade out over 850 ms. Gliders and other patterns are added every five seconds,
  with immediate seeding when the board is empty. Set the cell size, generation
  interval, seed interval, glow duration and colors in Properties.
- Numeric properties use sliders with their units shown beside them. Color
  rows that support alpha have an inline opacity slider. Set **Dial face** to
  color the inside of any analog style, independently of the layer background.
- **clock** offers **Text**, **Segment** and **Flip** styles. When **Font size**
  is set to 0, the display uses the full width of its window. Segment and Flip
  use the available width and limit their height to the window or the selected
  size. Flip uses smooth digit outlines. Numeric formats such as `%H:%M` and
  `%H:%M:%S` support both styles. Other formats use Text.
- **Blink separators** controls the digital clock colons. By default they
  blink once per second. Turn it off for steady separators.
- Clock color rows have independent **Color** and **Opacity** controls.
  Segment has an inactive-segment color. Flip has separate colors for the upper
  flap, lower flap and seam. Analog styles expose the colors of their dial
  parts and hands. Enter `#RRGGBBAA` for a color with alpha, or `transparent`
  to hide a part. Analog color fields that show `auto` use the style palette.
- **analog** offers three **Style** options. **Classic** is the original dial
  and remains the default for existing layouts. **Ocean** uses four large
  numerals and turquoise accents. **Amber** uses twelve numerals with gold
  accents. Each style supports an optional seconds hand. The background setting
  controls the area around the dial for Ocean and Amber.
- **display** controls the complete output. Its position and bounds are ignored.
  Select it in the layer list. Switch Output to **test** for four numbered RGB
  and white quadrants, or select **test white**, **test red**, **test green**,
  or **test blue** for a solid full-screen image. Test patterns bypass layer
  rendering and still use the display brightness settings. Select **manual**
  brightness to keep the test image constant.
  **Panel rotation** rotates only the physical output clockwise in 90° steps;
  the editor and HTTP preview stay upright. Enable the display layer for this
  setting to take effect. For a panel displaying the image 90° counterclockwise,
  start with 90° clockwise and verify it on the hardware.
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

## Copy and restore the ledi checkout

From the local checkout, run `./copy_to_ledi.sh` to copy the current Python
source, `pyproject.toml`, `.gitignore` and `layout.json` to
`pi@ledi.local:~/led-matrix-panel`. Both scripts define `DEST_HOST` near the
top if the destination host needs to change.
This includes uncommitted local changes. It requires Python 3, SSH and rsync
locally, rsync on ledi, prompt-free SSH authentication, and an existing Git
checkout on ledi. Photo and font
files referenced by the layout (including files outside the checkout) are
copied to `.ledi-assets/`; only the copied layout is rewritten. Missing
referenced files stop the copy, even for hidden layers. The scripts do not
delete obsolete remote files or assets. Restart the application to load code
changes. Install or reinstall the project on ledi if dependencies change.

The copied `layout.json` is the fallback layout. An existing
`.receiver/layout.json` takes precedence in matrix mode; copying does not
replace receiver state or the virtual environment.

Run `./reset_ledi_to_git.sh` locally to inspect and, after typing `RESET`,
discard staged and unstaged tracked changes in the ledi checkout, restoring
its current local `HEAD`. It does not fetch or pull. Untracked and ignored
files are retained, so an untracked file can still block a future `git pull`;
inspect and resolve such files separately. The reset does not remove copied
assets or receiver state.

## Live sync to ledi

Install this project on both devices. On the Pi, start matrix output and its
receiver together from the repository root (no Tk required):

```sh
sudo .venv/bin/python -m led_matrix --output matrix
```

For an HTTP preview without hardware, use `--output receiver` instead. Matrix
mode initializes GPIO and then drops privileges to the user who invoked sudo
before starting the receiver. Run it from a non-root account; the receiver
directory and its contents must be writable by that account.

Start the Mac simulator (F5), press **E** and choose a **Live sync** mode.
Set the receiver HTTP port (default 8765) and check **Connect**. The editor
immediately publishes its layout. The simulator saves the last mode, host,
port and **Connect** checkbox in a local `.live-sync.json` beside the layout.
When **Connect** was checked, the simulator reconnects and publishes the loaded
layout on startup. Uncheck **Connect** before switching targets or to disable
autoconnect.

- **SSH tunnel** defaults to `pi@ledi`. The editor starts OpenSSH using your
  SSH configuration and key or agent. Verify that `ssh pi@ledi` works without
  prompts first. The connected status shows the local preview address.
  Disconnecting or closing the editor closes its tunnel.
- **Direct (LAN)** defaults to `127.0.0.1` for a receiver on the same machine
  or a manually forwarded port. For direct network access, start the receiver
  with `--output matrix --bind 0.0.0.0` (or `--output receiver` for preview only)
  and enter `ledi` or its IPv4 address
  in the editor. This exposes unauthenticated HTTP reads and writes to anyone
  who can reach the port. Use this mode only on a trusted network.
  Open `http://ledi:8765/` for the direct preview.

The editor samples edits about ten times per second, retries failed transfers
and periodically resends the current layout. Use one editor per receiver.
The receiver writes a separate `.receiver/layout.json` after two seconds of
inactivity, and reopens it at startup. Use `--receiver-dir` to change that
directory. If no receiver layout exists, matrix mode starts with `--layout`
(default `layout.json`) or the demo layout. **Save layout** saves the local file
separately. Disabling sync leaves the last received state active. Managed assets remain in the receiver
cache, including files referenced by hidden layers. The lux source stays on
the receiver at `ambient-lux.txt` inside its directory. Clocks, ticker phase
and weather updates run independently on each machine.

The API accepts raw files up to 32 MiB at
`PUT /assets/<sha256>` (check with `HEAD`), then a JSON snapshot up to
512 KiB at `PUT /layout`. Use `assets/<sha256>` for font and image paths,
and omit `lux_file`. Successful writes
return 204. `GET /frame.png` returns the unrotated current RGB frame. Matrix
mode sends the same frame to the panel, with the selected panel rotation. Its
options default to four 64 × 64 panels as a 2 × 2 arrangement. Use `--rows`, `--cols`, `--chain`
and `--parallel` to match verified panel wiring, and `--hardware-mapping` for
the adapter. The driver claims the GPIO pins, so stop other matrix processes
first. These defaults are a starting point for later hardware testing, not
confirmed wiring settings.

Matrix output renders into an off-screen buffer and swaps frames at VSync to
avoid drawing into the active frame. This may reduce tearing; it does not
guarantee flicker-free output if panel timing, wiring or power are unsuitable.

If moving streaks or noise remain, tune the driver timing (all optional, library
defaults otherwise): `--gpio-slowdown 2` (up to 4), `--pwm-bits 8`,
`--pwm-lsb-ns 200`, `--refresh-limit 120` and `--no-hardware-pulse`. Change one
option at a time, for example:

```sh
sudo .venv/bin/python -m led_matrix --output matrix --bind 0.0.0.0 --gpio-slowdown 3
```

## What the previous setup shows

The Pi is a Raspberry Pi 3 Model B Plus, now running Debian 13 with Python 3.13.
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

Debian may require its `python3-venv` package for the first command. On the
Pi's former Debian 11 installation it was unavailable. For a fresh environment
on Python 3.9, the following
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

The `rgbmatrix` binding comes from the upstream C++ library. Install its
Python 3.11+ package from the pinned upstream revision into the Pi's virtual
environment. The build needs Git, a C++ compiler, Python development headers
and internet access:

```sh
CMAKE_BUILD_PARALLEL_LEVEL=2 .venv/bin/python -m pip install \
  'rgbmatrix @ git+https://github.com/hzeller/rpi-rgb-led-matrix.git@faa35bb36e7bccee78dd8b433216f172d4a1a2d2'
.venv/bin/python -c 'import rgbmatrix.core; print(rgbmatrix.core.__file__)'
```

This was built and imported on the Pi with Python 3.13, independently of
`/opt`. A binding compiled for an older Python version cannot be reused after a
Python upgrade; reinstall it in the active environment. Importing the binding
does not test GPIO access, panel configuration or the display.
