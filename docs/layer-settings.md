# Layer settings

Use these keys inside a window's `settings` object in `PUT /layout`.
All settings are optional. Send JSON values with the type shown by the
default. The receiver rejects unknown keys and out-of-range values.

Colors accept Pillow color strings. Fields marked **RGBA** also accept
`#RRGGBBAA` and `transparent`. A font path used by a custom font must refer
to an uploaded asset. The display profile's `lux_file` is receiver-local.
Location strings use decimal latitude (−90 to 90) and longitude (−180 to 180).

## gallery

| Key | Default | Accepted values |
| --- | --- | --- |
| `playback` | `"Slideshow"` | `"Single Image"`, `"Slideshow"`, `"Random"` |
| `collections` | `["All Artwork"]` | Array of distinct, non-overlapping collection names |
| `photos` | `[]` | Ordered array of layout-relative paths or uploaded asset references |
| `image` | `""` | A bundled title, `"photo:0"` for the first photo, or an empty string |
| `weighting` | `"By image"` | `"By image"`, `"By collection"` |
| `interval` | `10` | Integer 1–120 s per image |
| `mode` | `"fit"` | `"fit"`, `"fill"`, `"stretch"`, `"auto"` |
| `zoom` | `100` | Integer 10–400 % |
| `background` | `"#000000"` | RGBA color |

Use **My Photos** to include the layer's photos. **All Artwork** includes
every bundled image. **Art Styles** groups the fine art collections. Individual
names such as **Japan**, **Dali**, **Fantasy** and **Space** are listed in
the [artwork catalog](artwork-catalog.md) and in `GET /modules` under
`modules.gallery.groups`. The `catalog` map contains each collection's titles.

For example, these settings alternate between two photos and the entire
catalog in a local layout. Replace both paths with uploaded asset references
for the receiver.

```json
{
  "playback": "Random",
  "weighting": "By collection",
  "collections": ["My Photos", "All Artwork"],
  "photos": ["photos/lake.jpg", "photos/forest.png"],
  "interval": 15
}
```

**Single Image** shows the specified image or the first selected image if
the selection is empty or outside the active collections. Photo indices
start at zero. **Slideshow** follows the collection order and loops.
**Random** uses one shuffled queue for **By image**. **By collection** visits
each nonempty collection once per round and draws from its own queue.
Each draw moves one of the first ten images to the back. For fewer than
20 images the draw window is half the queue size, rounded down to at least one.
Slideshow and random playback use Unix time. Synchronized clocks, matching
settings and identical image order keep multiple receivers in sync.

**auto** (default) fits personal photos and selects artwork by the rendered
window dimensions. Square windows use the master. Landscape windows use the
same filename under `wide/`. At 100% zoom, an 800 × 480 display crops only
the outer edges of the new scenery. A 16:9 window shows the entire
3640 × 2048 variant, including the unchanged square center.
Wider windows keep the full height and leave space on the sides.
Portrait windows look under `portrait/`. Missing variants fall back to the
complete square master.

Choose **fit** to show the entire original, **fill** to crop it centrally or
**stretch** to change its proportions. Zoom is centered in all modes.

Legacy `art` and `photo` windows are converted on load. The old `style`
values `All` and `Art` map to `All Artwork` and `Art Styles`. A fixed title
overrides an unrelated style. Photos move from `content` to `settings.photos`.

## clock

When Segment separators blink off, their dots use the inactive color and dim
level of the digit segments.

For Segment and Flip, background padding sets the minimum inset on each side
in layout pixels. Small widgets limit the inset to leave room for the digits.
Segment uses the full inner width and height. Set `padding` and `size` to 0
to fill the window up to its edges. A smaller positive `size` limits the
digit height and centers the digits vertically. Flip retains its aspect
ratio limit on height.

| Key | Default | Accepted values |
| --- | --- | --- |
| `style` | `"Text"` | `"Text"`, `"Segment"`, `"Flip"` |
| `font_preset` | `"Built-in / custom"` | `"Built-in"`, `"Silkscreen"`, `"Press Start 2P"`, `"Barlow Condensed"`, `"IBM Plex Mono"`, `"Custom file"`, `"Built-in / custom"` |
| `font` | `""` | Custom font path or empty string |
| `antialias` | `"Smooth"` | `"Smooth"`, `"Pixel"` |
| `background` | `"#000000"` | RGBA color |
| `opacity` | `100` | Integer 0–100 % |
| `size` | `0` | Integer 0–128 px |
| `color` | `"#b5fbe3"` | RGBA color |
| `language` | `"de"` | `"de"`, `"en"` |
| `format` | `"%H:%M"` | String |
| `blink_separators` | `"on"` | `"on"`, `"off"` |
| `padding` | `2` | Integer 0–63 px (Segment and Flip) |
| `inactive_color` | `"#18100c"` | RGBA color |
| `dim` | `0` | Integer 0–100 % |
| `upper_color` | `"#303c4b"` | RGBA color |
| `lower_color` | `"#1b242e"` | RGBA color |
| `seam_color` | `"#080d13"` | RGBA color |

## weather

| Key | Default | Accepted values |
| --- | --- | --- |
| `style` | `"Compact"` | `"Compact"`, `"Dashboard"` |
| `font_preset` | `"Built-in / custom"` | `"Built-in"`, `"Silkscreen"`, `"Press Start 2P"`, `"Barlow Condensed"`, `"IBM Plex Mono"`, `"Custom file"`, `"Built-in / custom"` |
| `font` | `""` | Custom font path or empty string |
| `antialias` | `"Smooth"` | `"Smooth"`, `"Pixel"` |
| `background` | `"#000000"` | RGBA color |
| `opacity` | `100` | Integer 0–100 % |
| `size` | `0` | Integer 0–128 px |
| `color` | `"#b5fbe3"` | RGB color |
| `location` | `"48.52, 9.06"` | String containing decimal latitude and longitude separated by a comma |
| `high_color` | `"#ffd889"` | RGB color, Dashboard |
| `low_color` | `"#7cceff"` | RGB color, Dashboard |

## date

| Key | Default | Accepted values |
| --- | --- | --- |
| `font_preset` | `"Built-in / custom"` | `"Built-in"`, `"Silkscreen"`, `"Press Start 2P"`, `"Barlow Condensed"`, `"IBM Plex Mono"`, `"Custom file"`, `"Built-in / custom"` |
| `font` | `""` | Custom font path or empty string |
| `antialias` | `"Smooth"` | `"Smooth"`, `"Pixel"` |
| `background` | `"#000000"` | RGBA color |
| `opacity` | `100` | Integer 0–100 % |
| `size` | `0` | Integer 0–128 px |
| `color` | `"#b5fbe3"` | RGB color |
| `language` | `"de"` | `"de"`, `"en"` |
| `format` | `"%a, %d. %b"` | String |

## forecast

| Key | Default | Accepted values |
| --- | --- | --- |
| `style` | `"Single day"` | `"Single day"`, `"Four days"` |
| `font_preset` | `"Built-in / custom"` | `"Built-in"`, `"Silkscreen"`, `"Press Start 2P"`, `"Barlow Condensed"`, `"IBM Plex Mono"`, `"Custom file"`, `"Built-in / custom"` |
| `font` | `""` | Custom font path or empty string |
| `antialias` | `"Smooth"` | `"Smooth"`, `"Pixel"` |
| `background` | `"#000000"` | RGBA color |
| `opacity` | `100` | Integer 0–100 % |
| `size` | `0` | Integer 0–128 px |
| `color` | `"#b5fbe3"` | RGB color |
| `location` | `"48.52, 9.06"` | String containing decimal latitude and longitude separated by a comma |
| `day` | `"tomorrow"` | `"today"`, `"tomorrow"`, `"day after tomorrow"` |
| `language` | `"de"` | `"de"`, `"en"` for weekday labels in Four days |
| `high_color` | `"#ffd889"` | RGB color, Four days |
| `low_color` | `"#7cceff"` | RGB color, Four days |
| `divider_color` | `"#34465b"` | RGB color, Four days |

## analog

| Key | Default | Accepted values |
| --- | --- | --- |
| `style` | `"Classic"` | `"Classic"`, `"Ocean"`, `"Amber"` |
| `background` | `"#000000"` | RGBA color |
| `color` | `"#ffffff"` | RGBA color |
| `seconds` | `"on"` | `"on"`, `"off"` |
| `antialias` | `"Smooth"` | `"Smooth"`, `"Pixel"` |
| `font_preset` | `"Built-in / custom"` | `"Built-in"`, `"Silkscreen"`, `"Press Start 2P"`, `"Barlow Condensed"`, `"IBM Plex Mono"`, `"Custom file"`, `"Built-in / custom"` |
| `font` | `""` | Custom font path or empty string |
| `face_color` | `"auto"` | RGBA color or `auto` |
| `hour_color` | `"auto"` | RGBA color or `auto` |
| `minute_color` | `"auto"` | RGBA color or `auto` |
| `second_color` | `"auto"` | RGBA color or `auto` |
| `hour_mark_color` | `"auto"` | RGBA color or `auto` |
| `minute_mark_color` | `"auto"` | RGBA color or `auto` |
| `accent_mark_color` | `"auto"` | RGBA color or `auto` |
| `numeral_color` | `"auto"` | RGBA color or `auto` |
| `hub_color` | `"auto"` | RGBA color or `auto` |
| `hub_pin_color` | `"auto"` | RGBA color or `auto` |

## eyes

| Key | Default | Accepted values |
| --- | --- | --- |
| `style` | `"Echt"` | `"Echt"`, `"Künstlich"`, `"Katzenaugen"`, `"Roboter"`, `"Lady-Like"`, `"Mordor"`, `"Schneckenaugen"` |
| `count` | `"2"` | `"1"`, `"2"` |
| `eye_height` | `0` | Integer 0–100 % |
| `blink` | `true` | Boolean |
| `movement` | `true` | Boolean |
| `antialias` | `"Smooth"` | `"Smooth"`, `"Pixel"` |
| `color` | `"auto"` | RGBA color or `auto` |
| `background` | `"#000000"` | RGBA color |

## tesseract

| Key | Default | Accepted values |
| --- | --- | --- |
| `antialias` | `"Smooth"` | `"Smooth"`, `"Pixel"` |
| `background` | `"#000000"` | RGBA color |
| `color` | `"#54efd8"` | RGBA color |
| `second_edge_color` | `"#816eff"` | RGBA color |
| `bridge_color` | `"#ffd387"` | RGBA color |
| `speed` | `38` | Integer 0–180 °/s |
| `line_width` | `1` | Integer 1–4 px |

## mandelbrot

The Mandelbrot layer tours four boundary regions at up to 8,192×
magnification, returning to the full set between stops. At 100% speed each
zoom takes 20 seconds to complete in both directions. At 0% it shows the full
set.

| Key | Default | Accepted values |
| --- | --- | --- |
| `background` | `"#000000"` | RGBA color used inside the set |
| `speed` | `100` | Integer 0–200 % |

## life

| Key | Default | Accepted values |
| --- | --- | --- |
| `background` | `"#000000"` | RGBA color |
| `color` | `"#66f5c2"` | RGBA color |
| `trail_color` | `"#427ddd"` | RGBA color |
| `cell_size` | `1` | Integer 1–8 px |
| `step_ms` | `110` | Integer 40–2000 ms |
| `glow_ms` | `850` | Integer 0–10000 ms |
| `seed_interval` | `5` | Integer 1–120 s |

## system

The **Pi Status** layer shows CPU temperature in °C, VC4 core voltage in V,
CPU and RAM usage in percent, available root filesystem space in decimal GB
with two decimal places, and the Raspberry Pi power/throttle status.
Each display samples its own Pi about every two seconds, including native
clients in Mirror mode or running offline. The display preview uses the
selected device's readings. Unavailable readings show a dash.
The power row distinguishes current and past undervoltage or performance limits.

| Key | Default | Accepted values |
| --- | --- | --- |
| `background` | `"#101a22"` | RGBA color |
| `color` | `"#f0f8ff"` | RGB color for values |
| `accent` | `"#77d9cf"` | RGB color for labels and divider |

## Scene output and display profiles

Store scene settings under `output` alongside `windows` in each layout set.
The old `display` layer is accepted for migration. New layouts cannot change
physical calibration. Scene contrast and saturation are percentages of the
corresponding device values, capped at 200% after multiplication.
Test patterns bypass the three scene multipliers.

| Key | Default | Accepted values |
| --- | --- | --- |
| `factor` | `100` | Integer 0–100 %, multiplier on device brightness |
| `contrast`, `saturation` | `100` | Integer 0–200 % |
| `preview_resolution` | `"128"` | Square browser and PNG size, strings from `"128"` to `"1024"` in steps of 128, plus `"2048"` |
| `render_resolution` | `"256"` | Smoothing target, same choices. Uses whole multiples of preview size, minimum 1× |
| `downscale_filter` | `"LANCZOS"` | `"BOX"`, `"BILINEAR"`, `"HAMMING"`, `"BICUBIC"`, `"LANCZOS"`, `"NEAREST"` |

`GET /displays` returns the local ID and a `devices` map. The matrix uses
`@matrix`. A native client registers its ID and physical dimensions on connect.
To change one device, send `PUT /displays` with its `id`, current `revision`,
`settings`, `power` and `follow`. Both flags are booleans. Power defaults to
on and belongs to the device in both modes. Following matrix brightness is
optional and applies only in Mirror mode. A stale revision returns HTTP 412.
Clients with a registered room receiver also expose `source` (`"Mirror"` or
`"Room"`). To switch, send just `id`, `revision` and `source`. The selection
persists across reconnects. Compare it with `status.source` to see when the
switch completes. The matrix and clients without a room reject source changes.
The following table describes device settings. A custom `lux_file` is stored
at the record root on the receiver and is never part of the HTTP API.

| Key | Default | Accepted values |
| --- | --- | --- |
| `pattern` | `"layout"` | `"layout"`, `"test"`, `"color calibration"`, `"test white"`, `"test red"`, `"test green"`, `"test blue"` |
| `rotation` | `"0"` | `"0"`, `"90"`, `"180"`, `"270"` |
| `mode` | `"manual"` | `"manual"`, `"solar"`, `"lux"` |
| `brightness` | `100` | Integer 0–100 % |
| `contrast` | `100` | Integer 0–200 %, applies to layout output |
| `saturation` | `100` | Integer 0–200 %, applies to layout output |
| `red`, `green`, `blue` | `100` | Integer 0–200 % per channel |
| `gamma` | `1.0` | Number 0.50–3.00, values above 1 brighten midtones |
| `minimum` | `10` | Integer 0–100 % |
| `location` | `"48.52, 9.06"` | String containing decimal latitude and longitude separated by a comma |
| `lux_file` | `"ambient-lux.txt"` | Matrix sensor path relative to the receiver directory, or absolute. Omit from HTTP requests |
| `full_lux` | `500` | Integer 1–100000 lx |
| `lux_curve` | `[]` | Array of `[lux, percent]` pairs in strictly increasing lux order. Lux accepts decimal values from 0 to 1000000. Percent is an integer from 0 to 100. |
| `lux_smoothing` | `5` | Integer 0–60 seconds to approach 95% of a change. Zero disables smoothing. |

For both layouts and test patterns, each output channel is mapped to
`min(255, round(255 × (value / 255)^(1 / gamma) × gain / 100))` before
the final brightness adjustment. The reference chart stays uncorrected.

In `lux` mode, a nonempty curve maps sensor and file readings to absolute
brightness. For example, `[[0, 3], [4.5, 15], [20, 46]]` gives 26% at 10 lx.
The renderer interpolates linearly between adjacent points and holds the
closest endpoint beyond the range. One point gives a constant level.
With no points, the renderer uses the logarithmic mapping from `minimum` to
`brightness` over 0 to `full_lux`. If both lux sources are unavailable,
the solar estimate uses `minimum` and `brightness` regardless of the curve.

## ticker

**Source** defaults to **Custom text** and scrolls the window's `content`.
Select **Wise sayings** and check one or more **Languages**. Each bundled
language has [280 sayings](ticker-sources.md). With several languages checked,
each saying appears in one language per round. It rotates to its next available
translation in the following round. Repeated passes keep the same language.
For example, `"languages": ["fr", "it"]` mixes French and Italian.
Older layouts with `"language": "en"` load with only English selected.

Gallery and Text Ticker draw from the first ten entries
of a shuffled queue and move each selection to the back. The ticker limits
the final draws to the unseen entries, so each round includes all 280 sayings
exactly once. At least 270 other selections separate two draws of the same
saying, even across rounds. Starting the ticker or switching languages begins
a new round.

**Plays per saying** counts full passes of a saying and its credit.
**Pause between sayings** starts once the last pass has left the layer.
The ticker background disappears during the pause so lower layers remain visible.
For example, `"plays": 3, "pause": 5` shows the same saying three times,
then waits five seconds before the next draw.

**Background fade** sets the duration of each transition. The background
reaches its configured opacity during the first pass, stays steady between
repeats and fades out as the final credit leaves. Set it to zero for instant
transitions. The text opacity and pause duration stay unchanged. These timing
controls apply only to **Wise sayings**.

The ticker advances one matrix pixel per frame at 25 frames per second.
It caches the text mask so the background can change independently.
The built-in option uses Barlow Condensed for sayings to cover German characters.
Switch back to **Custom text** to resume the saved message.

| Key | Default | Accepted values |
| --- | --- | --- |
| `style` | `"Custom text"` | `"Custom text"`, `"Wise sayings"` |
| `motion` | `"Scroll"` | `"Scroll"` or `"Center"` for custom text. Long text always scrolls. |
| `languages` | `["de"]` | Nonempty list of distinct catalog codes. Bundled codes are `de`, `en`, `es`, `fr`, `it` |
| `plays` | `1` | Integer 1–10 passes of each saying |
| `pause` | `0` | Integer 0–600 s between sayings |
| `background_fade` | `1` | Integer 0–5 s per fade, 0 disables fading |
| `font_preset` | `"Built-in / custom"` | `"Built-in"`, `"Silkscreen"`, `"Press Start 2P"`, `"Barlow Condensed"`, `"IBM Plex Mono"`, `"Custom file"`, `"Built-in / custom"` |
| `font` | `""` | Custom font path or empty string |
| `antialias` | `"Smooth"` | `"Smooth"`, `"Pixel"` |
| `background` | `"#000000"` | RGBA color |
| `opacity` | `100` | Integer 0–100 % |
| `size` | `0` | Integer 0–128 px |
| `color` | `"#ffce71"` | RGB color |

## seasonal

| Key | Default | Accepted values |
| --- | --- | --- |
| `style` | `"Weihnachten"` | `"Weihnachten"`, `"Ostern"`, `"Frühling"`, `"Silvester"`, `"Halloween"`, `"Weihnachtsmannschlitten"`, `"Weihnachtszimmer"`, `"Retro Runner"` |
| `animate` | `true` | Boolean |
| `speed` | `100` | Integer 25–200 % |
| `background` | `"#000000"` | RGBA color |
