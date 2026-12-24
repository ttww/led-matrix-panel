# LED Matrix Panel

Scroll [wise sayings in five languages](#wise-sayings) over a rotating
[art gallery](#art-gallery), build a clock that looks back at you or create
a weather dashboard. Arrange layers in the [web editor](#web-editor) on a
local receiver or directly on the Raspberry Pi. The Pi keeps
rendering the scene after you close the editor.

## Live preview and hardware

<p align="center">
  <a href="previews/readme/eyes-clock.gif"><img src="previews/readme/eyes-clock.gif" width="49%" alt="Simulated clock with eyes that blink and look around, the date and a rain forecast"></a>
  <a href="previews/readme/example-panel.jpg"><img src="previews/readme/example-panel.jpg" width="49%" alt="The clock running on four 64 × 64 HUB75 panels arranged in a square"></a>
</p>

The [clock layout](examples/eyes-clock.json) combines animated eyes, the time,
the date and two weather widgets on a 128 × 128 canvas. The local receiver and
the Pi use the same renderer.

**Thanks to Henner Zeller, Marc Merlin and the
[rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix) contributors.**
Their library drives the four 64 × 64 HUB75 panels shown here. Its Python
bindings let the [frame driver](src/rgb_frame_driver/README.md) swap frames
between refresh cycles while the library keeps scanning the LEDs.
The [panel timing reference](#reducing-panel-flicker) covers hardware PWM,
audio compatibility and diagnostic checks.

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
| `./start.sh room` | [Touchscreen alarm clock](docs/operation.md#touchscreen-alarm-clock) with a separate profile in `.receiver/room` |
| `./start.sh web --port 9000` | Web editor on a different port |
| `./start.sh png --png preview.png` | Render one PNG and exit |
| `./start.sh matrix` | Pi hardware and web editor on the LAN, with manual state in `.receiver` |
| `./setup.sh` or `./setup.sh matrix` | Install dependencies without starting the app |

Run the scripts as your regular user. Matrix mode requires the
[driver build prerequisites](#matrix-driver) and uses sudo only to launch
the hardware supervisor. If systemd already runs the panel, use
`sudo systemctl restart led-matrix.service` instead. Additional application
options follow the mode, for example `./start.sh web --layout examples/weather-dashboard.json`.

Try the room display with `./start.sh room`. Open the
[800 × 480 kiosk](http://127.0.0.1:8765/kiosk?width=800&height=480) and
[matching editor](http://127.0.0.1:8765/editor?width=800&height=480).
Tap the clock to switch between the bedside and night sets.
Change `width` and `height` in either URL to test other screens.
The editor and kiosk share a [layered web preview](docs/operation.md#layered-preview).
Move or resize a layer to preview it live on the selected receiver.
Release to apply the final layout.

To open the touchscreen kiosk from `ledi` on a separate Pi running Raspberry Pi OS
Lite, follow the [desktop-free kiosk setup](deploy/wecki-kiosk/HOWTO.md).

## Native Python touchscreen client

The [Python client](python-client/README.md) is the **smaller memory footprint
solution for 512 MB systems**, including the Raspberry Pi 3 Model A+.
It runs on Raspberry Pi OS Lite and draws locally using Pillow and SDL2/KMS.
On the Pi 3 A+, the client used [about 66% less RAM and swap combined](python-client/README.md#why-use-the-native-client-on-a-512-mb-pi)
than Chromium and Cage. It can start from the cached scene while LEDI is offline.
Choose a mirror of the current matrix scene or a room with its own remote
editor and alarm schedule. The [Chromium kiosk](deploy/wecki-kiosk/HOWTO.md)
and web editor remain available.

```mermaid
flowchart TD
    E[Web editor] --> L[LEDI server]
    L --> M[LED matrix]
    L <-->|WebSocket| W1[Bedroom alarm clock]
    L <-->|WebSocket| W2[Children's room clock]
    L <-->|WebSocket| W3[Kitchen display]
    L <--> HA[Home Assistant]
    L <-->|HTTP| K[Browser kiosk]
```

Each independent room uses a separate receiver profile on LEDI. Multiple
mirrors can follow the same profile. The diagram shows an example setup.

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

- [Operating modes](docs/operation.md) covers local preview and standalone Pi operation.
- [Automations](docs/automations.md) covers schedules, states, overlays and temporary overrides.
- [HTTP API](docs/http-api.md) lists the preview, asset, layout, and hardware
  endpoints, with request examples and response codes.
- [Layer settings](docs/layer-settings.md) lists each module's accepted settings,
  value ranges, and defaults.

## Installation

Requires Python 3.9 or newer. Install `python3-venv` if needed on Debian.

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

The square **2048 × 2048 PNG** masters live in [images/](images/). Keep
filenames stable, without resolution suffixes. The [JSON catalog](images/catalog.json)
defines titles, order, collections, subjects, pixel dimensions and SHA-256 hashes.

The 420 **3640 × 2048 PNG** landscape versions keep every pixel of the
2048 × 2048 master in the center. Only the side extensions (796 pixels
each) use the aligned, upscaled outpainting. This is the closest even
width to 16:9 at the original height. Each variant keeps the master's filename in a sibling `wide/`
directory, for example [Rose Arch](images/matrix-art/wide/01-rose-arch.png).
Both versions share one catalog entry, title and slideshow position.
See the [landscape overview](previews/art-landscape.jpg) in slideshow order
or try the [800 × 480 kiosk](http://ledi.local:8765/kiosk?width=800&height=480)
with **Gallery → Image mode → auto**.

For a new motif, add the PNG and a catalog entry with its relative `file`,
`id` (the path without `.png`), unique `title`, `category`, optional `style`
(required for `Art`) and `description`. Append new entries to preserve slide indices.
Run `python3 src/led_matrix/art_catalog.py --refresh` to update dimensions,
checksums and the searchable Markdown catalog. Run the same command without
`--refresh` to verify them. Seasonal scene sprites live in `images/seasonal/`
and are separate from Gallery.

The [offline upscaler](artwork-upscaler/README.md) used Real-ESRGAN x4plus
on the 512 px originals. These optional local inputs are ignored by Git.
[Restore them from Git history](artwork-upscaler/README.md#restore-the-originals)
only when repairing artwork, benchmarking or rebuilding masters.
Deployment verifies and transfers full masters. It excludes the archive,
models and caches. `./scripts/export_artwork.sh` copies the verified masters
unchanged to `build/Art-2048x2048/` for external use.

The **Gallery** layer combines **My Photos** with the built-in artwork.
Use **+ Add** to upload several images at once. **Manage** lets you remove photos from
this layer without deleting the original files or other layouts' copies.

The editor shows the current Gallery title and its **Style** or **Theme**
as the image changes. With a receiver connected, the caption keeps updating
even when **Live preview** is off. Personal photos use their number in
**My Photos**.

- Check **All Artwork** for the full catalog, or expand **Art Styles** and
  **Themes** to mix individual collections. **Only** selects one collection
  and clears the others. **My Photos** has its own check box.
- Choose **Single Image** and pick a thumbnail from the selected collections.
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

Figures show native 128 × 128 rendered frames enlarged using nearest-neighbor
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

To try the editor locally without a Raspberry Pi, run the following
command and open
[the local editor](http://127.0.0.1:8765/editor).

```sh
./start.sh
```

- Choose **Display** and pick a scene from **Shared scenes**. Each independent
  display keeps its own current and startup scene. **Room** selects independently.
  **Mirror** follows the matrix selection, including changes made from the mirror.
- Editing a scene changes it everywhere it is used. The toolbar lists other
  displays currently showing it. Use **+ Copy** before customizing it for one
  display. Switching scenes alone leaves the shared library untouched.
- **Power** and the readings below the preview belong to the selected display.
  **Displays** opens its hardware profile. The editor shows the upright layout
  before panel rotation, with width and height swapped for quarter turns.
- Choose a scene or copy one to experiment. Select a layer to edit its properties.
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
  layout. Receivers sharing a display registry also share `layout.json` and
  `assets/` beside it. Shared edits are committed immediately. A standalone
  receiver saves after two seconds of inactivity. The project startup file
  stays untouched.
- Use **Displays → LED matrix → Hardware** in matrix mode to change driver settings. Anyone who can
  reach the port can control the display. Keep the port on a trusted network.
- Configure [MQTT and Home Assistant](docs/automations.md#mqtt-and-home-assistant)
  under **Connections** to monitor values, trigger rules and feed a ticker.
- Open [**Sounds**](docs/automations.md#event-sounds) to choose the ALSA
  output, set quiet hours and import WAV or MP3 clips for **Play sound**.
  On the Raspberry Pi 3 B+, [analog audio conflicts with hardware PWM](#reducing-panel-flicker).
- Open [**Automations**](docs/automations.md) to create and simulate
  calendar, sun and sensor rules. Choose **Live overlay** or **Text overlay**,
  then [**Design overlay…**](docs/automations.md#design-overlays) to position
  and style the text. **Check triggers** previews the result locally.
  **Test on panel · 5s** runs draft actions on the display. **Save rules** applies changes on the receiver.
- **Reload** discards your local draft and reads the receiver again.
- The last set selected in the editor, by touch, by remote or with physical
  buttons stays selected for the session. After five minutes an active set
  rule can take priority. When it ends, the last selection returns.
  **Save** sets the startup scene for the current receiver and ends the timer.
- **+ Copy** creates an independent set. **Rename** changes its name.

## Layer settings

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

Use `--layout PATH` to choose another layout. A missing file starts the demo.
The top-level `windows` array holds the active layout. When saved from the
editor, `active_set` names it and `sets` stores the other layouts by name.
Window order in each array is back to front. Add another window by copying
an entry and assigning a unique ID. Each entry has a module (`clock`, `date`, `weather`, `gallery`,
or `ticker`), integer pixel bounds, and a visibility flag. The ticker's
`content` is its message. Gallery paths in `settings.photos` are relative to the layout file, so
copy referenced photos alongside the layout when moving it to another device.

- Gallery defaults to **auto** (select artwork for the window shape). It also
  supports **fit** (whole image), **fill** (center crop) and **stretch**, plus centered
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
- Open **Scene output** and choose **Preview resolution** for the browser and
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
  **Scene output → Downscale filter** selects BOX, Bilinear, Hamming,
  Bicubic, Lanczos (default) or Nearest for the final reduction of overrendered layers.
  **Gallery** also uses this filter when shrinking images to fit
  or fill a window, independently of the overrender resolution.
  Gallery prepares the next slide in the background as soon as the current
  one is drawn, including randomized playback. The receiver keeps resized
  images in a 32 MiB RAM cache and up to 512 MiB of PNGs in
  `<receiver-dir>/cache/images/`. Source content, window size, mode, zoom
  and filter distinguish cached variants. Disk copies and source hashes survive restarts.
  A small `.sha256` file per source lets the receiver reuse fitted images
  without rereading unchanged originals. Changes to the device, inode, size,
  mtime or ctime invalidate the hash. Clearing the cache removes hashes too.
  **Gallery → Image cache** shows usage, foreground hits and misses, and
  prefetch counts. **Prepare all** fills the disk cache for 128 × 128, fit,
  100% zoom and Lanczos. Upcoming slides take priority over that batch.
  **Clear cache** removes derived images and resets counters. Visible layers
  immediately start repopulating it. Clocks, dates and weather reuse rendered tiles
  until their inputs or visible backgrounds change. Frames are composited in full.
- Enable **weather** and set latitude and longitude in its properties (default:
  Tübingen). **Compact** displays the current temperature in Celsius and a weather
  icon. **Dashboard** adds a large weather icon and today's high and low.
  The receiver refreshes every 15 minutes, retries after a minute on failure,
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
- **Displays** lists the local matrix and registered native clients. Select a
  device to see its current source, physical size, light level, brightness
  and a scaled preview of its output. Changes apply live and save automatically.
  **Revert** restores the profile from when you selected the device.
  **Display on** controls only the selected device. Its power state survives
  restarts and switching between Mirror and Room. A touch on a dark screen
  wakes just that device. Both editors share the profile for a given client ID.
  For a client with its own room receiver, choose **Content source** to switch
  between **Mirror** and **Room** live. Room alarms play only in Room mode.
- **Scene output** controls rendering and the look of one layout set.
  Brightness, contrast and saturation multiply the device values. A 25% scene
  on a 60% display gives 15% brightness. Color adjustments cap at 200%.
  A normal scene uses 100% for each multiplier.
- When a receiver first opens a saved layout with Display layers, it saves
  a copy as `layout.before-displays.json` before migrating the layout.
  It keeps the startup rotation and test pattern. Set brightness once per
  device in **Displays**. The old per-set brightness curves are discarded.
  The bundled layout uses `deploy/displays.json` as its initial
  matrix profile. Subsequent deployments preserve the receiver's profiles.
- Under **Displays**, switch Output to **test** for four numbered RGB
  and white quadrants, or select **test white**, **test red**, **test green**,
  or **test blue** for a solid full-screen image. Test patterns bypass layer
  rendering and still use the display brightness settings. Select **manual**
  brightness to keep the test image constant.
  **Contrast** and **Color saturation** adjust the composed layout from 0% to
  200%. Both default to 100%. At 0% saturation the layout is grayscale.
  Test patterns retain their diagnostic colors.
  **Panel rotation** rotates the physical output clockwise in 90° steps.
  The scene editor stays upright. The device preview shows the rotation.
  For a panel displaying the image 90° counterclockwise,
  start with 90° clockwise and verify it on the hardware.
  Manual sets a fixed percentage. Solar estimates daylight from the UTC instant
  and coordinates, rising from minimum at −6° solar elevation to maximum at 20°.
  **Lux** uses the display's own sensor. The matrix prefers the ESP32 and
  falls back to `ambient-lux.txt` in the receiver directory. Native clients
  read their own local file. Missing readings use the solar estimate for
  brightness. The editor and rules see a missing lux value in that case.
  Each display reports light levels even in manual mode. The default logarithmic
  curve runs from the automatic minimum at zero lux to the maximum at the
  full-lux threshold.
  To calibrate a device, open **Displays**, choose **lux** under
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
  default curve. Curve edits are applied and saved automatically.
  Under **Sensor settings**, minimum and maximum still apply to the solar
  fallback. **Lux smoothing** sets the time to cover about 95% of a brightness change
  in either direction (default 5 seconds, 0 for immediate changes). It also
  smooths transitions to and from fallback sources. The first frame and edits
  to curve points take effect immediately. **Target** shows the mapped
  brightness and **Now** shows the smoothed percentage applied to RGB values
  before the separate driver brightness setting.
- **Pi Status** shows each display's own CPU temperature, VC4 core voltage, CPU
  and RAM usage, free space on the root filesystem, and power/throttle
  status. Select the **Pi Status** layout set for the LED dashboard, or
  enable the layer in another set. Each Pi samples its own values even in
  Mirror mode. See them below the editor preview or choose a device in
  **Displays** to check its live readings.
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

The web preview, PNG output and matrix driver share `render()`, which returns a
Pillow RGB image.

## Matrix inputs

The controls below the preview can test scene and power buttons and show physical
presses and light readings. The matrix owns the ESP32, IR remote and lux
sensor. Power, brightness and button feedback stay on the originating
display. Mirror clients still see shared scene changes. **Hardware…** shows
the configured ESP32 serial port.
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
matrix wiring available for all three outputs. The ESP32 also reports
[IR remote diagnostics](esp32-inputs/README.md#test-an-ir-remote) over USB.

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

For intermittent flicker, verify the [PWM configuration](#reducing-panel-flicker).
For moving streaks or noise, adjust one timing parameter at a time.
The following example reduces the GPIO clock speed.

```sh
sudo .venv/bin/python -m led_matrix --output matrix --bind 0.0.0.0 --gpio-slowdown 3
```

## Hardware profiles and systemd

Open **Displays → LED matrix → Hardware** in the [Pi web editor](http://ledi.local:8765/editor).
The profile belongs to that Pi and stays independent of the selected layout set.
The hardware API uses the same HTTP port as the preview.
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
The driver waits for updates without polling. Changing the hardware profile restarts the driver alone. The editor and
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

The service listens on port 8765 on all IPv4 interfaces. Open `http://ledi.local:8765/editor` in your browser. Layouts and uploaded assets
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

#### Hardware PWM and audio compatibility

On the Raspberry Pi 3 Model B+, the analog headphone output and the LED
driver share the PWM peripheral. **Hardware PWM requires the analog audio
module `snd_bcm2835` to be unloaded.** Selecting USB audio alone leaves the
kernel module loaded if it was active at startup. The
[audio configuration procedure](docs/operation.md#audio-output) covers
module loading and service configuration.

#### Reference configuration

These values apply to the 128 × 128 reference display with four 64 × 64
panels. Other panel types and adapters may require different timings.

| Parameter | Reference value |
| --- | --- |
| GPIO mapping and output enable | `regular`, GPIO 18 (PWM0) |
| Panel scan limit | 120 Hz |
| PWM bits | 8 |
| PWM LSB | 80 ns |
| Disable hardware pulsing | Unchecked (`disable_hardware_pulsing: false`). Omit `--no-hardware-pulse`. |
| Audio output | USB Audio (`Device:0` on the reference system) |
| Kernel and CPU isolation | `6.18.67-v8-ledi1` (`kernel8-ledi1.img`), CPU 3 isolated for refresh |

The [scan limit](#panel-scan-rate) sets an upper bound on the physical
refresh rate. A one-second average can conceal individual delays in the
scan cycle. The application installer leaves the kernel unchanged.

#### Diagnostic checks

Run the following checks on the Raspberry Pi while the panel is active.

| Command | Expected result | Action on deviation |
| --- | --- | --- |
| `lsmod \| grep '^snd_bcm2835 '` | No output | Disable analog audio using the [audio configuration procedure](docs/operation.md#audio-output) before enabling hardware PWM. |
| `curl -fsS http://localhost:8765/hardware` | `profile` matches the panel settings above | Check the saved **Hardware** profile and command-line options. |
| `pinctrl get 18` | `GPIO18 = PWM0` | Verify the GPIO mapping and hardware pulsing setting. |
| `vcgencmd get_throttled` | `throttled=0x0` | Check the Pi for undervoltage or thermal throttling. |
| `uname -r` and `cat /sys/devices/system/cpu/isolated` | Reference kernel and CPU `3` | For load-related flicker, review [kernel and CPU isolation settings](https://github.com/hzeller/rpi-rgb-led-matrix/blob/master/optimized-kernel/README.md). |

For flicker on a static image, also inspect the panel power supply and
wiring. For pauses limited to slide changes, check **Gallery → Image cache**
for misses and errors. Cached images and source hashes reduce reads of
2048 × 2048 originals during slide changes. The driver controls LED pulse
timing independently of the image cache.

## Adding a display module

Add the layer file in `src/led_matrix/modules/` and declare a `Module` with its
default window, editable fields, and a `render(tile, window, settings, context)`
function. Register it in `src/led_matrix/registry.py`.
The registry supplies the layout validator, demo
layout, editor and compositor. The render context provides time, asset location
and sampling settings. Weather data is supplied by the existing cache, and
stateful layers can keep per-window state in the context. Keep existing module
IDs and setting keys stable for saved layouts and API clients.
