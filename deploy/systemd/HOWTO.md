# LED matrix service on ledi

The service loads Python code from `/home/pi/led-matrix-panel/src` using
the checkout's `.venv`. The supervisor starts as root, so anyone who can
modify the checkout or virtual environment can run code as root.

## Web editor

Open [the editor](http://ledi.local:8765/editor) or
[the full-screen preview](http://ledi.local:8765/). Both run in the matrix
service. Keep port 8765 on a trusted network. The editor has no login.

**Save** and autosave write to `/var/lib/led-matrix-pi/receiver/layout.json`.
This file takes precedence over the checkout's initial `layout.json` on restart.

## Update the application

Run `./copy_to_ledi.sh` on the development machine. If the unit changed,
follow the installation steps below. For code changes alone, restart the
service on the Pi. A reload only refreshes the hardware profile.

```sh
sudo systemctl restart led-matrix.service
```

## Install or update the unit

On the Pi, complete the [application and driver setup](../../README.md#install-the-systemd-service-on-the-pi)
once. Run the following on first installation and whenever the unit changes.

```sh
cd ~/led-matrix-panel/deploy/systemd
sudo install -m 0644 led-matrix.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable led-matrix.service
sudo systemctl restart led-matrix.service
sudo systemctl status led-matrix.service
```

## Change panel settings and check logs

The driver uses built-in defaults until you save settings in the hardware
editor. To edit the file directly, save a valid JSON object and reload it.

```sh
sudoedit "/var/lib/led-matrix-manual-$(id -u pi)/hardware.json"
sudo systemctl reload led-matrix.service
journalctl -u led-matrix.service -f
```
