# RGB frame driver

This standalone program displays RGB24 frames on HUB75 panels. It requires
Python 3.9+, Pillow 10.1+ and the Python binding for
[rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix).
It has no application imports. Copy this directory to use it independently.

## Standard input

From the repository root, send a continuous stream of packed RGB frames.
For example, display a 128 × 128 test pattern at 20 fps for ten seconds.

```sh
ffmpeg -v error -re -f lavfi -i testsrc=size=128x128:rate=20 -t 10 -pix_fmt rgb24 -f rawvideo - |
  sudo .venv/bin/python src/rgb_frame_driver --size 128 128
```

Frames run left to right, top to bottom, with three bytes per pixel (red,
green, blue), no padding or header. Each frame is scaled to the physical
canvas using nearest-neighbor sampling. EOF or termination clears the panel.
The sender controls the frame rate.

The default profile is two parallel chains of two 64 × 64 panels at 100%
brightness with regular mapping. To override settings, pass for example
`--profile '{"rows":64,"cols":64,"chain":1,"parallel":1,"brightness":40,"tuning":{"gpio_slowdown":3}}'`.
Run with sudo from a non-root account or specify `--run-as USER` when
launching as root. The driver drops privileges after GPIO initialization.

## Shared buffer interface

Pass `--shared BUFFER_FD NOTIFY_FD` instead of stdin. Both descriptors must
be inherited. The default input size is 128 × 128. Use `--size WIDTH HEIGHT`
to change it. An optional `--ready-fd FD` receives ASCII 1 after canvas
initialization and is then closed.

| Byte offset | Encoding | Meaning |
| --- | --- | --- |
| 0 | uint64, big endian | Frame ID, zero for an empty buffer |
| 8 | uint8 | Clockwise quarter turns, 0 through 3 |
| 9 | RGB24 | Exactly 3 × width × height bytes |

Use a shared writable mapping of a zero-initialized, seekable file (Linux
memfd or a temporary file). The producer takes a POSIX exclusive record
lock from offset zero to EOF, replaces the pixels and header with a new,
nonzero ID, unlocks, then writes one byte to a nonblocking notification
pipe. If the pipe is full, a pending notification already covers the update.

The driver takes a shared record lock only while copying a new snapshot.
It checks the buffer immediately on startup, then blocks on the pipe,
coalescing queued notifications. Intermediate frames may be skipped.
Keep the read end open in the supervisor across driver restarts. Closing
all write ends stops the driver.

## License

Copyright © 2026 Thomas Welsch. Distributed under the GNU General Public
License, version 2 or any later version, without warranty. See [COPYING](COPYING).
