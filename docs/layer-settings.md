# Layer settings

Use these keys inside a window's `settings` object in `PUT /layout`.
All settings are optional. Send JSON values with the type shown by the
default. The receiver rejects unknown keys and out-of-range values.

Colors accept Pillow color strings. Fields marked **RGBA** also accept
`#RRGGBBAA` and `transparent`. A font path used by a custom font must refer
to an uploaded asset. Display's `lux_file` is receiver-local.
Location strings use decimal latitude (−90 to 90) and longitude (−180 to 180).

## photo

| Key | Default | Accepted values |
| --- | --- | --- |
| `background` | `"#000000"` | RGBA color |
| `mode` | `"fit"` | `"fit"`, `"fill"`, `"stretch"` |
| `zoom` | `100` | Integer 10–400 % |

## art

Set **Image** to **Slideshow** to loop through the selected collection in order.
**Random** starts with a shuffled queue. Each time the slide changes, it picks
one of the first ten images at random and moves it to the back of the queue.
For collections with fewer than 20 images, the selection window is half the
collection size, rounded down to at least one. With 200 images, at least 190
other slides appear before the same image can return.

**All** includes every style and theme.
Select a title such as **Orthanc** to show one image regardless of `style`
and `interval`. **fit** preserves the entire image, **fill** crops centrally,
and **stretch** changes the proportions to fill the window. **auto** looks
for the same filename in a sibling subdirectory (`wide/` or `portrait/`)
and falls back to the square original. It fits the chosen image without cropping. Enable it with
`"module": "art"` and `"visible": true`. Both modes use Unix time. The editor and receiver
show the same slide across restarts and time zones when their clocks are
synchronized and they use the same mode, collection, artwork and interval.

| Key | Default | Accepted values |
| --- | --- | --- |
| `mode` | `"fit"` | `"fit"`, `"fill"`, `"stretch"`, `"auto"` |
| `image` | `"Slideshow"` | `"Slideshow"`, `"Random"` or a bundled image title from the **Image** menu |
| `style` | `"All"` | `"All"`, `"Art"`, `"Fantasy"`, `"Space"`, `"Wildlife"`, `"Ocean"`, `"Travel"`, `"Neon City"`, `"Stained Glass"`, `"Waterhouse"`, `"Japan"`, `"Art Deco"`, `"Bauhaus"`, `"Fauvism"`, `"Cubism"`, `"Impressionism"`, `"Dutch Still Life"`, `"Art Nouveau"`, `"Romanticism"`, `"M.C. Escher"`, `"Dali"`, `"Science"`, `"Van Gogh"`, `"Klimt"`, `"Hundertwasser"`, `"Magritte"`, `"Hokusai"`, `"Pop Art"`, `"Op Art"`, `"Expressionism"`, `"Pointillism"`, `"Bioluminescence"`, `"Fire & Ice"`, `"Blacklight"`, `"Fractal Art"`, `"Kaleidoscope"`, `"Silhouettes"`, `"Macro"`, `"Weather Extremes"`, `"Retro Pixel Art"`, `"Paper Cut"`, `"National Landmarks"` |
| `background` | `"#000000"` | RGBA color |
| `interval` | `10` | Integer 1–120 s per image |

## clock

When Segment separators blink off, their dots use the inactive color and dim
level of the digit segments.

For Segment and Flip, background padding sets the minimum inset on each side
in layout pixels. Small widgets limit the inset to leave room for the digits.
Set the padding to 0 for an edge-to-edge clock face.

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
The receiver samples about every two seconds. Unavailable readings show a dash.
The power row distinguishes current and past undervoltage or performance limits.

| Key | Default | Accepted values |
| --- | --- | --- |
| `background` | `"#101a22"` | RGBA color |
| `color` | `"#f0f8ff"` | RGB color for values |
| `accent` | `"#77d9cf"` | RGB color for labels and divider |

## display

| Key | Default | Accepted values |
| --- | --- | --- |
| `preview_resolution` | `"128"` | Square browser and PNG size, strings from `"128"` to `"1024"` in steps of 128, plus `"2048"` |
| `render_resolution` | `"256"` | Smoothing target, same choices. Uses whole multiples of preview size, minimum 1× |
| `downscale_filter` | `"LANCZOS"` | `"BOX"`, `"BILINEAR"`, `"HAMMING"`, `"BICUBIC"`, `"LANCZOS"`, `"NEAREST"` |
| `pattern` | `"layout"` | `"layout"`, `"test"`, `"test white"`, `"test red"`, `"test green"`, `"test blue"` |
| `rotation` | `"0"` | `"0"`, `"90"`, `"180"`, `"270"` |
| `mode` | `"manual"` | `"manual"`, `"solar"`, `"lux"` |
| `brightness` | `100` | Integer 0–100 % |
| `contrast` | `100` | Integer 0–200 %, applies to layout output |
| `saturation` | `100` | Integer 0–200 %, applies to layout output |
| `minimum` | `10` | Integer 0–100 % |
| `location` | `"48.52, 9.06"` | String containing decimal latitude and longitude separated by a comma |
| `lux_file` | `"ambient-lux.txt"` | Receiver-local path. Omit from HTTP requests |
| `full_lux` | `500` | Integer 1–100000 lx |

## ticker

| Key | Default | Accepted values |
| --- | --- | --- |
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
