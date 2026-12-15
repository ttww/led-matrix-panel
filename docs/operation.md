# Operating modes

Both receiver modes serve the [web editor](../README.md#web-editor) at
`/editor` on the preview port. It edits the receiver directly, follows the
current scene and uses the same display controls as the desktop editor.
No desktop process is required.

The desktop editor previews the active layout set in its own window. When connected to a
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
until it receives a layout. Pass `--layout layout.json` to seed a new receiver
from the local layout instead.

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
  It also shows the configured ESP32 serial port.
- Below the editor preview, **Previous scene**, **Next scene**, and **Power**
  send the same actions as the physical buttons. The controls use the connected
  Live Sync receiver, including its SSH tunnel, or the configured Hardware
  receiver when Live Sync is disconnected. The same area shows recent button
  presses and lux. Each action briefly shows the scene name or power
  state on the panel. **Power** blanks the display after the confirmation.
  Use the separate **Edit layout** button to open the layout editor.

### Connect the optional ESP32 input controller

Follow the [wiring, PlatformIO setup and flashing guide](../esp32-inputs/README.md).
The ESP32 reads the buttons and VEML7700. Set the input GPIOs in the firmware
profile. Matrix mode automatically detects one Espressif USB Serial/JTAG
device (`303a:1001`). To [override the port](../esp32-inputs/README.md#configure-the-matrix-receiver),
set `esp32_port` in `.hardware-inputs.json` next to the Pi's startup layout.
Use `{}` to disable inputs. Use `--input-config /path/to/inputs.json` for another file.
Restart the matrix application after changing the serial port. The receiver
ignores legacy Pi GPIO and I²C settings and logs a warning.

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
