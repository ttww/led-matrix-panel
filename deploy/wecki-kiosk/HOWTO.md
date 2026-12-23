# Run a browser-only kiosk on wecki

The 7-inch display opens [the 800 × 480 kiosk](http://ledi.local:8765/kiosk?width=800&height=480)
in full-screen Chromium at boot. The receiver runs on `ledi`. The client
on `wecki` needs no project checkout, Python receiver, display manager,
X server or desktop environment.

The [native Python client](../../python-client/README.md) is an alternative
for 512 MB systems. If switching back, disable it first with
`sudo systemctl disable --now ledi-client.service`. Only one display service
can own the console and DRM device at a time.

## Install from a development machine

Use Raspberry Pi OS Lite (Debian 13, arm64) with SSH and networking enabled.
The tested Pi 3 A+ has a DSI touchscreen at 800 × 480 and an analog audio
jack. The SSH alias `wecki` must select an account with sudo access.
Use a trusted LAN where multicast DNS and TCP port 8765 are available.

Run these commands from the repository root. The installer takes over
the first virtual console, so use SSH for installation.

```sh
ssh wecki 'getent hosts ledi.local && curl -fsS --max-time 5 "http://ledi.local:8765/kiosk?width=800&height=480" -o /dev/null'
scp -r deploy/wecki-kiosk wecki:
ssh -t wecki 'sudo ./wecki-kiosk/install.sh'
```

The service starts immediately. Repeat the last two commands to update
the launcher and service. The installer preserves `/etc/default/wecki-kiosk`.

### Memory setting for the 512 MiB Pi 3 A+

On `wecki`, `grep CmaTotal /proc/meminfo` initially reported 262144 kB.
This is the kernel's contiguous memory allocation (CMA) pool. The Pi's
`/boot/firmware/overlays/README` lists `cma-256` for boards with at least
1 GiB. If the 512 MiB board has this setting, use 96 MiB for the single
800 × 480 panel. This hardware-specific change is separate from the installer.

On the Pi, back up the original file once and edit the existing overlay line.

```sh
cd /boot/firmware
sudo cp -n config.txt config.txt.before-wecki-kiosk
sudoedit config.txt
```

Replace `dtoverlay=vc4-kms-v3d` with `dtoverlay=vc4-kms-v3d,cma-96`.
Keep any other overlay options. You can apply the zram settings below
before the same reboot. Run `sudo reboot`, reconnect over SSH and check
that `grep CmaTotal /proc/meminfo` reports 98304 kB. To undo the change,
remove only `,cma-96` from that line and reboot.

### Compressed swap on wecki

The Lite image on `wecki` includes `rpi-swap` and uses zram with a backing
file. For more swap capacity and no scheduled SD writeback, add this
override on the Pi. The 768 MiB limit is the uncompressed capacity.
RAM usage varies with the amount of data and its compression ratio.

```sh
sudo install -d -m 755 /etc/rpi/swap.conf.d
sudo tee /etc/rpi/swap.conf.d/90-wecki-kiosk.conf >/dev/null <<'EOF'
[Zram]
FixedSizeMiB=768
WritebackTrigger=manual
EOF
sudo reboot
```

After reconnecting, check the device size, actual RAM use (`TOTAL`) and
backing file counters. The writeback timer should be inactive or absent.

```sh
/usr/sbin/zramctl
cat /sys/block/zram0/bd_stat
systemctl list-timers --all | grep zram
awk '{print "SD read KiB", $3/2, "written KiB", $7/2}' /sys/block/mmcblk0/stat
```

Compare two samples of the last command to measure SD activity. The last
two values in `bd_stat` count backing device reads and writes in 4 KiB
units. `vmstat` also counts I/O to compressed RAM. Chromium can still read
program files from the card when memory is tight. To restore the image
defaults, remove only the override file above and reboot.

## How it starts

1. [install.sh](install.sh) installs the required packages with
   `apt-get --no-install-recommends`. Cage and Mesa drive the display.
   Chromium uses native Wayland and keeps its sandbox. Avahi and
   `libnss-mdns` resolve `.local` names. ALSA handles audio directly.
2. systemd starts [wecki-kiosk.service](wecki-kiosk.service) at
   `multi-user.target` in place of `getty@tty1`. PAM and logind give the
   dedicated, unprivileged `wecki-kiosk` account a local session on tty1.
   Cage is a single-application Wayland compositor and uses the panel's
   native mode. The service leaves SSH and the other consoles available.
3. [launch.sh](launch.sh) waits for an HTTP response before starting
   Chromium. Each failed request has a five-second timeout followed by a
   five-second pause. A blank screen during this wait is expected.
   Chromium uses software rendering and limits renderer processes to
   reduce memory pressure on the Pi 3 A+. Cage still drives the panel via KMS.
   The page retries failed frame requests. If Chromium closes, Cage
   exits and systemd restarts the kiosk after five seconds.

## Keep Chromium metrics off the SD card

The installer sets `MetricsReportingEnabled` to `false` in
[`wecki-metrics.json`](wecki-metrics.json) under
`/etc/chromium/policies/managed/`. This machine-wide policy disables
usage and crash reporting for Chromium on this dedicated Pi.

The kiosk service also blocks persistent browser histograms. On Chromium
156, incognito mode and `--disable-features=PersistentHistograms` still
left a writable `BrowserMetrics-*.pma` mapping. The installer prepares
two paths in `/home/wecki-kiosk/.config/chromium/`. The service uses
`InaccessiblePaths=` to hide the `BrowserMetrics` directory and the
`BrowserMetrics-spare.pma` file from the kiosk. Leave both paths in
place so systemd can mount the masks at startup. Chromium can still
keep counters in memory and write unrelated profile data.

For an existing kiosk, repeat the copy and install commands above. On the
Pi, wait for the page to load, then run

```sh
pid=$(pgrep -o -u wecki-kiosk -x chromium)
sudo grep BrowserMetrics "/proc/$pid/mountinfo"
sudo grep BrowserMetrics "/proc/$pid/maps"
cat /etc/chromium/policies/managed/wecki-metrics.json
```

Expect two read-only masks in `mountinfo` and no matches in `maps`.
The latter check also catches deleted files that remain mapped. To
restore the defaults, remove the two `InaccessiblePaths=` lines from
`/etc/systemd/system/wecki-kiosk.service` and remove only the
`wecki-metrics.json` policy. Run `sudo systemctl daemon-reload` and
`sudo systemctl restart wecki-kiosk`. Reinstalling reapplies both settings.

## Change the URL or audio output

Run all remaining commands on `wecki` over SSH. Edit the two settings
with `sudoedit /etc/default/wecki-kiosk`. The defaults are

```ini
KIOSK_URL="http://ledi.local:8765/kiosk?width=800&height=480"
KIOSK_AUDIO=plughw:CARD=Headphones,DEV=0
```

The kiosk path enables touch gestures. The query parameters match the panel
resolution. To show the matrix preview instead, use `KIOSK_URL=http://ledi.local:8765/`.
Chromium runs in incognito mode, so browser session data is temporary.

Use `aplay -l` to identify a different ALSA card. Connect powered speakers
or headphones to the Pi's 3.5 mm jack for the default output. Only audio
played by the web page comes out of this Pi. Receiver-side alarms still
play on the receiver.

```sh
sudo systemctl restart wecki-kiosk
systemctl is-enabled wecki-kiosk
systemctl status wecki-kiosk --no-pager
```

## Diagnose a blank screen or missing sound

```sh
journalctl -b -u wecki-kiosk --no-pager -n 40
journalctl -b _UID=$(id -u wecki-kiosk) --no-pager -n 40
cat /sys/class/drm/card*-DSI-*/status /sys/class/drm/card*-DSI-*/modes
getent hosts ledi.local
curl -fsS --max-time 5 'http://ledi.local:8765/kiosk/status' -o /dev/null
curl -fsS --max-time 10 'http://ledi.local:8765/frame.png?width=800&height=480' -o /dev/null
ss -tan | grep ':8765' | head
journalctl -k -b | grep 'ft5x06'
aplay -l
amixer -c Headphones sget PCM
```

Allow about a minute after the service starts on this Pi 3 A+. The cold
boot test took roughly that long to show sustained requests. An active
service can still be waiting for the URL. Check for a connected display
and a successful frame request. Short HTTP connections often appear as
`TIME-WAIT`. Repeat the socket check to look for new connections.

Cage may log that Xwayland is missing. Native Wayland Chromium does not
need it. For unresponsive touch, check the kernel log for repeated
`edt_ft5x06` errors. The controller on this board occasionally reported
`Unable to fetch data, error: -121` even before the kiosk was installed.

If the mixer is muted, run
`amixer -c Headphones sset PCM 50% unmute`. For an audible test, turn down
the speakers first and run

```sh
speaker-test -D plughw:CARD=Headphones,DEV=0 -c 2 -t sine -l 1
```

## Restore the console

These commands restore the tty1 login prompt and keep the packages and
configuration for later use.

```sh
sudo systemctl disable --now wecki-kiosk
sudo systemctl enable --now getty@tty1
```
