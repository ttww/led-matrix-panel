# LEDI Python display client

The native Python client is the **smaller memory footprint solution for
512 MB systems**. It shares LEDI's Pillow widget renderers. Pygame presents
the finished image through SDL2/KMSDRM and reads the touchscreen. The client
runs on Raspberry Pi OS Lite without a desktop, compositor or browser.
The [browser kiosk](../deploy/wecki-kiosk/HOWTO.md) remains available.

## Why use the native client on a 512 MB Pi?

On `wecki` (Raspberry Pi 3 A+, Raspberry Pi OS Lite, 800 × 480 DSI), the
Python client left enough memory for the active matrix scene to run without
swapping. These are snapshots from separate runs on 23 December 2026.

| Display process(es) | Resident RAM (PSS) | Swapped (SwapPSS) | PSS + SwapPSS |
| --- | ---: | ---: | ---: |
| Chromium and Cage combined | 153 MiB | 232 MiB | 385 MiB |
| Python client with OpenGL ES 2 | 131 MiB | 0 MiB | 131 MiB |

The combined footprint fell by about **66%**. The Pi compresses swapped
pages in RAM using zram, so the 254 MiB difference includes uncompressed
swap data. Physical RAM savings are smaller. In a separate 75-second
sample after a client restart, the system had 176–193 MiB available and
performed no swap reads or writes. The client used 118–125 MiB PSS.

- **Fast startup.** On three service restarts the native client loaded the
  cached five-layer scene in 2.2–3.4 seconds. Cage took 3.6–6.5 seconds
  just to set the display mode. The journals record different milestones.
  Neither measures the first visible frame or the full Pi boot time.
- **Local rendering.** The Pi draws the clock and animations at panel
  resolution. It receives scene and state changes over WebSocket and
  reuses assets by hash, avoiding a download for each animation frame.
- **Cached color correction.** When only the ticker moves, the client
  recomposes its strip from the intersecting layers and updates saturation
  there. It tracks the whole image's mean luminance for contrast. A change
  in that rounded mean or ambient brightness updates the output through a
  256-entry lookup table per channel. Touch marks stay outside the cache.
  At most two extra RGB canvases are retained, independent of layer count.
- **Offline operation.** After the first sync the last scene can start
  without LEDI. In room mode, scheduled alarms, snooze and stop also work
  locally with a correctly set clock. Remote controls require a connection.

On the same Pi, rendering the 800 × 480 `Sayings-Clock` scene with ART,
a clock and a scrolling ticker took about 21–23 ms of CPU time per frame
with the cache, down from 123 ms. The test used 135% saturation, 167%
contrast and 13.8% brightness with a loaded image. These timings exclude
SDL presentation and loading the next slide.

## Select the source on wecki

Open the [editor](http://ledi.local:8765/editor) and select **wecki** under
**Display**. The preview and **Scene** menu follow its current source.
Choose **Switch to Room** for independent scene selection, or **Switch to Mirror**
to follow the matrix. Both use the same scene library. The same setting is available under
**Displays → Content source**. A direct [Room bookmark](http://ledi.local:8766/editor)
can also edit Room scenes while the panel is mirroring the matrix.
The selection saves automatically. The live status shows the connected
source. An offline client picks up the selection when it reconnects.

Switching keeps the client running. The last complete scene stays on screen
until the other receiver is ready. Both sources have separate local storage.
After a restart the client can load its last working source offline.
**Room alarms only play on wecki while Room is active.** Check the live
status before relying on a wake-up alarm.

On a standard installation, `ledi-mode mirror` and `ledi-mode room` on
the client change the same setting through the matrix editor API.

**Mirror** follows scene selection, clock, weather, button states and automation
overlays. Power, wake-up gestures and control feedback belong to each display.
A scene change from the touchscreen changes the shared scene.
The layout is rasterized again at the actual touchscreen resolution.
Independent random simulations such as Game of Life can differ in detail.

**Room** has its own scene selection, alarm schedule, audio settings and Home Assistant
connections. Tap the clock to switch between Bedside and Night. Configure the
light entity under Connections and the button's touch events before using it.
Configure alarms in the room editor. Set the alarm volume and check the master
mute setting. The alarm audio device is selected locally, preferring the analog
headphone jack. LEDI handles any configured wake-up light. Ordinary sound
previews and automation audio still belong to the receiver.

## One device profile across both modes

Open **Displays** in either editor. Select `wecki`. Changes apply live and save automatically.
The two services share `/var/lib/led-matrix-pi/receiver/displays.json` through
`LEDI_DISPLAYS_FILE` on the room receiver. The adjacent `layout.json` contains
the scene library and display-specific `start_scenes`. Both editors share the
same uploaded images and fonts in `assets/`. Selecting a scene leaves other
independent displays unchanged. Editing a shared scene updates all its users.
Both processes must run as the same user and have write access to the parent directory. Use a unique
`CLIENT_ID` for each screen and keep it unchanged when switching sources.
The profile is cached by ID under `/var/lib/ledi-client`. Only the scene,
assets and alarms use separate caches per endpoint. **Display on** applies
across both modes and survives restarts. Transient messages are never replayed
from the offline cache.

Rotation applies clockwise after drawing. Quarter turns swap the logical
dimensions, including artwork selection. Touches are transformed back
before gesture detection. The client reads a local numeric value from
`/var/lib/ledi-client/ambient-lux.txt` once per second in every mode.
Lux mode falls back to solar if the file is absent or invalid.
A local I²C sensor reader can supply this file and should remove it when
readings stop. The client sends its own lux, applied brightness, target and
brightness source to LEDI even when the picture is static. The Room editor
and rules use these readings in both modes. Reports expire after six seconds.
Adjust brightness manually or choose **Follow matrix brightness in Mirror only**
to use the already scaled matrix level. Room mode always uses the device
settings. The Night scene applies 25% of that level. Brightness gestures
on the touchscreen adjust its own profile and turn off following.

For existing installations, update the server service definition as described
below. Then refresh the client without changing its mode or configuration.

```sh
./python-client/copy.sh wecki
ssh -t wecki 'sudo ./ledi-client-stage/python-client/update.sh'
```

## Architecture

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

The example shows multiple rooms. Each room uses its own receiver process,
storage directory, HTTP port, WebSocket port and client ID. Multiple displays
can mirror the same matrix. The supplied services configure the matrix and
one independent room called `wecki`.

## Installation

Use a **trusted LAN**. The editor and native endpoints do not authenticate
peers or encrypt traffic. A client ID selects a profile and is not a password.
Keep the ports off the public Internet. Use matching project versions on both
hosts and enable time synchronization in the same time zone.

### LEDI server

The example assumes the existing matrix service and Python environment under
`/home/pi/led-matrix-panel`. Run from the repository root on the development
machine. The server installer restarts the matrix service once.

```sh
./copy_to_ledi.sh
ssh -t pi@ledi.local 'cd led-matrix-panel && sudo ./python-client/install-server.sh'
```

The installer adds `LEDI_WS_PORT=8767` to the matrix service through a systemd
drop-in. The separate `ledi-room.service` starts the existing receiver with
HTTP port 8766, `LEDI_WS_PORT=8768`, `LEDI_ROOM_ID=wecki`, and state under
`/var/lib/ledi-room`. The [room example](../deploy/room.json) is only a fallback
when the shared library does not exist. Each receiver registers its WebSocket
port in the shared profiles. The source selector appears for devices with a
dedicated room receiver on the same host. Each HTTP port still has a web editor
and browser kiosk. With no WebSocket port configured, existing receivers
keep their original HTTP-only behavior.

### Touchscreen Pi

Tested with the Raspberry Pi 3 Model A+, Raspberry Pi OS Lite (Trixie arm64),
a DSI 800 × 480 touchscreen and a 512 MB board. Use SSH, since installation
takes over the first virtual console. Check that the KMS driver is active,
the display is connected, and `ledi.local` resolves. On a fresh image run
`sudo apt-get update` and install `rsync` before staging the files.

```sh
./python-client/copy.sh wecki
ssh -t wecki 'sudo ./ledi-client-stage/python-client/install.sh'
ssh wecki 'systemctl status ledi-client.service --no-pager'
```

The installer uses Debian packages for Pygame, Pillow, WebSockets, Mesa and
ALSA. Only the shared runtime, fonts, sound samples, catalog index, seasonal
images and native client are needed. The installed service runs as
`ledi-client` under `/opt/ledi-client`. It disables the old console kiosk
if present. To switch back, disable the native service and follow the
[browser installer](../deploy/wecki-kiosk/HOWTO.md).

Edit `/etc/default/ledi-client` to change the server, client ID, resolution
or frame rate. Restart with `sudo systemctl restart ledi-client.service`.

The service uses `FPS=12` normally and `LEDI_TICKER_FPS=30` while text
scrolls. To reduce CPU use on a slower Pi, set `LEDI_TICKER_FPS=20` in
the same file. The scrolling rate is bounded by the base rate and 30 fps.
The client uses a local clock for smooth motion between matrix ticks,
updates only changed screen regions when possible and prepares replacement
ART slides in a background thread. The configured pause between sayings
still applies. During this pause the client returns to the base rate.

Use the following command for a manual test from the installed directory
with the service stopped and the console available.

```sh
cd /opt/ledi-client
sudo -u ledi-client env SDL_VIDEODRIVER=kmsdrm PYTHONPATH=src:python-client \
    SDL_RENDER_DRIVER=opengles2 SDL_FRAMEBUFFER_ACCELERATION=opengles2 LEDI_TICKER_FPS=30 \
    python3 -Bu -m led_matrix --output client --server ws://ledi.local:8767 \
    --client-id wecki --width 800 --height 480 --fps 12 \
    --receiver-dir /var/lib/ledi-client
```

## Protocol and offline behavior

The client opens a WebSocket and exchanges version 1 JSON messages. LEDI
does not send rendered frames. A worker handles networking and asset downloads
while the main thread continues to draw the last complete scene.

| Message | Direction | Contents |
| --- | --- | --- |
| `HELLO` | Client → LEDI | Protocol version, display ID, physical width and height, device profile and source switching support |
| `SOURCE` | LEDI → client | Reconnect to the selected WebSocket port on the configured host |
| `CONFIG` | LEDI → client | Active scene, output multipliers, device profile, layout revision, visible widgets, double-tap hit boxes, asset hashes and optional room schedule |
| `STATE` | LEDI → client | Weather, power, brightness, controls, overlay effects and optional live editor geometry (`drag`) |
| `DISPLAY` | Client → LEDI | Applied brightness, target, brightness source, local lux and the client's Pi readings (`system`) |
| `HEARTBEAT` | LEDI → client | Receiver timestamp and animation phase, every ten seconds |
| `EVENT` | Client → LEDI | Touch coordinates and gesture with scene and revision, or alarm commands |
| `RESULT` | LEDI → client | A dot at the gesture's starting point turns green for an accepted action or red for a miss or rejection |

The client samples its own Pi every two seconds. **Pi Status** uses these
readings in Mirror and Room, including when displaying a cached scene
offline. While connected, the client reports them even when the layer is hidden.

If every tap shows a red dot, check **Touch events → Tap** on the active
scene's widgets in the corresponding editor. A mirror uses the matrix
scene's bindings. An unassigned widget has no tap action by default.

### Touch feedback timing

Touching the screen draws a white contact marker immediately. An arrow
tracks swipes anywhere on the display. Swipe left for the next scene,
right for the previous scene, up for brighter and down for dimmer. A ring
fills over 600 ms for a long press. On release the marker turns green with
a check for success or red with a cross for a miss or rejection. The result
stays visible for 650 ms. While an alarm rings, tap to snooze, hold to stop
or tap the Stop button. Swipes are ignored. These controls work offline.

The client sends a tap on release unless the contact falls inside a
double-tap area. Only there does it wait up to 280 ms for a second touch
on the same target. Holds and swipes skip this delay. LEDI sends normalized
rectangles in hit-test order and keeps action details on the receiver.
Older receivers omit `double_taps`, so the client retains the delay across
the screen until the receiver is updated.

### Cached assets and offline use

A missing asset is fetched via `GET /client/assets/<sha256>` on the same host's
HTTP port. The client checks its size and digest before atomic installation.
A gallery downloads the selected slide on demand. With **Image mode → auto**,
the receiver selects the variant for each client's window. For example, an
800 × 480 client gets the 3640 × 2048 artwork and crops its outer sides, while the
square matrix shows the corresponding square master. The client needs no
local copy of the full artwork collection.

Fonts, images, alarm WAVs
and the last scene are retained under `/var/lib/ledi-client`. The client
reuses unchanged layers and skips presentation on an unchanged screen.

After the first successful sync the client can restart offline. The clock
and animations continue locally. Weather and remote states can go stale.
Light commands are not queued while offline. In room mode the client keeps
the schedule and plays alarms locally, including offline snooze and stop.
The Pi needs a correct clock. Without a battery-backed RTC a cold boot while
offline may give an incorrect time. Check `timedatectl` and test the speaker
before relying on the alarm.

## Diagnostics

On the Pi 3 A+ with the DSI panel, keep both SDL settings above. Pygame
uses a window surface for the final frame. With the software renderer the
service could receive scenes while the panel stayed backlit and black.
Check for visible, changing content after restarting the service.

```sh
journalctl -u ledi-client.service -n 30 --no-pager
kmsprint
aplay -l
pid=$(systemctl show -p MainPID --value ledi-client)
sudo grep -E '^(Pss|SwapPss):' /proc/"$pid"/smaps_rollup
sudo grep write_bytes /proc/"$pid"/io
```

PSS counts shared pages proportionally. Compare the sum for all browser
and compositor processes with the Python process. Inspect swap separately.
A single reading depends on the active scene, reclaimable graphics libraries
and recent memory pressure.
