# ESP32 input controller

> [!WARNING]
> **Check the board before soldering or flashing. The default has changed.**
> Use the [Waveshare C3-Zero](#waveshare-esp32-c3-zero-perfboard) with
> `esp32-c3-zero` (default) or the [SuperMini](#esp32-c3-supermini-perfboard)
> with `esp32-c3-supermini`.
> The Waveshare ESP32-C3-Zero has a different physical pinout. Mounting it
> component-side down can move the power row to the other side, but it does
> **not** make the GPIO positions match. Do not plug it into a SuperMini
> socket. [Check both supply voltages first](#check-the-board-before-mounting).

The Joy-IT RB-MatrixCtrl uses the Pi's I²C pins for RGB data on its third HUB75
output. With all three outputs enabled, it uses BCM GPIO 2–27. The ESP32 reads
the VEML7700 and debounces the buttons locally. One USB data cable powers the
ESP32 and carries all input events to the Pi. The serial monitor can also
show the IR receiver level and decoded remote commands.

## Check the board before mounting

Hold the bare module with USB-C at the top. Identify the row marked **5V,
GND, 3V3** using the printed labels and the pinout for your board revision.
The solder view is what you see after turning the board over left to right.

| Module | Component side facing you | Solder side facing you |
| --- | --- | --- |
| SuperMini shown below | Top right | Top left |
| [Waveshare ESP32-C3-Zero](https://docs.waveshare.com/ESP32-C3-Zero#pinout) | Top left | Top right |

**USB-C voltage check** — Positions 1–3 here count down the verified power
row from the USB-C end. They are local positions, not GPIO numbers.

1. Disconnect the carrier, sensor and any external supply. Power only the
   bare module via USB-C. Set the multimeter to DC volts.
2. Keep the black probe on **position 2 (GND)**. Touch the red probe to
   **position 1 (5V)** for about **5 V**, then **position 3 (3V3)** for
   about **3.3 V**. Avoid bridging adjacent pins.
3. If either reading is missing, negative or unexpected, unplug USB-C and
   check the orientation, ground reference and header joints. Do not feed
   power into a pin to compensate for a missing reading.
4. Unplug USB-C before mounting. For a face-down installation, use a custom
   layout with clearance for the components and USB plug. Trace every GPIO
   by label. With power disconnected, check continuity from each module pad
   to its intended header before connecting the sensor.

## Wiring

The GPIO numbers below refer to the ESP32 board labels. Connect each momentary
button between its GPIO and GND. The firmware enables the internal pull-ups.

| Device | Wire or signal | Waveshare C3-Zero | C3 SuperMini | Classic ESP32 Dev Module |
| --- | --- | --- | --- | --- |
| VEML7700 | Orange · VIN | 3.3 V | 3.3 V | 3.3 V |
| VEML7700 | 3VO (output) | Unconnected | Unconnected | Unconnected |
| VEML7700 | Blue · GND | GND | GND | GND |
| VEML7700 | Green · SCL | GPIO 5 | GPIO 1 | GPIO 22 |
| VEML7700 | Yellow · SDA | GPIO 4 | GPIO 0 | GPIO 21 |
| Previous scene | Switch to GND | GPIO 0 | GPIO 4 | GPIO 25 |
| Next scene | Switch to GND | GPIO 21 (TX) | GPIO 5 | GPIO 26 |
| Power | Switch to GND | GPIO 2 | GPIO 3 | GPIO 32 |
| IR receiver | Signal | GPIO 20 (RX) | GPIO 6 | GPIO 27 |
| PIR motion sensor | Active-high OUT | GPIO 7 | GPIO 7 | — |

Use a 3.3 V-compatible VEML7700 breakout with I²C pull-ups to 3.3 V.

Connect PIR OUT to the GPIO in the table and share GND. Use a 3.3 V logic output and
power the sensor according to its datasheet. The internal pull-down keeps
an unused input low, so an unplugged PIR also reads as idle. Both C3
profiles enable this input. Remove the `-DINPUT_PIR_PIN` line to disable it.

### Waveshare ESP32-C3-Zero perfboard

![Waveshare ESP32-C3-Zero pinout showing RX on GP20 and the onboard WS2812 on GP10](images/ESP32-C3-Zero-Pinout.png)

Connect the KY-022 signal to **GP20 (RX, pad 17)**, the second pin from
the top on the right in this view. The onboard WS2812 RGB LED uses GP10.
The C3-Zero firmware turns it off at startup and disables IR feedback flashes.

With USB-C at the top and the components facing you, count down the left
header. **SDA is the second pin from the bottom (GPIO 4, pad 8)** and
**SCL is the bottom pin (GPIO 5, pad 9)**. On the right header, **PIR OUT
goes to GPIO 7, second from the bottom** (pad 11 in the
[Waveshare pinout](https://docs.waveshare.com/ESP32-C3-Zero#pinout)).

> [!WARNING]
> Leave GPIO 18 and 19 free for native USB. **Pad 16 in the Waveshare
> pinout is GPIO 19 (USB D+).** GPIO 16 is internal to the flash interface.
> Neither is available for a PIR sensor. Disconnect power before rewiring.
>
> The top two pins on the right are TX (Next) and RX (IR). Use native USB
> for the monitor and leave UART0 disconnected. Release Next and Power
> during power-up, reset and flashing. TX can drive boot messages before
> the firmware sets it to input, and [GPIO 2 is a strapping pin](https://docs.espressif.com/projects/esp-idf/en/latest/esp32c3/api-reference/peripherals/gpio.html).

**Component side** — Use two nine-pin headers. Keep the ceramic antenna
clear of copper and carrier material. The two 4.7 kΩ pull-ups are optional
if the breakout already provides suitable pull-ups.

![Waveshare ESP32-C3-Zero component side with SDA on GPIO 4 and SCL on GPIO 5](images/ESP32-C3-Zero-Component-Side.png)

**Solder side** — Keep USB-C at the top. The power pins are now on the
right. R1 connects SDA to 3V3 and R2 connects SCL to 3V3. Leave the sensor
header's NC pad empty. Use insulated jumpers at crossings.

![Waveshare ESP32-C3-Zero solder side with GPIO 4 and 5 on the lower right](images/ESP32-C3-Zero-Solder-Side.png)

### ESP32-C3 SuperMini perfboard

Use two eight-pin headers and the `esp32-c3-supermini` profile.
This layout keeps SDA/SCL on GPIO 0/1 and Previous/Next on GPIO 4/5.
Keep the USB-C connector at the top in both views. The IR (GPIO 6) and
PIR (GPIO 7) headers are separate. The five-position sensor header
uses four wires. Leave the position marked NC (3VO) empty.

**Component side** — Place the three button headers on the left. Each
pair has GND on the left and the signal on the right.

![SuperMini component side with button, IR, PIR and VEML7700 headers](images/ESP32-C3-Component-Side.png)

**Solder side** — Flip the board left to right. Join the right-hand pins
of all three button headers with the blue GND wire. Run the white signal
wires directly to the left-hand pins.

![SuperMini solder side with the shared button ground on the right](images/ESP32-C3-Solder-Side.png)

### SuperMini variant with external I²C pull-ups

Use this layout to test whether stronger pull-ups help the sensor respond.
Check the breakout for existing pull-ups first. Additional resistors act in
parallel with them. Disconnect power before soldering.

| Part | Value | Signal end | Supply end |
| --- | --- | --- | --- |
| R1 (lower) | 4.7 kΩ | Yellow SDA, GPIO 0 | Orange 3V3 |
| R2 (upper) | 4.7 kΩ | Green SCL, GPIO 1 | Orange 3V3 |

Mount each resistor across four 2.54 mm intervals (10.16 mm lead spacing).
Keep the signal wires connected directly to the sensor. Leave NC empty.

![Component side with R1 and R2 above the VEML7700 header](images/ESP32-C3-Component-Side-Pullups.png)

On the solder side, connect the orange supply ends to the same 3V3 rail.
Use insulated wire where paths cross. Only the solder pads are junctions.

![Solder side showing separate SDA and SCL pull-ups to 3V3](images/ESP32-C3-Solder-Side-Pullups.png)

The firmware stays the same. Press `s` in the serial monitor to
[repeat the scan](#diagnose-the-i²c-bus) and check for address `0x10`.

## Configure the pins

Edit [platformio.ini](platformio.ini) and rebuild and flash after a change.
Edit only the matching `[env:...]` section. Each `-DINPUT_*_PIN` flag selects an ESP32 GPIO number.
`INPUT_IR_PIN` selects the IR input. Startup and `s` sample its raw level
with an internal pull-up. The decoder runs continuously.

To remap I²C, change `INPUT_SDA_PIN` and `INPUT_SCL_PIN` to two unused,
output-capable GPIOs and move the wires to match. The firmware passes both
numbers to [Wire.begin](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/i2c.html)
at 100 kHz. No C++ or Raspberry Pi configuration change is needed.

## Build and flash on macOS

From the repository root, close any active serial monitor and run

```sh
cd esp32-inputs
export PATH="$HOME/.platformio/penv/bin:$PATH"
pio device list
PORT=/dev/cu.usbmodem101
pio run -e esp32-c3-zero -t upload --upload-port "$PORT"
pio device monitor --port "$PORT" --baud 115200
```

Use the actual `/dev/cu.usbmodem…` port listed for `303A:1001`.
Upload includes compilation. Press `s` to print the pin numbers and
instantaneous input states, then scan I²C. Press Ctrl+C to exit.
If needed, hold BOOT, tap RST, release BOOT and check the port again.

## Build and flash on ledi

On the development machine, run `./copy_to_ledi.sh` from the repository root.
It copies the firmware sources and this guide to the existing Pi checkout
and excludes local PlatformIO build files. Connect the controller to a USB
port on the Pi with a data cable.

### Install PlatformIO once

Log in with `ssh pi@ledi.local`. Use the Pi's IP address if mDNS is unavailable.
On Raspberry Pi OS, run the following as the account that will flash the board.

```sh
sudo apt update
sudo apt install -y python3-venv git curl
python3 -m venv "$HOME/.platformio/penv"
"$HOME/.platformio/penv/bin/python" -m pip install --upgrade pip platformio uv
sudo usermod -aG dialout "$USER"
```

Log out and reconnect so the group change takes effect. If USB permissions
still prevent access, install the [PlatformIO udev rules](https://docs.platformio.org/en/stable/core/installation/udev-rules.html)
and reconnect the board.

### Compile

Use `BOARD=esp32-c3-zero` for the Waveshare board (default). For other boards,
replace the assignment below with `BOARD=esp32-c3-supermini` or `BOARD=esp32dev`.
Run these commands in the same SSH session. The first build downloads the
toolchain and framework. A single build job limits memory use on the Pi 3.

```sh
cd ~/led-matrix-panel/esp32-inputs
export PATH="$HOME/.platformio/penv/bin:$PATH"
pio --version
BOARD=esp32-c3-zero
pio run -e "$BOARD" -j 1
pio device list
ls -l /dev/serial/by-id/
```

### Upload and test

Stop the running matrix process with Ctrl+C in its terminal, or use
`sudo systemctl stop led-matrix.service` for the supplied systemd unit.
Close any other serial monitor. Set `PORT` to the ESP32 shown above.
Prefer its full `/dev/serial/by-id/...` path when available. The example
assumes the board appears on `/dev/ttyACM0`.

```sh
PORT=/dev/ttyACM0
pio run -e "$BOARD" -j 1 -t upload --upload-port "$PORT"
pio device monitor --port "$PORT" --baud 115200
```

If the C3 fails to enter download mode, hold BOOT, tap RST and release BOOT.
Run `pio device list` again, update `PORT` if needed and retry the upload.
Tap RST after flashing if the application has not started.

Expect one lux message per second, a periodic motion report on C3 boards
and one button event per press.
A missing sensor produces `{"lux":null}`. Exit the monitor with Ctrl+C
before starting the receiver.

### Diagnose the I²C bus

The firmware scans addresses 0x08 through 0x77 at startup. Press lowercase
`s` in the serial monitor to print the input states, repeat the scan and reconfigure the sensor.
If the monitor buffers input, press Enter. The SuperMini reports SDA 0 and SCL 1.
A successful Waveshare C3-Zero scan looks like this

```json
{"i2c":"initialized","sda_pin":4,"scl_pin":5}
{"i2c":"scanning","sda":"HIGH","scl":"HIGH"}
{"i2c":"found","address":"0x10"}
{"i2c":"VEML7700 configured"}
{"lux":123.45}
```

| Result | What to check |
| --- | --- |
| `init failed` | Check the selected PlatformIO environment and pin assignments. |
| `bus low` | The scan stopped before probing. Disconnect power and check the LOW line for shorts, pin conflicts and missing pull-ups. |
| `probe failed` | The scan stopped at the reported address. Record the Wire error code. |
| `no response at 0x10` | Check sensor power, common ground and SDA/SCL. Other addresses identify devices that did respond. |
| `configuration failed` or `read failed` | A device acknowledged 0x10 but the register write or read failed. Check the sensor model and connections. |

An address response alone does not identify the sensor. Confirm that numeric
lux readings change when you cover it. While unavailable, the firmware retries
only 0x10 once per second and continues polling the buttons. After five
consecutive missed readings, it reports the configured pins (for example,
`{"i2c":"restarting bus","sda_pin":4,"scl_pin":5}` on the C3-Zero), calls
`Wire.end()` and `Wire.begin()`, then retries the VEML7700 configuration.
The restart repeats every five missed readings until a valid lux reading
resets the counter. This does not power-cycle the sensor or reboot the ESP32.

### Configure the matrix receiver

The matrix receiver automatically opens a single Espressif USB Serial/JTAG
device (USB ID `303a:1001`) at 115200 baud. No configuration file is needed
for the C3-Zero. The receiver checks every two seconds while disconnected
and scans again after unplugging. This USB ID identifies the interface, so
other Espressif boards can match even if they run unrelated firmware.

The normal project install includes pyserial. For an existing checkout,
`copy_to_ledi.sh` installs it in the Pi's existing `.venv` if missing.
For a manual upgrade, run `.venv/bin/python -m pip install -e .` in
`~/led-matrix-panel`. The receiver user needs serial port access (see
[the dialout setup](#build-and-flash-on-ledi)).

If several devices match, the receiver waits without opening any of them.
For multiple boards or a generic USB UART, set a specific port in
`.hardware-inputs.json` next to the startup layout. Prefer a stable
`/dev/serial/by-id/...` path if available.

```json
{"esp32_port": "/dev/ttyACM0"}
```

An explicit port never falls back to another device. Use `{}` to disable
inputs or `{"esp32_port":"auto"}` to restore detection. Restart the receiver
after editing the file. Deployment preserves existing settings.

Start the receiver from the checkout and press a button to check the display.

```sh
sudo .venv/bin/python -m led_matrix --output matrix --bind 0.0.0.0
```

The [systemd service](../deploy/systemd/HOWTO.md) uses the same checkout.
For an optional override, use `/home/pi/led-matrix-panel/.hardware-inputs.json`.
Run `sudo systemctl restart led-matrix.service` in place of the manual start.

Check the live reading below the editor preview. Set the Display layer's
**Brightness source** to `lux` for automatic dimming.

## Serial messages

The ESP32 sends one JSON object per line at 115200 baud, 8N1. A line is at most
128 bytes including its newline. The receiver processes these input messages

```json
{"lux":123.45}
{"lux":null}
{"button":"previous"}
{"button":"next"}
{"button":"power"}
```

`null` reports an unavailable sensor. The receiver clears stale lux readings
and retries a disconnected serial device. It ignores unrecognized messages.
The Pi maps recognized KEYES frames to actions as described below.

The C3 firmware also reports the PIR level at startup, on each debounced
change and once per second, even when the light sensor is missing.
The current matrix receiver ignores these messages. Motion does not toggle power.

```json
{"motion":true}
{"motion":false}
```

Buttons and PIR must hold a new level for 70 ms. A held button sends
one event until released and pressed again. Startup and `s` also show
raw input states for wiring checks without generating button events.
For example, the C3-Zero with only Next pressed reports

```json
{"input":"previous","pin":0,"active":false}
{"input":"next","pin":21,"active":true}
{"input":"power","pin":2,"active":false}
{"input":"pir","pin":7,"active":false}
{"input":"ir","pin":20,"level":"HIGH"}
```

### Test an IR remote

Use the serial monitor at 115200 baud with the matrix receiver stopped.
Press OK three times, pausing between presses, then hold it for two seconds.
Record the protocol, address and command for each key. The following lines
illustrate a first press and a repeat. Actual codes depend on the remote.

```json
{"ir":"NEC","address":"0x00","command":"0x40","repeat":false}
{"ir":"NEC","address":"0x00","command":"0x40","repeat":true}
```

For unknown or generic pulse protocols, the first line gives the number of
intervals. Concatenate the following `ir_us` arrays in ascending `offset`
order to reconstruct alternating marks and spaces in microseconds, starting
with a mark. An `overflow` report means the frame exceeded the capture buffer.
If no frames appear, check the board profile and signal pin. A HIGH reading
from `s` is also possible with a disconnected receiver because of the pull-up.

Close the monitor before restarting the matrix receiver.

### KEYES 17-key remote

<img src="images/KEYES-17-Key-Remote.png" alt="KEYES infrared remote with 17 keys" width="220" align="right">

Measured with the KY-022 on the C3-Zero (GP20). All keys use **NEC**
with address `0x00`. These are the decoded Arduino-IRremote command
values. The Pi maps each key to an action.

| Key | Command |
| --- | --- |
| `Up` | `0x46` |
| `Left` | `0x44` |
| `OK` | `0x40` |
| `Right` | `0x43` |
| `Down` | `0x15` |
| `1` | `0x16` |
| `2` | `0x19` |
| `3` | `0x0D` |
| `4` | `0x0C` |
| `5` | `0x18` |
| `6` | `0x5E` |
| `7` | `0x08` |
| `8` | `0x1C` |
| `9` | `0x5A` |
| `*` | `0x42` |
| `0` | `0x52` |
| `#` | `0x4A` |

Even a short press can produce several repeat frames. The receiver accepts
only `repeat: false` for one action per press. Holding OK produced a single
initial `0x40` command followed by repeat frames for the same key.

#### Configure the remote on the Pi

Edit `/home/pi/led-matrix-panel/.hardware-inputs.json` next to the startup
layout. Keep any existing port override. Restart with
`sudo systemctl restart led-matrix.service` after editing. Deployment
preserves this file. No ESP32 upload is needed to change assignments.

The defaults are shown below. Omitted keys inherit their defaults. Set an
individual action to JSON `null` to disable that key. To pin a scene by its
exact name, use a value such as `"scene:Art"` instead of `"slot:1"`.

```json
{
  "esp32_port": "auto",
  "brightness_step": 5,
  "cycle_seconds": 60,
  "ir_keys": {
    "left": "previous",
    "right": "next",
    "ok": "power",
    "up": "brighter",
    "down": "dimmer",
    "0": "auto_brightness",
    "*": "random",
    "#": "cycle",
    "1": "slot:1",
    "2": "slot:2",
    "3": "slot:3",
    "4": "slot:4",
    "5": "slot:5",
    "6": "slot:6",
    "7": "slot:7",
    "8": "slot:8",
    "9": "slot:9"
  }
}
```

- Left and right step through scenes alphabetically, ignoring case. Keys
  1–9 select positions in that order. Unavailable slots show “No scene”.
  Star selects another random scene. The selection stays active for the
  session. After five minutes a set rule can temporarily override it.
- Hash toggles automatic cycling in the same order. The interval is
  1–86400 seconds. Manual selection restarts the interval. Disabling cycling
  keeps the current scene as the session default. Set rules can take
  priority again after five minutes.
- OK toggles display power. Cycling pauses while the display is off.
- Up and down switch to manual brightness (1–100%) in steps of
  `brightness_step` percentage points (1–100). Zero restores automatic
  lux control using the current scene's display settings.

Each mapped IR press plays a 24 ms click on the configured Pi audio output.
Repeats are silent. The click respects mute, volume and quiet hours, and
is skipped while another sound plays.

Brightness overrides and cycling apply across scenes until restart and
leave saved layouts unchanged. Check `GET /inputs` for `cycling`, brightness,
and recent events with source `ir`.
