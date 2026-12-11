# Operating modes

The editor previews the active layout set in its own window. When connected to a
receiver, preview mode follows its scene selection and power state. Editing keeps
the current layout draft visible. **Local browser…**
button opens the same rendered frame at `http://127.0.0.1:<local-port>/`.
The editor starts this read-only server on demand, chooses a free loopback port
and closes it on exit. Edit handles appear in the editor window only.

## 1. Local editor and browser without an RGB display

Start the editor and click **Local browser…**.

```sh
.venv/bin/python -m led_matrix
```

```mermaid
flowchart TD
    subgraph Local["Local computer without an RGB display"]
        Config["layout.json and local assets"] <--> Editor["Desktop editor and renderer"]
        Editor --> Window["Local UI"]
        Editor --> Preview["Loopback browser port"]
        Browser["Local browser"] -->|HTTP GET| Preview
    end
```

To run a local receiver independently of the editor, start
`.venv/bin/python -m led_matrix --output receiver` and connect Live Sync to
`127.0.0.1:8765`. **Receiver browser…** then opens that receiver. Its preview
starts from the last accepted layout in `.receiver/layout.json` or is blank
until it receives a layout.

## 2. Local editor with a remote RGB display

Start matrix mode on the Pi and the editor on your computer. In the editor,
click **Edit layout**, select **Direct (LAN)** under **Live sync**, enter the Pi's address
and port (default `8765`), then check **Connect**.

```sh
# On the Pi
sudo .venv/bin/python -m led_matrix --output matrix --bind 0.0.0.0

# On the desktop
.venv/bin/python -m led_matrix
```

```mermaid
flowchart TD
    subgraph Local["Local computer"]
        Config["layout.json and local assets"] <--> Editor["Desktop editor and local UI"]
        Editor --> Preview["Loopback browser port"]
        Browser["Local browser"] -->|HTTP GET| Preview
    end
    subgraph Remote["Raspberry Pi with RGB display"]
        Receiver["HTTP receiver and renderer on port 8765"] -->|RGB frames| Driver["LED driver process"]
        Receiver <--> Saved["Receiver layout and cached assets"]
        Profile["Hardware profile"] --> Driver
        Driver --> Panel["RGB matrix"]
    end
    Editor -->|HTTP PUT layout and assets| Receiver
    Browser -->|HTTP GET| Receiver
```

- **Local browser…** opens the local editor preview, including edits that have
  yet to reach the Pi.
- **Receiver browser…** appears below **Local browser…** when the receiver is
  connected. It shows the receiver's current frame before panel rotation and
  scaling. With a Live Sync tunnel, the button uses its forwarded localhost
  address.
- You can also open `http://ledi.local:8765/` directly in a browser if that name
  resolves and the Pi is reachable. The receiver has its own render loop.
- The **Hardware…** panel uses the receiver's HTTP port. Applying an updated
  profile restarts the driver when required. The receiver remains available.
  **Raspberry Pi input wiring** lets you edit the button and motion inputs using
  BCM numbers. The panel shows the corresponding physical header pins.
- Below the editor preview, **Previous scene**, **Next scene**, and **Power**
  send the same actions as the physical buttons. The controls use the connected
  Live Sync receiver, including its SSH tunnel, or the configured Hardware
  receiver when Live Sync is disconnected. The same area shows recent button
  presses, motion and lux. Each action briefly shows the scene name or power
  state on the panel. **Power** blanks the display after the confirmation.
  Use the separate **Edit layout** button to open the layout editor.

### Wire the optional Raspberry Pi inputs

The app loads `.hardware-inputs.json` next to the startup layout. Use
`--input-config /path/to/inputs.json` to choose another file. Use **Load** in
**Hardware…**, enter the BCM numbers, and click **Save GPIO pins**. An empty
field disables that input. Saving rebinds the GPIO inputs immediately and writes
the assignments to the JSON file. Restart the matrix application after editing
the file by hand.

Install the optional packages in the Pi's existing environment.

```sh
.venv/bin/python -m pip install '.[pi-inputs]'
```

GPIO Zero also needs a working Raspberry Pi pin backend, such as `lgpio`
available to that environment. The account running the receiver needs access
to the GPIO and I²C devices, commonly through the `gpio` and `i2c` groups.

For the `regular` matrix mapping with two parallel outputs and GPIO 14 free
from UART, the following is an example. Check the adapter and other enabled
peripherals before wiring. The app checks for pin overlap with the `regular`
mapping. For other mappings, check the pin assignments against the adapter.

```json
{
  "previous": 16,
  "next": 21,
  "power": 26,
  "motion": 14,
  "veml7700_bus": 1
}
```

| Input | Connection |
| --- | --- |
| Buttons | Momentary switches between the configured BCM GPIO and GND. The Pi enables pull-ups and debounces the inputs. |
| Motion | Active-high, 3.3 V-compatible GPIO signal and common GND. Power the module as specified by its manufacturer. |
| VEML7700 | Enable I²C on the Pi. Connect a 3.3 V-compatible module to 3.3 V, GND, SDA (BCM 2) and SCL (BCM 3), with address `0x10`. |

### Enable the VEML7700

The application includes the VEML7700 sensor code, which talks to the standard
Linux I²C interface through `smbus2`. For the light sensor alone, run
`.venv/bin/python -m pip install smbus2` on the Pi. Enable I²C in
`sudo raspi-config` under **Interface Options** and verify that
`/dev/i2c-1` exists. If prompted to reboot, do so before checking.

With the Pi powered off, wire the VEML7700 to 3.3 V, GND, SDA and SCL as shown
above. Add `"veml7700_bus": 1` to the input JSON, keeping any existing GPIO
assignments. Restart the matrix app and check for a live lux value under the
editor preview. The Hardware panel displays the I²C bus as a read-only value.
To use the sensor for dimming, make the scene's **Display** layer visible and
set **Brightness source** to `lux`. The sensor takes precedence over the
existing local lux file.

## 3. Standalone remote RGB display

Run the same matrix command on the Pi or use the
[systemd unit](../README.md#install-the-systemd-service-on-the-pi).
The Pi uses its persisted receiver layout and cached assets if available.
Otherwise it loads its startup layout from `--layout` (default `layout.json`),
or the demo if that file is missing. The hardware profile is stored independently.
The last received layout is saved after two seconds without layout changes,
and also on a graceful shutdown if it is still pending.
Previous and next cycle through the named sets alphabetically and wrap.
The scene selection from the buttons and the power toggle last until the
receiver restarts. A Live Sync upload with a different active set selects that
scene. Connect Live Sync once after upgrading to replace a previously cached
single layout with all named sets.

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

The desktop editor can be closed or disconnected. Opening the Pi's browser
preview has no effect on the running layout. To keep the last published state
after reboot, leave the receiver directory and its asset cache in place.

See the [HTTP API reference](http-api.md) for request formats and responses.
