# LED Matrix Panel

Scroll [wise sayings in five languages](#wise-sayings) over a rotating
[art gallery](#art-gallery), build a clock that looks back at you or create
a weather dashboard. Arrange layers in a browser or the Python desktop
editor and preview them without hardware. Send the layout to a Raspberry Pi
with [Live Sync](#live-sync) or the [HTTP API](docs/http-api.md). The Pi keeps
rendering the scene after you close the editor.

## Live preview: editor and hardware

<p align="center">
  <a href="previews/readme/example-editor.jpg"><img src="previews/readme/example-editor.jpg" width="49%" alt="Desktop editor with the clock preview, layer list and display controls"></a>
  <a href="previews/readme/eyes-clock.gif"><img src="previews/readme/eyes-clock.gif" width="24%" alt="Simulated clock with eyes that blink and look around, the date and a rain forecast"></a>
  <a href="previews/readme/example-panel.jpg"><img src="previews/readme/example-panel.jpg" width="23%" alt="The clock running on four 64 × 64 HUB75 panels arranged in a square"></a>
</p>

The [clock layout](examples/eyes-clock.json) combines animated eyes, the time,
the date and two weather widgets on a 128 × 128 canvas. The simulator and
the Pi use the same renderer.

**Thanks to Henner Zeller, Marc Merlin and the
[rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix) contributors.**
Their library drives the four 64 × 64 HUB75 panels shown here. Its Python
bindings let our [frame driver](src/rgb_frame_driver/README.md) swap frames
between refresh cycles while the library keeps scanning the LEDs.
For intermittent flicker on the physical panel, see the
[optimized Raspberry Pi kernel](#reducing-panel-flicker).

## Wise sayings

<p align="center">
  <a href="previews/readme/sayings-clock-de.gif"><img src="previews/readme/sayings-clock-de.gif" width="44%" alt="A German saying by H. G. Wells scrolls over a gallery of space scenes with a digital clock"></a>
  <a href="previews/readme/sayings-clock-en.gif"><img src="previews/readme/sayings-clock-en.gif" width="44%" alt="An English line by Lewis Carroll scrolls over a moonlit rooftop and other gallery images"></a>
</p>

The [Sayings Clock](examples/sayings-clock.json) keeps the time in the corner
while each saying and its credit scroll across the gallery twice. The ticker
background fades in and out over one second, leaving the artwork clear for
11 seconds between sayings. The two loops show German and English excerpts
with handpicked images from the built-in gallery.

In **Text Ticker**, choose **Source → Wise sayings** and check any combination of **Deutsch**,
**English**, **Español**, **Français** and **Italiano**. Each shuffled round
shows all **280 sayings** once. The next round gives each saying a turn in
another selected language.

Try the layout locally with the same timing and a new image every six seconds.

```sh
./start.sh web --layout examples/sayings-clock.json --receiver-dir .receiver/sayings-clock
```

Open the [web editor](http://127.0.0.1:8765/editor) to adjust the
[ticker settings](docs/layer-settings.md#ticker). To add your own sayings,
edit the [plain text files](docs/ticker-sources.md#editing-the-catalogs).

## Quick start

With Python 3.9 or newer, try the animated clock on your computer.

```sh
./start.sh web --layout examples/eyes-clock.json \
  --receiver-dir .receiver/eyes-clock
```

Open [the web editor](http://127.0.0.1:8765/editor) to move the eyes, change
the clock style or set the weather location. The example saves edits separately
from your usual layouts. Stop the server with Ctrl+C.

The first run creates or reuses `.venv` and installs
the project in editable mode. Later starts skip pip unless `pyproject.toml`
changes or required imports fail. Set `PYTHON` to choose the interpreter for
a new environment.

| Command | Result |
| --- | --- |
| `./start.sh` | Local web editor and preview, with saved sets in `.receiver/web` |
| `./start.sh web --port 9000` | Web editor on a different port |
| `./start.sh desktop` | Desktop editor with Tk |
| `./start.sh png --png preview.png` | Render one PNG and exit |
| `./start.sh matrix` | Pi hardware and web editor on the LAN, with manual state in `.receiver` |
| `./setup.sh` or `./setup.sh matrix` | Install dependencies without starting the app |

Run the scripts as your regular user. Matrix mode requires the
[driver build prerequisites](#matrix-driver) and uses sudo only to launch
the hardware supervisor. If systemd already runs the panel, use
`sudo systemctl restart led-matrix.service` instead. Additional application
options follow the mode, for example `./start.sh desktop --layout examples/weather-dashboard.json`.

## License

Copyright © 2026 Thomas Welsch. The application and ESP32 firmware are free
for private hobby projects and other uses permitted by the
[PolyForm Noncommercial License 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0).
You may modify and share the software under those terms. See [LICENSE](LICENSE)
for the required notice.

For commercial use outside those terms, such as selling displays with this
software preinstalled, [contact Thomas Welsch](https://github.com/ttww/led-matrix-panel/issues)
to arrange a separate license. Please keep confidential details out of public issues.

The [standalone RGB frame driver](src/rgb_frame_driver/README.md) is licensed
separately under [GPL-2.0-or-later](src/rgb_frame_driver/COPYING).
The separately installed [matrix library](https://github.com/hzeller/rpi-rgb-led-matrix)
is GPL-2.0-or-later. The bundled fonts retain their own [licenses](src/led_matrix/fonts).
Before distributing a complete device or system image, review the GPL obligations
for the combined software.

## Documentation

- [Operating modes](docs/operation.md) covers local preview, Live Sync to a Pi,
  and standalone matrix operation, with a diagram and setup for each.
- [HTTP API](docs/http-api.md) lists the preview, asset, layout, and hardware
  endpoints, with request examples and response codes.
- [Layer settings](docs/layer-settings.md) lists each module's accepted settings,
  value ranges, and defaults.

## Installation

Requires Python 3.9 or newer. The desktop editor also requires Tk; check its
availability with `python3 -m tkinter`. On Debian-based systems, install
`python3-venv` and `python3-tk` if needed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m led_matrix
```

For Raspberry Pi hardware output, also install the [matrix driver](#matrix-driver).

## Display examples

Supported modules include digital and analog clocks, date, current weather,
forecast, photos, scrolling text, animated eyes, a rotating 4D hypercube,
Mandelbrot and Conway's Game of Life. Layers have configurable position, size,
order and colors.

![Layer composition, Ocean analog clock and 4D hypercube projection](previews/readme/hero.png)

![Analog styles: Classic, Ocean and Amber. Digital styles: Text, Segment and Flip.](previews/readme/clock-styles.png)

### Art gallery

<a href="previews/matrix-overview.jpg">
  <img src="previews/matrix-overview-small.jpg" width="360" alt="Overview of all matrix scenes and artworks. Open the full-resolution image.">
</a>

[Download the full matrix overview (JPEG, 51 MB)](previews/matrix-overview.jpg)
with 36 scene previews and 420 artworks from 40 categories.

Search the [artwork catalog](docs/artwork-catalog.md) by category, title or
subject before adding a new image. Include a short description in the catalog
for each new motif. Select **M.C. Escher** for optical illusions and tilings,
**Dali** for surreal landscapes or **Science** for illustrations of natural
phenomena and scientific instruments. **National Landmarks** includes the
Eiffel Tower, Sydney Opera House and Hamburg’s Elbphilharmonie. Try
**Blacklight** or **Silhouettes** for strong contrast on the matrix.

New ART masters use **2048 × 2048 px** square PNGs. Run
`./scripts/export_artwork.sh` with ImageMagick 7 to export the complete
collection to `build/Art-2048x2048/`. Older 512 px assets are enlarged with
Lanczos, preserving their framing. The export stays off the Pi.

The **Gallery** layer combines **My Photos** with the built-in artwork.
In both editors, use **+ Add** to select several images at once. The browser
uploads the files to the receiver. The desktop editor references local images
and transfers them during live sync. **Manage** lets you remove photos from
this layer without deleting the original files or other layouts' copies.

Both editors show the current Gallery title and its **Style** or **Theme**
as the image changes. With a receiver connected, the caption keeps updating
even when **Live preview** is off. Personal photos use their number in
**My Photos**.

- Check **All Artwork** for the full catalog, or expand **Art Styles** and
  **Themes** to mix individual collections. **Only** selects one collection
  and clears the others. **My Photos** has its own check box.
- Choose **Single Image** and pick a thumbnail from the selected collections.
  In the desktop editor, **Choose single image…** opens the picker.
- **Slideshow** plays in order. **Random → By image** mixes all selected
  images in one shuffled queue. **Random → By collection** gives each
  nonempty collection one turn per round. Select **My Photos** and **All
  Artwork** for an alternating mix. **Time per image** defaults to 10 seconds.

Older Art and Photo layers open as Gallery layers. A hidden standard Photo
layer beside the standard Art layer contributes its file to **My Photos**
without enabling it. This combined layer uses Art's position, size and image
settings. Two visible layers retain their separate positions and settings.
Saving writes the new [Gallery settings](docs/layer-settings.md#gallery).

![Six Gallery examples: a Waterhouse-inspired portrait, an ukiyo-e wave, an Art Deco skyline, a Cubist still life, the fantasy tower Orthanc, and a ringed planet](previews/readme/art-styles.png)

![Four images per row from Wildlife, Ocean, Travel, Neon City and Stained Glass](previews/readme/art-themes.png)

### Mandelbrot zoom

The **Mandelbrot** layer zooms into four regions in turn. These frames show the
overview, branching filaments, and a double spiral from the same animation.

![Mandelbrot overview, branching filaments at 8,192×, and a close-up of a double spiral](previews/readme/mandelbrot-tour.png)

### Animated scenes and weather

![Conway's Game of Life, artificial eyes and natural eyes](previews/readme/possibilities.png)

![Animated Christmas, Easter, spring, New Year's Eve and Halloween scenes](previews/readme/seasonal.gif)

![128 × 128 weather dashboard with date, time, current weather and a four-day forecast](previews/readme/weather-dashboard.png)

Try the [weather dashboard layout](examples/weather-dashboard.json):

```sh
.venv/bin/python -m led_matrix --layout examples/weather-dashboard.json
```

Choose **Retro Runner** under **Seasonal Scenes → Style** for a running fox,
scrolling hills and colorful pipes. **Animation** and **Animation speed**
control playback.

![Pixel-art fox running through a scrolling landscape with colorful pipes](previews/readme/retro-runner.gif)

Figures show native 128 × 128 simulator frames enlarged using nearest-neighbor
scaling. Weather values are fixed examples. Regenerate the figures with:

```sh
.venv/bin/python scripts/render_readme.py
```

## Image layer examples

Two generated illustrations are also available directly under **Seasonal Scenes →
Style** as **Weihnachtsmannschlitten** and **Weihnachtszimmer**. Enable the
layer and place it above other visible layers to display the selected scene.
Restart the editor after updating the application to refresh the style menu.
Alternatively, add either file to **Gallery → My Photos**. Both images
are square and can fill the display or a smaller photo region.

| Santa's sleigh | Room with a Christmas tree |
| --- | --- |
| ![Santa Claus riding a sleigh pulled by reindeer through the snow](examples/images/santa-sleigh.png) | ![Living room with a decorated Christmas tree and a snowy view through the window](examples/images/christmas-room.png) |

Gallery scales these source images to its configured pixel dimensions.

The seasonal styles add falling snow to the sleigh scene and twinkling tree
lights and snow outside the window to the room scene. Enable **Animation** in
the seasonal layer to play these effects. Gallery displays still images.

![Animated sleigh with snowfall and Christmas room with twinkling lights](previews/readme/christmas-images.gif)

## Web editor

Open [the web editor on ledi](http://ledi.local:8765/editor) when the matrix
service is running on your trusted LAN. Substitute your own receiver hostname
if needed. The existing [full-screen preview](http://ledi.local:8765/) stays
available at the root URL. Both pages use the same Python renderer. The editor
uses plain HTML, CSS and JavaScript and needs no additional dependencies.

To try the editor locally without Tk or a Raspberry Pi, run the following
command and open
[the local editor](http://127.0.0.1:8765/editor).

```sh
./start.sh
```

- Choose a set or copy one to experiment. Select a layer to edit its properties.
  The checkboxes control visibility. The list shows the front layer first.
- Switch off **Live preview** to stop requesting frames from this editor.
  The browser remembers the switch. Sensor readings, editing, the LED panel
  and separately opened full-screen views continue working.
- Drag a layer or its upper-left handle to move it. Drag the lower-right
  handle to resize, or enter exact pixel coordinates. **Revert** restores the
  selected layer to its state when selected.
- Click **Save** in the header or press **Ctrl+S** / **⌘S** to write all sets
  immediately to the receiver's layout file. **Saved** confirms the write.
- Changes go live automatically. **In sync** means the receiver accepted the
  layout. It saves to its own directory after two seconds of inactivity.
  A saved receiver layout takes precedence over the startup file. The editor
  leaves the original `layout.json` intact.
- Use **Hardware** in matrix mode to change driver settings. Anyone who can
  reach the port can control the display. Keep the port on a trusted network.

Disconnect desktop Live sync before switching to web editing. Updated clients
pause on conflicting edits. **Reload** in the browser discards the local draft
and reads the receiver again. Manually reconnecting the desktop editor replaces
the receiver layout with the desktop copy.

## Local simulator

Run `./start.sh desktop` from the project directory. Choose **Edit layout** to open the layout editor
and **Close editor** to return to the preview.
**Local browser…** opens the current editor frame on a local browser port.
Switch off **Live preview** to pause local rendering and hide the canvas.
An open local browser keeps its last frame. Live sync and receiver controls
stay active.
**Receiver browser…** appears below **Local browser…** when the receiver is
connected and opens its preview.
See the [three operating modes](docs/operation.md) for diagrams and setup.
Open [**Hardware…**](#hardware-profiles-and-systemd) beside the layout set
controls to configure the Pi's matrix driver.

The editor shows the display preview, layer list and properties of the selected
layer. The following screenshots use example layouts with live sync disconnected.

![Layout editor with a composed display, layer list and scrolling text properties](previews/readme/editor-layout.png)

The properties pane exposes module-specific settings. For an analog clock,
these include the dial style, font, antialiasing and colors of individual parts.

![Analog clock editor with Ocean style and dial color settings](previews/readme/editor-clock.png)

- Select a window on the preview or in the list. Drag its blinking top-left
  handle to move it, or the bottom-right handle to resize it in matrix pixels.
- Toggle visibility with the checkbox beside each layer. Select its name to move it.
- Enable [Gallery](#art-gallery) to display one image or cycle through
  a mix of your photos and the built-in artwork.
- In **Text Ticker**, choose [Wise sayings](#wise-sayings) and check one or
  more languages. Use **Plays per saying** (1–10) and
  **Pause between sayings** (0–600 seconds) to set
  the timing. For example, 3 plays and a 5-second pause scroll the same saying
  and credit three times, wait five seconds, then start the next saying.
  **Background fade** (0–5 seconds, default 1) fades the background in on
  the first pass and out on the last. The text keeps its configured opacity.
  During the pause, the layers below remain fully visible.
  **Custom text** restores your message.
- **Save layout** saves the active set. **Reload layout** discards current edits
  and restores the file. Closing the window discards unsaved edits.

Use the **Layout set** menu above the preview to switch between named layouts.
An existing layout opens as **Default**. **New copy…** saves the current
composition under a new name, and **Rename…** renames the selected set. Each
set has its own layer visibility, positions, sizes, order and module settings,
including the Display settings. When switching away from unsaved changes,
choose whether to save them, discard them or cancel the switch. The selected
set is restored at startup and published automatically when Live sync is connected.

Use `--layout PATH` to choose another layout. A missing file starts the demo.
The top-level `windows` array holds the active layout. When saved from the
editor, `active_set` names it and `sets` stores the other layouts by name.
Window order in each array is back to front. Add another window by copying
an entry and assigning a unique ID. Each entry has a module (`clock`, `date`, `weather`, `gallery`,
or `ticker`), integer pixel bounds, and a visibility flag. The ticker's
`content` is its message. Gallery paths in `settings.photos` are relative to the layout file, so
copy referenced photos alongside the layout when moving it to another device.

The **Properties** pane beside the layer list follows the selection. Drag the selected layer on the preview to reposition it while editing. Missing keys
use module defaults. Valid edits update the preview immediately. **Revert edits** restores values from when the layer was selected, and **Save layout** writes them to disk. Built-in modules missing from an older layout appear as unchecked layers.

- Gallery supports **fit** (whole image), **fill** (center crop), **auto**
  (fit with optional artwork variants) and **stretch**, plus centered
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
- Enable **Display** and choose **Preview resolution** for the browser and
  PNG exports. Sizes range from 128 × 128 (default) to 1024 × 1024 in steps
  of 128, with an additional 2048 × 2048 option. Layout coordinates stay on the original 128 × 128 grid. Higher
  resolutions cost more CPU and network bandwidth. The panel driver still
  receives a native 128 × 128 frame. The receiver targets 25 frames per second
  and skips duplicate panel transfers. Larger browser previews render on request
  using the same clock, weather and animation state. Unchanged images reuse
  the cached PNG and browser clients receive a 304 response.
- **Smoothing target** (default 256) sets the upper limit for extra sampling.
  Smooth layers use the largest whole multiple of the preview size that fits,
  with a minimum of 1×. For example, a 512 preview with a 1024 target uses 2×.
  Pixel layers, Life, photos and test patterns bypass supersampling.
  Above 128 × 128, **Smooth** draws weather icons at the requested size and
  substitutes Barlow Condensed for Silkscreen and Press Start 2P (IBM Plex Mono
  for digital clocks). Choose **Pixel** to preserve the original pixel designs.
  Custom fonts and saved font settings are unchanged.
  **Display → Downscale filter** selects BOX, Bilinear, Hamming,
  Bicubic, Lanczos (default) or Nearest for the final reduction of overrendered layers.
  **Gallery** also uses this filter when shrinking images to fit
  or fill a window, independently of the overrender resolution.
  Gallery keeps a 32 MiB LRU cache of resized images and preloads the
  next slide in the background. Clocks, dates and weather reuse rendered tiles
  until their inputs or visible backgrounds change. Frames are composited in full.
  The visible Display layer controls the resolution, including in live sync.
- Enable **weather** and set latitude and longitude in its properties (default:
  Tübingen). **Compact** displays the current temperature in Celsius and a weather
  icon. **Dashboard** adds a large weather icon and today's high and low.
  The simulator refreshes every 15 minutes, retries after a minute on failure,
  and keeps the last successful reading for that location until it closes.
  Missing readings are shown as dashes. Weather data by [Open-Meteo](https://open-meteo.com/).
- Enable **forecast** and choose **Single day** or **Four days**. **Start day**
  selects today, tomorrow (default), or the following day. The four-day strip
  includes weekday labels in English or German, weather icons and high/low
  temperatures. Both styles have configurable high and low colors. The four-day
  strip also has a divider color for its columns.
  The provider returns dates in the location's time zone.
- Enable **Eyes** for one or two animated eyes. **Echt** draws an iris,
  reflections and eyelids. **Künstlich** draws a glowing robotic lens.
  **Mordor** draws a fiery iris with a slit pupil and a flickering rim.
  **Schneckenaugen** puts blinking eyes on flexible stalks.
  **Blink** and **Random gaze** are enabled by default and can be toggled
  independently. Paired eyes follow the same gaze and blink together.
  **Eye height** sets how much of the layer height the eyes occupy. At 0,
  the height is automatic and depends on the number of eyes.
- Enable **Tesseract** for a rotating 4D hypercube projected onto the display.
  Its full-screen layer starts disabled. Properties controls the rotation
  speed, line width and the colors and opacity of both cubes, their connecting
  edges and the background. Smooth edges use the Display overrender resolution.
- Enable **Mandelbrot** to tour four regions of the fractal at up to 8,192×
  magnification. **Zoom speed** controls the animation. At 0%, the view stays
  on the full set.
- Enable **Seasonal Scenes** and choose **Style** to switch between Christmas, Easter,
  spring, New Year's Eve, Halloween, **Weihnachtsmannschlitten** and
  **Weihnachtszimmer**. The sleigh scene has falling snow; the room has
  twinkling tree lights and snow outside the window. **Animation** freezes the scene when
  unchecked. **Animation speed** controls the motion relative to normal speed.
  The artwork is drawn at 128 × 128, scales to fit smaller windows and uses
  the layer background around the square scene.
- **Game of Life** simulates Conway's cellular automaton. Enable the layer in the
  editor. The default layer fills the display and starts disabled. Dying cells
  fade out over 850 ms. Gliders and other patterns are added every five seconds,
  with immediate seeding when the board is empty. Set the cell size, generation
  interval, seed interval, glow duration and colors in Properties.
- Numeric properties use sliders with their units shown beside them. Color
  rows that support alpha have an inline opacity slider. Set **Dial face** to
  color the inside of any analog style, independently of the layer background.
- **Clock-Digital** offers **Text**, **Segment** and **Flip** styles. When **Font size**
  is set to 0, the display uses the full width of its window. Segment also
  fills the available height. Set **Background padding** to 0 to place the
  digits flush with the bottom edge. A smaller **Font size** limits the
  height of Segment and Flip digits. Flip defaults to Barlow Condensed
  when no font is set. Numeric formats such as `%H:%M` and
  `%H:%M:%S` support both styles. Other formats use Text.
- **Blink separators** controls the digital clock colons. By default they
  blink once per second. In Segment style, the dots show the inactive segment
  color between blinks. Turn blinking off for steady separators.
- Clock color rows have independent **Color** and **Opacity** controls.
  Segment has an inactive-segment color and a **DIM** slider. Set DIM to 0%
  for the configured inactive color or to 100% to hide inactive segments.
  Flip has separate colors for the upper and lower flaps. The thin seam
  crosses the digits. Adjust **Flap seam** opacity to soften or hide it. Analog styles expose the colors of their dial
  parts and hands. Enter `#RRGGBBAA` for a color with alpha, or `transparent`
  to hide a part. Analog color fields that show `auto` use the style palette.
- **Clock-Analog** offers three **Style** options. **Classic** is the original dial
  and remains the default for existing layouts. **Ocean** uses four large
  numerals and turquoise accents. **Amber** uses twelve numerals with gold
  accents. Each style supports an optional seconds hand. The background setting
  controls the area around the dial for Ocean and Amber.
- **Display** controls the complete output. Its position and bounds are ignored.
  Select it in the layer list. Switch Output to **test** for four numbered RGB
  and white quadrants, or select **test white**, **test red**, **test green**,
  or **test blue** for a solid full-screen image. Test patterns bypass layer
  rendering and still use the display brightness settings. Select **manual**
  brightness to keep the test image constant.
  **Contrast** and **Color saturation** adjust the composed layout from 0% to
  200%. Both default to 100%. At 0% saturation the layout is grayscale.
  Test patterns retain their diagnostic colors.
  **Panel rotation** rotates only the physical output clockwise in 90° steps;
  the editor and HTTP preview stay upright. Enable the display layer for this
  setting to take effect. For a panel displaying the image 90° counterclockwise,
  start with 90° clockwise and verify it on the hardware.
  Manual sets a fixed percentage. Solar estimates daylight from the UTC instant
  and coordinates, rising from minimum at −6° solar elevation to maximum at 20°.
  **Lux** uses the live ESP32 reading, then the configured lux file (checked
  once per second), then solar if neither is available. The default logarithmic
  curve runs from the automatic minimum at zero lux to the maximum at the
  full-lux threshold.
  To calibrate a layout set, enable **Display**, choose **lux** under
  **Brightness source** and move the **Brightness at … lx** slider.
  Each drag sets one point at the light level shown when you started.
  Adjusting the same reading again updates that point. **Undo** reverses
  the last curve edit. Repeat in different light to enable automatic dimming.
  One point sets a constant brightness.
  With two or more points, the panel interpolates linearly in lux and holds
  the nearest endpoint outside the calibrated range. For example, 10 lx at
  20% and 50 lx at 60% give 40% at 30 lx. The points set absolute percentages.
  Open **Lux curve** and select a point to highlight its row. Drag left or
  right to change lux and up or down to change brightness. Points stop
  before their neighbors. In the browser, you can also edit both values in
  the highlighted row or click **Remove** there to delete that point.
  Use **Set point** to add an exact pair. Removing all points restores the
  default curve. Save the layout to keep your calibration.
  Under **Sensor settings**, minimum and maximum still apply to the solar
  fallback. **Lux smoothing** sets the time to cover about 95% of a brightness change
  in either direction (default 5 seconds, 0 for immediate changes). It also
  smooths transitions to and from fallback sources. The first frame and edits
  to curve points take effect immediately. **Target** shows the mapped
  brightness and **Now** shows the smoothed percentage applied to RGB values
  before the separate driver brightness setting.
- **Pi Status** shows the receiver's CPU temperature, VC4 core voltage, CPU
  and RAM usage, free space on the root filesystem, and power/throttle
  status. Select the **Pi Status** layout set for the LED dashboard, or
  enable the layer in another set. Live values also appear below the web
  editor preview and in the desktop display controls.
- Clock and date support German or English names. For example, use
  `%A, %d. %B` for full names or `%a, %d. %b` for abbreviations.
  Supported tokens include `%Y %y %m %d %H %I %M %S %p` and `%%`.
- The editor lists front layers first. **Up** and **Down** move the
  selected window one layer per click. A transparent background reveals lower
  layers. The saved JSON array retains its back-to-front ordering.

For a single frame at the selected preview resolution without a GUI, run:

```sh
.venv/bin/python -m led_matrix --output png --png preview.png
```

The simulator, PNG output and matrix driver share `render()`, which returns a
Pillow RGB image. Editor handles are drawn separately in the desktop preview.

## Live sync

Install this project on both devices. On the Pi, start matrix output and its
receiver together from the repository root (no Tk required):

```sh
sudo .venv/bin/python -m led_matrix --output matrix
```

For a separate HTTP receiver without hardware, use `--output receiver`.
Matrix mode starts the HTTP receiver with the invoking user's privileges and
initializes GPIO in a separate driver process. The receiver directory and
its contents must be writable by that account.

Start the desktop simulator with `.venv/bin/python -m led_matrix`, click
**Edit layout** and choose a **Live sync** mode.
Set the receiver HTTP port (default 8765) and check **Connect**. The editor
immediately publishes its layout. The simulator saves the last mode, host,
port and **Connect** checkbox in a local `.live-sync.json` beside the layout.
When **Connect** was checked, the simulator reconnects on startup. It pauses
if the receiver already has a different nonempty layout. Uncheck **Connect** before switching targets or to disable
autoconnect.

- **SSH tunnel**: set Host to your Raspberry Pi's SSH destination, for example
  `user@raspberrypi.local`. The editor starts OpenSSH using your SSH configuration
  and key or agent. Verify that SSH connects without prompts first. The connected
  status shows the local preview address. Disconnecting or closing the editor
  closes its tunnel.
- **Direct (LAN)** defaults to `127.0.0.1` for a receiver on the same machine
  or a manually forwarded port. For direct network access, start the receiver
  with `--output matrix --bind 0.0.0.0` (or `--output receiver` for preview only)
  and enter the receiver hostname or IPv4 address
  in the editor. This exposes unauthenticated HTTP reads and writes to anyone
  who can reach the port. Use this mode only on a trusted network.
  Open `http://<receiver-host>:8765/` for the direct preview.

The editor samples edits about ten times per second, retries failed transfers
and periodically resends the scene collection. Live sync and `copy_to_ledi.sh`
send all named sets and their referenced assets. Use one editor per receiver.
The receiver writes a separate `.receiver/layout.json` after two seconds of
inactivity, and reopens it at startup. Use `--receiver-dir` to change that
directory. If no receiver layout exists, matrix mode starts with `--layout`
(default `layout.json`) or the demo layout. **Save layout** saves the local file
separately. Disabling sync leaves the last received state active. Managed assets remain in the receiver
cache, including files referenced by hidden layers. Lux comes from the receiver's
optional VEML7700 or its local `ambient-lux.txt`. Clocks, ticker phase
and weather updates run independently on each machine.

The controls below the preview can test scene and power buttons and show physical
presses and light readings. **Hardware…** shows the configured ESP32 serial port.
Set the input pins in [platformio.ini](esp32-inputs/platformio.ini) and follow
the [PlatformIO installation and flashing instructions for ledi](esp32-inputs/README.md#build-and-flash-on-ledi).

> [!WARNING]
> **Select the matching diagram and firmware.** The default is now the
> [Waveshare C3-Zero](esp32-inputs/README.md#waveshare-esp32-c3-zero-perfboard).
> The [SuperMini](esp32-inputs/README.md#esp32-c3-supermini-perfboard) requires
> `-e esp32-c3-supermini` and a different socket. [Check 5V and 3V3 against GND
> with USB-C power](esp32-inputs/README.md#check-the-board-before-mounting)
> before mounting the module.

Use the [ESP32 input controller](esp32-inputs/README.md) to connect the VEML7700
and scene and power buttons over one USB serial port. Matrix mode automatically
detects a single native Espressif USB device (`303a:1001`). The normal install
includes pyserial. See [serial port overrides and disabling detection](esp32-inputs/README.md#configure-the-matrix-receiver)
for other USB adapters or multiple boards.

With three HUB75 outputs
active, the Joy-IT RB-MatrixCtrl uses all regular Raspberry Pi GPIOs, including
GPIO 2 and 3 for the third output. Moving the inputs to the ESP32 keeps the
matrix wiring available for all three outputs and leaves room for a future
IR receiver on the ESP32.

The [HTTP API reference](docs/http-api.md) lists all preview, asset, layout and
hardware endpoints, with request formats, examples and status codes.
Matrix mode sends the rendered frame to the panel with the selected panel
rotation. Its options default to four 64 × 64 panels as a 2 × 2 arrangement.
Use `--rows`, `--cols`, `--chain`
and `--parallel` to match verified panel wiring, and `--hardware-mapping` for
the adapter. The driver claims the GPIO pins, so stop other matrix processes
first. These defaults are a starting point for later hardware testing, not
confirmed wiring settings.

### Panel scan rate

Matrix output renders into an off-screen buffer and swaps frames at VSync to
avoid drawing into the active frame. The driver repeatedly scans the active
frame even while the renderer has no new image. **Panel scan limit (Hz)**
(`--refresh-limit`) caps those physical scans, including for static images.
At 24 Hz the panel scans only once every 42 ms, which makes even a still
image flicker. Use 0 to measure the scan rate with the current panel timings.
A cap just below the rates the driver can sustain keeps scan intervals more
consistent. Shorter PWM pulses can raise the achievable rate at the cost of
brightness. See the [driver's refresh calibration guide](https://github.com/hzeller/rpi-rgb-led-matrix/blob/faa35bb36e7bccee78dd8b433216f172d4a1a2d2/README.md#misc-options).

If the panel still flickers intermittently at a stable scan rate, see
[Reducing panel flicker](#reducing-panel-flicker).

If moving streaks or noise remain, tune the driver timing (all optional, library
defaults otherwise): `--gpio-slowdown 2` (up to 4), `--pwm-bits 8`,
`--pwm-lsb-ns 200`, `--refresh-limit 120` and `--no-hardware-pulse`. Change one
option at a time, for example:

```sh
sudo .venv/bin/python -m led_matrix --output matrix --bind 0.0.0.0 --gpio-slowdown 3
```

## Hardware profiles and systemd

In the desktop editor, click **Edit layout** and choose **Hardware…** beside the layout
set controls. The panel loads the last selected Pi automatically. Enter a
different receiver address such as `ledi.local:8765` and click **Load** to
connect to it. On reopening, the
editor restores its cached values and any unapplied changes from
`.hardware-ui.json` beside the layout. Click **Save and restart driver** to
store those changes on the Pi. Hover over a field or label to see the equivalent command-line option
and a short explanation. The source column shows the value passed on the
command line or the default. **Profile** marks a saved override and **Edited**
marks a pending change. **Reset** on a row removes its override so the
command-line value or default takes effect after saving. Choose
**Save and restart driver** to apply changes. The JSON file stores overrides only.
The profile belongs to that Pi and stays independent of the selected layout set.

![Hardware panel with the startup defaults before loading the Pi profile](previews/readme/hardware-panel.png)

The screenshot shows an earlier version of the panel. The target field is now
**Receiver host:port**.

The panel uses the same HTTP port as Live sync and the preview. In matrix mode,
`GET /hardware` returns the effective profile and its sources. To apply a
profile, send its overrides as a JSON object to `PUT /hardware`. There is no
login or API key. The regular manual start command
`sudo .venv/bin/python -m led_matrix --output matrix --bind 0.0.0.0`
enables hardware control automatically on the Pi and saves its hardware
overrides in `/var/lib/led-matrix-manual-<UID>/hardware.json`. The systemd
service shares this profile when you launch manually with sudo as `pi`.
Without a saved profile, the driver uses its built-in defaults.

Matrix mode runs a supervisor, an unprivileged HTTP receiver and a separate
[LED driver process](src/rgb_frame_driver/README.md). The receiver writes
the latest RGB frame to shared memory and signals the driver through a pipe.
The driver waits for updates without polling. Changing the hardware profile restarts the driver alone. Live sync and
the HTTP preview keep running while the panel briefly goes dark.

The defaults match four 64 × 64 panels on two chains.
Use `--hardware-config PATH` to select a separate, existing JSON profile. Values in the file override the equivalent command-line
settings. Optional keys are `pixel_mapper_config`, `multiplexing`,
`row_address_type`, `scan_mode`, `panel_type`, `gpio_slowdown`, `pwm_bits`,
`pwm_lsb_nanoseconds`, `limit_refresh_rate_hz` and `disable_hardware_pulsing`.
The driver reports the mapped canvas size in the log. Layouts continue to use
a 128 × 128 coordinate space and are scaled to the physical canvas.

For a manual launch, send `SIGHUP` to the matrix supervisor after editing the
profile. Under systemd, use `systemctl reload` as shown below. The reload request
is asynchronous. Check the log for **Hardware profile applied** or for a
failure message. A rejected profile leaves the previous configuration active.
If the worker cannot initialize with the new profile, the supervisor tries
the previous configuration again.

### Install the systemd service on the Pi

The service runs directly from `/home/pi/led-matrix-panel`. The supervisor
starts as root and runs the receiver as `pi`. Only trusted administrators
should have write access to the checkout and its virtual environment.

For a new checkout, run these commands as `pi`:

```sh
cd /home/pi/led-matrix-panel
./setup.sh matrix
```

This includes the [matrix driver](#matrix-driver).
Stop any manually launched matrix process and follow the
[systemd installation instructions](deploy/systemd/HOWTO.md#install-or-update-the-unit).

The service listens on port 8765 on all IPv4 interfaces. Select **Direct (LAN)**
in the editor and enter the Pi's address. Layouts and uploaded assets
persist under `/var/lib/led-matrix-pi/receiver`.

```sh
sudoedit "/var/lib/led-matrix-manual-$(id -u pi)/hardware.json"
sudo systemctl reload led-matrix.service
```

After running `./copy_to_ledi.sh` on your development machine, run
`sudo systemctl restart led-matrix.service` on the Pi to load updated code.
Reinstall the unit only when the service file changes.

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

Reinstall the binding in the active environment after upgrading Python.
Importing the binding does not test GPIO access or panel configuration. Verify
the panel dimensions, wiring, orientation, GPIO mapping, scan mode and power
supply before starting hardware output.

### Reducing panel flicker

If the panel flickers even on a still image, check the power supply and
[panel scan rate](#panel-scan-rate) first. For intermittent flicker under load,
the [rpi-rgb-led-matrix optimized kernel guide](https://github.com/hzeller/rpi-rgb-led-matrix/blob/master/optimized-kernel/README.md)
explains how to reduce interruptions on the CPU core that refreshes the
display. Follow the instructions for your Pi model and OS version.

The reference panel runs a Raspberry Pi 3 Model B+ with a custom 64-bit
kernel, `6.18.67-v8-ledi1` (`kernel8-ledi1.img`), and CPU 3 isolated for
refresh. This build is specific to the reference panel. The application
installer leaves the kernel unchanged. To check a running Pi, use

```sh
uname -r
cat /sys/devices/system/cpu/isolated
```

## Adding a display module

Add the layer file in `src/led_matrix/modules/` and declare a `Module` with its
default window, editable fields, and a `render(tile, window, settings, context)`
function. Register it in `src/led_matrix/registry.py`.
The registry supplies the layout validator, demo
layout, editor and compositor. The render context provides time, asset location
and sampling settings. Weather data is supplied by the existing cache, and
stateful layers can keep per-window state in the context. Keep existing module
IDs and setting keys stable for saved layouts and Live Sync.
