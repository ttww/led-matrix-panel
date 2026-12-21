# Operating modes

## Local preview

Run `./start.sh` and open [the editor](http://127.0.0.1:8765/editor)
or [the preview](http://127.0.0.1:8765/). The local receiver starts from
`layout.json` and saves edits under `.receiver/web`. Use a separate
`--receiver-dir` to try a different startup layout.

Running `python -m led_matrix` directly defaults to receiver mode with
`.receiver` as its storage directory. Pass `--layout layout.json` to seed
it when there is no saved layout. Otherwise a fresh receiver starts empty.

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
Each manual selection starts a five-minute timer on the receiver.
After expiry the current [automation rules](automations.md) select the set.
**Save** makes the displayed set the default. **Power** is independent
of the timer and resets on restart.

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

On LEDi's Pi 3 B+, the analog jack shares a hardware resource with
hardware-timed matrix pulses. The active hardware profile uses
`disable_hardware_pulsing: true`. The systemd drop-in
`/etc/systemd/system/led-matrix.service.d/ledi-analog.conf` loads
`snd_bcm2835` with `enable_headphones=1 enable_hdmi=0` before the service
starts. The original boot settings and module blacklist remain in place.
The application requires software-timed pulses while that module is loaded.

To migrate to USB, select the USB output in **Sounds**, save and test it.
To recover hardware pulse timing on this installation, remove the analog
drop-in, reload systemd and reboot. Verify that `snd_bcm2835` is absent
before clearing **Disable hardware pulsing** in the hardware editor.
