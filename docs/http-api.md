# HTTP API

In receiver and matrix modes the default address is `http://127.0.0.1:8765`.
Use `--port` to change the port and `--bind 0.0.0.0` to listen on the LAN.
Matrix mode additionally exposes the hardware
routes on the same port as layout sync.

| Method and path | Request | Success |
| --- | --- | --- |
| `GET /` | None | `200` HTML browser preview |
| `GET /kiosk` | Optional width and height | `200` interactive room display |
| `GET /kiosk/status` | None | `200` current scene, layout tag, upcoming alarm, sunrise fraction and active alarm |
| `POST /kiosk/touch` | Current `scene`, `etag` and `event` containing normalized `x`, `y` in [0, 1) and a gesture | `204` processed using receiver bindings |
| `POST /kiosk/snooze`, `POST /kiosk/stop` | JSON with `id` from the active `ring` | `204` alarm snoozed or dismissed |
| `GET /alarms` | None | `200` alarms, sound library, status and configuration revision |
| `PUT /alarms` | Alarm array, current revision in `If-Match` | `204` saved or `412` for a stale revision |
| `GET /preview.js` | None | `200` browser preview script |
| `GET /layers` | Optional `If-None-Match` and `X-Layer-Cache` | `200` scene manifest and changed PNGs, or `304` for an unchanged scene |
| `GET /frame.png` | Optional `If-None-Match` with the last PNG tag | `200` PNG with an `ETag`, or `304` for unchanged pixels |
| `GET /editor` | Optional `display` ID | `200` browser layout editor for the selected display's scene source |
| `GET /inputs?editor` | None | `200` receiver inputs plus the `devices` map from `GET /displays` |
| `GET /displays` | None | `200` device profiles, registered sizes and live readings |
| `PUT /displays` | Device ID, current revision and [profile settings](layer-settings.md#scene-output-and-display-profiles) | `204` with the new revision in `ETag` or `412` if stale |
| `GET /display.png?id=wecki` | Device ID on its active receiver | `200` rotated preview without device RGB gains or gamma |
| `GET /modules` | None | `200` JSON with layer modules, separate `display` fields and available hardware options |
| `GET /layout` | None | `200` JSON snapshot of all sets with an `ETag` header |
| `GET /image-cache` | None | `200` Gallery cache statistics and preparation progress |
| `POST /image-cache/warm` | None | `200` Start preparing the full artwork collection at 128 × 128, fit, 100%, Lanczos |
| `POST /image-cache/cancel` | None | `200` Stop the batch after the current image |
| `POST /image-cache/clear` | None | `200` Cancel preparation and remove derived images |
| `GET /thumbnail/<index>` | Zero-based index in `modules.gallery.catalog["All Artwork"]` | `200` PNG up to 112 × 112 |
| `GET /thumbnail/assets/<sha256>` | An uploaded image digest | `200` PNG up to 112 × 112 |
| `POST /assets/photo`, `POST /assets/font` | Raw file, up to 32 MiB | `200` JSON with a `path` such as `assets/<sha256>` |
| `HEAD /assets/<sha256>` | None | `204` if the asset is cached, `404` if missing |
| `PUT /assets/<sha256>` | Raw file, up to 32 MiB | `204` |
| `PUT /layout` | UTF-8 JSON snapshot, up to 512 KiB | `204` |
| `PUT /layout/preview` | Temporary widget geometry, up to 4 KiB, requires `If-Match` | `204` |
| `GET /hardware` | None, matrix mode | `200` JSON hardware state |
| `PUT /hardware` | UTF-8 JSON overrides, up to 8 KiB including control framing | `200` JSON hardware state |
| `GET /connections` | None | `200` MQTT and HA configuration with secrets omitted and an independent ETag |
| `PUT /connections` | JSON configuration, optional `If-Match` | `204` with the new ETag |
| `POST /mqtt/browser` | JSON browser command, up to 1 KiB | `200` temporary session and topic samples |
| `GET /connections/status` | None | `200` connection state, message counts, timestamps and monitored values |
| `GET /automations` | None | `200` JSON array of rules with an independent ETag |
| `PUT /automations` | JSON array of rules, up to 512 KiB, optional `If-Match` | `204` with the new ETag |
| `GET /ha/entities` | None | `200` HA connection state and entity snapshot with scalar attributes |
| `GET /automations/history` | None | `200` up to 100 recent events, newest first |
| `POST /automations/overlay.png` | JSON object with `action` and optional scalar `sample`, up to three extra `samples` and animation time `phase` in seconds, up to 16 KiB | `200` 128 × 128 preview PNG |
| `POST /automations/test` | `{"name":"Existing rule"}` or a draft object under `rule`, optional rules ETag in `If-Match` | `204` five-second panel test |
| `GET /automations/status` | None | `200` JSON with automatic selection, active rules, sources and startup error |
| `POST /automations/simulate` | JSON object, up to 512 KiB | `200` resolved status, time, scene, overlay texts, silent sound actions and windows without live changes |
| `GET /sounds` | None | `200` devices, library, settings, playback and error status |
| `POST /sounds/settings` | Full `config` object from `GET /sounds` | `204` |
| `POST /sounds/play` | Sound action, e.g. `{"sound":"chime","volume":40}` | `204` queued for a single play |
| `POST /sounds/stop` | None | `204` stops playback and clears the queue |
| `POST /sounds/upload` | 44.1 kHz mono 16-bit PCM WAV, up to 30 seconds, URL-encoded `X-Sound-Name` header | `201` with clip ID |
| `POST /sounds/rename` | JSON with `id` and `name` | `204` |
| `POST /sounds/delete` | JSON with `id` | `204` for an unused uploaded clip |
| `GET /inputs` | None | `200` JSON input state and recent button events |
| `POST /inputs/scene` | No body. Current `If-Match` and URL-encoded name in `X-Manual-Set` | `204` select on this receiver without rewriting the library, or `412` for a stale tag |
| `POST /inputs/<button>` | No body. Button is `previous`, `next` or `power` | `204` |

Append `?width=800&height=480` to `/`, `/editor`, `/kiosk`, `/layers` or `/frame.png` to
override the saved preview resolution for one request. Supply both dimensions
exactly once as integers from 128 to 2048 pixels. Invalid sizes return `400`.
Omit both parameters to use the preview resolution in **Scene output**.

The server sends `Cache-Control: no-store`. The built-in pages keep one layer
stream open and cache decoded images in browser memory. The receiver checks for
changes every 40 ms for small previews and every 100 ms for larger previews,
slowing to 250 ms when idle. With `driver=frame`, the browser polls `/frame.png`
at the same intervals. Failed requests retry after one second. The PNG uses the selected preview size (default 128 × 128). Larger previews
render on demand from the latest scene and animation state. The panel always
renders independently at 128 × 128 before physical rotation or scaling. The API has no login or API key. For writes and reads
of layout, module, thumbnail, hardware and input data, the server permits requests with
no `Origin` header or a single `Origin` matching `http://` plus the request's
`Host`, including the port. Other origins receive `403`.
On receivers bound to loopback, those requests require a `Host` of
`localhost` or `127.0.0.1`, optionally with the port.

### Layer updates

`GET /layers` returns `application/octet-stream`. Read one UTF-8 JSON line
ending in LF, then read the PNG bytes for each entry in `layers`, back to
front. Each entry supplies an `id`, a `role`, pixel coordinates `x` and `y`,
`width`, `height`, `opacity` in percent, a content `token` and a byte `length`.
A zero length refers to an existing tile with that token. Reuse tiles from
the same response or advertise available tokens as a comma-separated
`X-Layer-Cache` request header. Each browser maintains its own cache.

The manifest includes the canvas `width` and `height`, the layout ETag in
`revision`, and `filters` (saturation, contrast and brightness percentages).
Composite onto black and apply saturation and contrast. If present,
`calibration` is a base64 string containing three consecutive 256-byte
lookup tables for red, green and blue. Apply them before brightness, then
draw any `feedback` entry. A test `pattern` replaces normal widgets.
The color calibration chart uses the original sRGB patches in previews
on `/layers`, `/frame.png` and `/display.png`. Kiosks send `X-Layer-Stream: kiosk`
for both layers and fallback frames to retain the actual display correction. Use the response ETag for `If-None-Match`
only after decoding the complete scene. Omit both headers for a fresh copy.
Layer requests use the same origin checks as the editor. Above 16,777,216
total layer pixels, the endpoint returns `413` and the browser switches to
`/frame.png` for the rest of the session.

### Continuous previews

Send `X-Layer-Stream: preview` or `X-Layer-Stream: kiosk` to `GET /layers`.
The response uses `application/vnd.ledi.layers`. Each packet starts with an
unsigned four-byte big-endian size followed by that many bytes in the above
manifest and PNG format. A zero length is an idle heartbeat every five seconds.
Read packets in order. A new connection always begins with a complete scene.

Retain decoded images by token across packets. Remove images listed in
`drop`. The receiver tracks up to 32 previous tiles or 16 MiB of decoded
history per connection in addition to the current scene. The `kiosk` variant
also includes a `kiosk` field on initial load and when the status returned by
`/kiosk/status` changes. Keep the last status when this field is absent.
Reconnect with an empty cache if a packet is incomplete or decoding fails.

## Edit the running layout

The [web editor](../README.md#web-editor) loads the layout and module metadata
from the same receiver. The first read of a startup layout imports its images
and fonts into the receiver cache. The browser uploads new files as raw bytes
using the POST routes. The receiver checks the file format and computes the
digest, so uploads work over plain HTTP on a trusted LAN.

For live dragging, send the current layout tag in `If-Match` on
`PUT /layout/preview` with a body such as
`{"scene":"Bedside","widget":{"id":"clock","x":8,"y":12,"width":80,"height":40}}`.
Use an existing widget in the running set and integer coordinates on the
128 × 128 grid. Missing or stale tags return `412`. The preview leaves
`GET /layout`, its tag and saved data unchanged. It ends on layout submission,
set change or two seconds after the last preview update.

Send the latest quoted `ETag` in `If-Match` on `PUT /layout`. Each successful
PUT returns the current tag. A stale tag returns `412` without changing the
display. The `etag` in `GET /inputs` lets editors detect changes while polling.
Tags change on receiver restart. Legacy PUT requests without a precondition
can still replace the entire layout.

- `X-Save-Layout: 1` writes all sets to the receiver layout file before
  returning `204`, even when the submitted layout is unchanged.
- `X-Select-Set: 1` selects the submitted active set even if a physical button
  previously selected a different one. The web editor uses this when saving.
- `X-Manual-Set` takes a percent-encoded UTF-8 set name in the submitted
  layout. It selects the session default with five minutes of priority over
  set rules. Keep `active_set` unchanged. `X-Select-Set: 1` clears this choice.
- `X-Resume-Sync: 1` rejects a different nonempty receiver snapshot with
  `412` on automatic reconnect.

## Upload assets and publish a layout

An asset name is the lowercase 64-character hexadecimal SHA-256 digest of the
raw file. Upload assets before referring to them in the layout. The receiver
checks that the bytes match the digest and retains the asset under
`<receiver-dir>/assets/<sha256>`. Reuploading the same bytes is safe.

```sh
BASE=http://127.0.0.1:8765
digest=$(sha256sum photo.png | cut -d ' ' -f 1)
curl --head "$BASE/assets/$digest"
curl --fail-with-body --request PUT --data-binary @photo.png "$BASE/assets/$digest"
```

A layout's top-level `windows` array is ordered back to front. Include
`active_set` and a `sets` object to publish named scenes. The active set's
windows go at the top level and each other set is an entry in `sets` with its
own `windows` array. A snapshot with only `windows` supplies one scene named
`Default`. Repeating a snapshot preserves the scene selected using the buttons.

| Window field | Type | Meaning |
| --- | --- | --- |
| `id` | String | Unique nonempty layer ID |
| `module` | String | Built-in module ID |
| `x`, `y` | Integer | Top-left coordinates, at least zero |
| `width`, `height` | Integer | At least one pixel. The layer must fit within 128 × 128 |
| `visible` | Boolean | Optional, defaults to `true` |
| `opacity` | Integer | Whole widget opacity, 0 to 100 percent, default 100 |
| `content` | String | Optional, defaults to empty. Ticker text or legacy photo asset path |
| `settings` | Object | Optional. Per-module settings with defaults for omitted fields |

Use `assets/<sha256>` for each entry in Gallery's `settings.photos` and a custom font's
`settings.font`. Send existing asset paths even for hidden layers. Omit
`lux_file` from Display settings because the receiver selects its own lux source.
An empty `windows` array clears the display. See
[Layer settings](layer-settings.md) for allowed keys, types, choices and defaults.

```sh
curl --fail-with-body --request PUT "$BASE/layout" \
  --header 'Content-Type: application/json' --data '{
  "windows": [
    {"id":"clock","module":"clock","x":0,"y":0,"width":128,"height":40}
  ]
}'
```

Receivers using the same display registry share the adjacent `layout.json`
and `assets/`. Each `GET /layout` projects the same library with that receiver's
startup scene as `active_set`. The on-disk `start_scenes` map is managed by
the server. The live selection is `GET /inputs` field `scene`, and `start_scene`
reports the startup choice. A mirror uses the matrix receiver's selection.

Shared writes are serialized and committed atomically. Each receiver checks
for changes before accepting an edit and refreshes the running scene within
a quarter second. A single-display receiver also supports deferred saves
after two seconds without changes or on graceful shutdown.

## Kiosk bindings

The kiosk accepts `mouse=0` to hide the pointer and `feedback=0` to hide
gesture markers. Both default to enabled. The optional `taps` array from
`GET /kiosk/status` contains normalized [left, top, right, bottom] rectangles
for the pointer cursor. The receiver checks the effective layout again on
each gesture. A `204` response includes `X-Kiosk-Hit: 1` for an accepted
action or `X-Kiosk-Hit: 0` for a miss. Rejected actions return an HTTP error.

Each window may contain an `events` object keyed by `tap`, `double` and
`hold`. The receiver resolves `left` (next scene), `right` (previous scene),
`up` (brighter) and `down` (dimmer) anywhere on the display. They cannot
be assigned to widgets. Send the URL-encoded display ID in `X-Display` on
kiosk status and action requests when targeting a mirror.

Use `toggle_alarm` with the local alarm ID as `target` to persistently
enable or disable that alarm. The `snooze` and `stop` actions take no
target and require the current `ring.id` as `id` in the touch request.
The standard ringing screen uses the direct alarm endpoints and ignores
swipes. Alarm commands cannot control a mirror's source alarm.

The actions
`previous`, `next`, `power`, `brighter`, `dimmer`, `auto_brightness` and `skip`
(skip next alarm) have no target. Use `scene` with a set name, `ha.toggle`,
`ha.turn_on` or `ha.turn_off` with an entity ID and `mqtt.publish` with an
exact topic and a payload. For example, a layer can include this field.

```json
{
  "events": {
    "tap": {"action": "ha.toggle", "target": "light.bedroom"},
    "hold": {"action": "mqtt.publish", "target": "room/light/set", "payload": "OFF"},
    "left": {"action": "next"}
  }
}
```

## Connections

Each adapter has a `write` array of allowed outgoing targets, empty by default.
Only exact MQTT topics and HA light, switch or input_boolean entities are
supported. MQTT publishes use QoS 0 without retention. A successful kiosk
response means the receiver accepted the command. Verify the resulting state
through HA or MQTT. Anyone with editor access can change the allowlists.

MQTT `timeout` is optional and measured in seconds. Zero disables expiry.
The `stale` list in connection status identifies expired readings.

Read [connection setup and permissions](automations.md#mqtt-and-home-assistant)
before enabling either adapter. PUT replaces both settings groups. Omit
`mqtt.password` and `ha.token` to retain existing secrets for unchanged
endpoints, or send an empty string to clear a secret. Use the current
ETag to avoid overwriting concurrent changes. A successful response
indicates saved settings. Check the status endpoint for network results.

```json
{
  "mqtt": {"enabled": true, "host": "mqtt", "port": 1883, "watch": ["home/solar::watts"]},
  "ha": {"enabled": false, "watch": []}
}
```

`GET /inputs` also includes the connection status under `connections`
and a `clock` pair of receiver local times for now and 60 seconds later.

### Temporary MQTT browser

POST `{"action":"open"}` to `/mqtt/browser`. Poll with
`{"action":"poll","session":"<session>","since":0}` and pass the previous
response's `revision` to receive only changed topics. Each topic includes
a map of scalar `fields` (empty key for the root value) and a retained flag.
POST `{"action":"close","session":"<session>"}` when done. See
[limits and lifetime](automations.md#browse-mqtt-topics).

## Automations

See [Automations](automations.md) for rule syntax and examples. A PUT
validates all references before replacing the list. An invalid rule or a
layout update that would break a reference returns `400`. A stale
`If-Match` returns `412`. Rule revisions are independent of layout revisions.

Simulation accepts optional `rules` (default saved list), `time` (ISO local
date and time, default now) and `states` (overrides for live readings).
A sample state can trigger an event relative to the live baseline.
Set `preview` to `true` to include a 128 × 128 PNG data URL in the response
field `preview`. It renders the resolved layout using isolated animation state,
cached weather and fully visible overlays. The live frame stays unchanged.

```sh
curl -X POST "$BASE/automations/simulate" -H 'Content-Type: application/json' \
  -d '{"time":"2026-12-24T20:00:00","states":{"lux":12}}'
```

## Test buttons and read input events

`GET /inputs` identifies the receiver's physical `display`. The top-level
`lux` is its latest light reading in any brightness mode, or `null`.
The `brightness` object includes the applied `current` percentage, `target`,
`source` and `lux`. A Room receiver reads the client's reports in either mode.
Missing client reports expire after six seconds. The source becomes `offline`
and missing percentages are `null`. A powered-off display reports 0%.

`GET /displays` includes the same live values per device in `status.lux`,
`status.brightness`, `status.target` and `status.brightness_source`. The
`status.source` field identifies Local, Mirror or Room. Expired status is `null`.
For a client with both receivers, the top-level `source` in its device
record is the requested source. Send a revision-guarded `PUT /displays`
with `{"id":"wecki","revision":"<current revision>","source":"Room"}` or
use `"Mirror"` to return to the matrix scene.

All image cache operations return the same JSON structure. `ram` and `disk`
each report `entries`, `bytes` and a byte `limit`. Foreground request counters
are `ram_hits`, `disk_hits` and `misses`. `prefetched` counts background slides.
`warming`, `done`, `failed`, `total` and `error` describe batch progress and
the last cache error. Counters reset on receiver restart or cache clear.
Cache operations leave source files and layout settings intact.

The `gallery` field identifies the frontmost enabled Gallery layer's current
slide in the last rendered frame, for example
`{"title": "Orthanc", "style": null, "theme": "Fantasy"}`. Each bundled work
has either a style or a theme. Personal photos have a numbered title such
as `Photo 2` and both categories are `null`. The entire field is `null`
when no slide is available, during test patterns or while power is off.

`GET /inputs` returns the current `scene`, boolean `power`, and numeric `lux` (or `null` when unavailable).
Each registered receiver publishes its `http_port` on its own device profile.
The editor uses the matrix port for Mirror and the display's port for Room.
The optional `display` query on `/layers` and `/frame.png` applies that display's
calibration, power, feedback and system readings to the receiver's scene.
The editor sends the URL-encoded device ID in `X-Display` on `POST /inputs/…`
to target power and button feedback. Scene selection stays with the receiver.
By default, power and feedback refer to the receiver's local display. Use
`PUT /displays` to change another device's power. Native touch events
control the display identified by the WebSocket connection.
`manual_seconds` counts down from 300 after each manual selection or scene
button press. At zero, set rules can take priority unless `cycling` is true.
Without an active set rule, `automations.automatic_set` is the last manual
selection or, before any selection, the saved default.
Cycling advances through scenes while the panel is on.
The `automations` field includes the same status as `GET /automations/status`.
`GET /layout` always returns the underlying layout without temporary effects.
The `system` object contains readings from the receiver's assigned display.
The matrix reports its own Pi. Room reports its assigned client's Pi even
while the client mirrors the matrix. Each Pi samples about every two seconds.
`GET /displays` exposes the same fields under `devices[id].status.system`.
After six seconds without a report, the device's `status` is `null` and
the corresponding Room readings are unavailable. Each field is numeric
or `null` when unavailable.

| Field | Reading |
| --- | --- |
| `temperature_c` | CPU temperature in °C |
| `core_voltage_v` | VC4 core voltage in V |
| `cpu_percent` | Aggregate CPU utilization over the last sampling interval |
| `ram_percent` | Percentage of RAM in use based on Linux `MemAvailable` |
| `disk_free_gb` | Space available on the root filesystem in decimal GB, rounded to two decimals |
| `throttle_flags` | Integer bitmask from [`vcgencmd get_throttled`](https://www.raspberrypi.com/documentation/computers/os.html#get-throttled) |
The legacy `motion` field is always `null`. The `events` array
holds the 32 most recent presses, oldest first. Each event contains an increasing
`id`, the `button` name, its `source` (`esp32`, `ir`, `touch` or `editor`) and the short
`message` shown on the display. The outer `session` identifier changes after
a receiver restart.

```sh
curl --fail-with-body --request POST "$BASE/inputs/next"
curl --fail-with-body "$BASE/inputs"
```

## Read or change hardware

The hardware routes return a JSON object with these maps.

| Map | Contents |
| --- | --- |
| `profile` | Effective options passed to the driver |
| `cli` | Explicit matrix command-line options |
| `defaults` | The application's built-in matrix defaults |
| `overrides` | Options from the saved hardware profile |
| `inputs` | ESP32 port, optional IR assignments, brightness step and cycle interval. An empty map disables inputs. |

Configure the port locally as described in the [ESP32 guide](../esp32-inputs/README.md).

`PUT /hardware` replaces the override map with the supplied object.
Omitting a key removes its override. An empty object restores all startup
values. The precedence is profile overrides, explicit command-line options,
application defaults, then the driver defaults. The receiver stays online
during reinitialization. A driver startup failure leaves the old profile
selected and the supervisor attempts to restore its driver.

```sh
curl --fail-with-body "$BASE/hardware"
curl --fail-with-body --request PUT "$BASE/hardware" \
  --header 'Content-Type: application/json' --data '{"brightness":60}'
```

| JSON key | Command-line flag | Type or accepted range |
| --- | --- | --- |
| `rows` | `--rows` | Integer 1–255, defaults to 64 |
| `cols` | `--cols` | Integer 1–65,535, defaults to 64 |
| `chain` | `--chain` | Integer 1–255, defaults to 2 |
| `parallel` | `--parallel` | Integer 1–3, defaults to 2 |
| `hardware_mapping` | `--hardware-mapping` | String, defaults to `regular` |
| `brightness` | `--brightness` | Integer 1–100, defaults to 100 |
| `pixel_mapper_config` | `--pixel-mapper-config` | String |
| `panel_type` | `--panel-type` | String |
| `multiplexing` | `--multiplexing` | Integer 0–255 |
| `row_address_type` | `--row-address-type` | Integer 0–255 |
| `scan_mode` | `--scan-mode` | Integer 0 or 1 |
| `gpio_slowdown` | `--gpio-slowdown` | Integer 0–60 |
| `pwm_bits` | `--pwm-bits` | Integer 1–11 |
| `pwm_lsb_nanoseconds` | `--pwm-lsb-ns` | Integer 1–4,294,967,295 |
| `limit_refresh_rate_hz` | `--refresh-limit` | Physical panel scan cap in Hz, integer 0–10,000. Zero means unlimited. |
| `disable_hardware_pulsing` | `--no-hardware-pulse` | Boolean |

Strings must be printable and at most 256 characters. These limits describe
the API validator. The driver also checks options against the active hardware
and its supported combinations.

## Response codes

| Code | Meaning |
| --- | --- |
| `200` | Preview or hardware response |
| `204` | Asset found or write accepted, with an empty body |
| `400` | Invalid JSON, layout, profile or digest, or incomplete upload |
| `403` | Origin or loopback host check failed |
| `404` | Unknown path, missing asset, or hardware routes on a preview-only receiver |
| `412` | Layout revision or automatic sync conflict |
| `413` | Request size outside the permitted limit or hardware message too large |
| `500` | Receiver I/O error, profile save error, or driver start failure |
| `501` | HTTP method has no handler |
| `503` | Hardware request in progress or supervisor unavailable |

Hardware errors with a body use a JSON object with an `error` string. Asset and
layout errors with a body use plain text.
