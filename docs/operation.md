# Operating modes

## Local preview

Run `./start.sh` and open [the editor](http://127.0.0.1:8765/editor)
or [the preview](http://127.0.0.1:8765/). The local receiver starts from
`layout.json` and saves edits under `.receiver/web`. Use a separate
`--receiver-dir` to try a different startup layout.

Running `python -m led_matrix` directly defaults to receiver mode with
`.receiver` as its storage directory. Pass `--layout layout.json` to seed
it when there is no saved layout. Otherwise a fresh receiver starts empty.

## Native touchscreen

For a smaller memory footprint on 512 MB systems, see the
[Python client](../python-client/README.md). It can follow the live matrix
or use an independent room profile. Both profiles also support the browser
kiosk described below.

## Touchscreen alarm clock

Start a dedicated receiver with `./start.sh room` for local tests. On a Pi
in a trusted LAN use `./start.sh room --bind 0.0.0.0` as a regular user.
The local web and room receivers share the scene library, assets and display
profiles in `.receiver/web`. The [room example](../deploy/room.json) is a
fallback when there is no saved library. Room keeps its own selection,
connections, sounds and alarms. Its private files live in `.receiver/room`.
The HTTP editor has no login. Restrict access to trusted devices.

In the Pi desktop session, run `./deploy/kiosk.sh 800 480` after the receiver
starts. The script opens local Chromium in kiosk mode. Set `PORT` if you
changed the receiver port. Keep the receiver running even if the browser
closes. Disable desktop screen blanking for an always-visible clock.
The night set dims the rendered image. Physical backlight control depends
on the display and is separate.

| Browser | URL |
| --- | --- |
| Local touchscreen | [Kiosk](http://127.0.0.1:8765/kiosk?width=800&height=480) |
| Remote computer | [Editor](http://bedside.local:8765/editor?width=800&height=480) (replace `bedside.local` with the Pi hostname) |
| Portrait test | [480 × 800 preview](http://127.0.0.1:8765/?width=480&height=800) |

Each URL controls only that browser's render size. The layout uses the same
128 × 128 coordinate grid for all screens. A layer occupying half the width
uses half the available pixels. The Pi still drives a connected matrix at
its native resolution. The editor keeps its drag and resize behavior.
Use **Kiosk** to test touch actions. Ordinary previews ignore gestures.

In a desktop browser the kiosk shows the mouse by default. A hand cursor
indicates a tap binding. A green check marks an accepted gesture and a red
cross marks a miss or rejection. The indicator appears only on the browser
that sent the gesture. Use `mouse=1` to show the cursor or `mouse=0` to hide
it, as the Pi launcher does. Add `feedback=0` to disable the markers.
For example, try [the kiosk with a mouse](http://127.0.0.1:8765/kiosk?width=800&height=480&mouse=1).

### Configure a room

1. Tap the clock to switch between **Bedside** and **Night**. Swipe anywhere,
   including empty space. Left selects the next scene, right the previous
   scene. Up and down adjust brightness on the touched display. A mirror
   shares its source's scene selection. Room has its own selection.
2. Open **Alarms** in the editor. Add a weekly schedule or one date.
   Choose a sound, volume, fade-in time, snooze interval and optional sunrise.
   **Save alarms** applies the schedule across all sets. The Alarm layer
   displays the next alarm. Hiding it leaves the schedule active. Under
   **Touch events**, choose **Toggle alarm** and pick a local alarm by
   name and time. This saves its enabled state. **Skip next alarm** skips
   one occurrence. A shared scene cannot toggle an alarm on another display.
3. Check the Pi clock and time zone. Test the speaker with **Sounds**.
   The receiver plays audio through ALSA without a browser or HA connection.
   Alarms ignore quiet hours and respect master mute and volume. The kiosk
   displays the sunrise effect and **Snooze** and **Stop** controls.
   While ringing, tap to snooze or hold for 600 ms and release to stop.
   The Stop button also works with a single tap. Swipes are ignored.
   A ringing alarm times out after 30 minutes. Snoozes and dismissals survive
   a restart. A new alarm must be observed during its scheduled minute.
4. To use the light button, enable Home Assistant under **Connections**.
   Allow your exact light entity and replace the example `light.bedroom`
   in **Button / Switch → Touch events → Tap**. Switch style reads its
   HA tap target and displays a dash when unavailable. The same allowlist
   applies to the optional wake-up light. No targets are enabled by default.
5. Duplicate the button for other lights, or assign tap, double tap
   and long press to any visible widget. The frontmost
   widget with a binding for the gesture receives it. A long press takes
   600 ms and fires on release. MQTT actions publish a non-retained payload
   to one allowed topic. An offline command is rejected.

## Color comparison

In **Displays**, choose a device and select **Panel → Output → color calibration**.
The physical display and kiosk apply their brightness and color correction
to the 6 × 6 chart. Editor previews show the original chart at full intensity.
The preview in **Displays** also ignores RGB and gamma on regular scenes.
Use manual brightness for consistent photos. Under **Color calibration**,
adjust Red, Green and Blue to balance the gray patches. Gamma above 1.00
brightens midtones, below 1.00 darkens them. Edits are saved live for this
display in both Room and Mirror. **Reset RGB and gamma** restores just the
three gains to 100% and gamma to 1.00.

**Show reference** opens the same sRGB patches in the browser at full
intensity, independent of the selected device. Click or press Escape to return. If full screen is unavailable, the
chart fills the browser viewport. On a Mac, turn off True Tone and Night Shift
and keep the screen brightness fixed. Use the same camera exposure and white
balance for all photos. Set **Output** back to **layout** on each display when done.

## Raspberry Pi

Run `./start.sh matrix` on the Pi or use the
[systemd unit](../README.md#install-the-systemd-service-on-the-pi).
Open [the Pi editor](http://ledi.local:8765/editor) on a trusted LAN.
It edits the running receiver directly. The local preview on your computer
has its own independent storage. Use the [HTTP API](http-api.md) to
transfer layouts and assets between receivers.

The preview shows the frame before physical rotation or scaling.
**Hardware** manages the driver profile. **Previous** and **Next**
cycle through sets alphabetically just like the physical scene buttons.
Each manual selection takes priority for five minutes. After that, an active
[automation rule](automations.md) can temporarily select a different set.
With no set rule active, the last manual choice stays on screen.
**Save** makes the displayed set the startup default. **Power** is independent
of the timer and resets on restart.

### Layered preview

The editor, kiosk and ordinary browser preview use the same canvas renderer.
The receiver draws each widget at the requested size. A single open
`/layers` request carries changed tiles and, on the kiosk, touch and alarm
status. Seeing this request as pending in browser developer tools is normal.
Browsers retain decoded images in memory, including both phases of a blinking
clock. New animation frames such as a moving gaze still need new pixels.
Switching away from the tab closes the stream. Returning starts a fresh scene.
The previous scene stays visible until all new PNGs are ready. Dragging and
resizing use the existing tile until release. The editor sends the latest
geometry at most every 50 ms to the matrix, browser viewers and native clients
showing the same set. A stationary drag renews the preview every 750 ms.
Only the final layout goes through normal saving. **Layer opacity** affects the
entire widget, including the background. **Text opacity** only affects text.

For a direct comparison, add `?driver=frame` (or `&driver=frame` after the
dimensions) to use the receiver's complete PNG. Browser color filters and
alpha rounding can differ slightly from Pillow, especially for contrast.

The matrix keeps its own 128 × 128 render loop. It reuses the longest unchanged
sequence of lower layers, up to 32 intermediate RGB images. Animations that
depend on simulation state always run. Brightness and button feedback apply
after composition. Web requests use snapshots and never publish partial frames
to the matrix.

### Connect the optional ESP32 input controller

Follow the [wiring, PlatformIO setup and flashing guide](../esp32-inputs/README.md).
The ESP32 reads the buttons and VEML7700. Set the input GPIOs in the firmware
profile. Matrix mode automatically detects one Espressif USB Serial/JTAG
device (`303a:1001`). To [override the port](../esp32-inputs/README.md#configure-the-matrix-receiver),
set `esp32_port` in `.hardware-inputs.json` next to the Pi's startup layout.
Use `{}` to disable inputs. Use `--input-config /path/to/inputs.json` for another file.
Restart the matrix application after changing the serial port. The receiver
ignores legacy Pi GPIO and I²C settings and logs a warning.

## Standalone operation

The Pi uses its persisted receiver layout and cached assets if available.
Otherwise it loads its startup layout from `--layout` (default `layout.json`),
or the demo if that file is missing. The hardware profile is stored independently.
The last received layout is saved after two seconds without layout changes,
and also on a graceful shutdown if it is still pending.

```mermaid
flowchart TD
    Browser["Browser on a network computer"] -->|Optional HTTP GET| Receiver
    subgraph Remote["Standalone Raspberry Pi"]
        Layout["Saved receiver layout and assets<br/>or startup layout and assets"] --> Receiver["HTTP receiver and renderer"]
        Receiver --> Driver["LED driver process"]
        Profile["Hardware profile"] --> Driver
        Driver --> Panel["RGB matrix"]
    end
```

You can close the browser. Opening the Pi's browser
preview has no effect on the running layout. To keep the last published state
after reboot, leave the receiver directory and its asset cache in place.

See the [HTTP API reference](http-api.md) for request formats and responses.

## Audio output

The Linux receiver uses ALSA `aplay` from `alsa-utils` and needs write
access to the selected playback device. **Sounds** lists ALSA card IDs and
PCM device numbers. Automatic selection prefers Headphones, then the first
non-HDMI device. A pinned output stays selected across card renumbering.
Device discovery runs again when playing and when opening the sound panel.

### USB audio with hardware PWM

The Raspberry Pi 3 B+ reference configuration uses USB Audio (`Device:0`)
and [hardware PWM for the panel](../README.md#reducing-panel-flicker).
The analog audio driver `snd_bcm2835` conflicts with hardware PWM.

On the reference system, the systemd drop-in
`/etc/systemd/system/led-matrix.service.d/ledi-analog.conf` explicitly
loads the analog driver at service startup, even with `dtparam=audio=off`
and a module blacklist. The disabled copy ends in `.conf.disabled`
and has no effect on startup.

#### Configuration procedure

1. Select the USB output in **Sounds**, save the selection and test playback.
2. Check `systemctl cat led-matrix.service` for an `ExecStartPre` command
   that loads `snd_bcm2835`. If present, disable the corresponding analog
   audio drop-in, run `sudo systemctl daemon-reload` and reboot the Pi.
3. Run `lsmod | grep '^snd_bcm2835 '`. Proceed only if the command produces
   no output. The application requires software timing while the module is loaded.
4. In **Hardware**, clear **Disable hardware pulsing** and apply the profile.
5. With the display running and the `regular` GPIO mapping selected, verify
   that `pinctrl get 18` reports `GPIO18 = PWM0`.
