"""Private subprocess entry points and latest-frame transport for matrix mode."""

import fcntl
import json
import os
import signal
import socket
import struct
import sys
import time

from PIL import Image

from .hardware import create_matrix, panel_rotation, swap_frame
from .layout import SIZE

HEADER = struct.Struct("!QB")
FRAME_BYTES = HEADER.size + SIZE * SIZE * 3


def publish_frame(fd, frame, layout):
    data = HEADER.pack(time.monotonic_ns(), int(panel_rotation(layout)) // 90) + frame.tobytes()
    try:
        fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return
    try:
        os.pwrite(fd, data, 0)
    finally:
        fcntl.lockf(fd, fcntl.LOCK_UN)


def read_frame(fd):
    fcntl.lockf(fd, fcntl.LOCK_SH)
    try:
        return os.pread(fd, FRAME_BYTES, 0)
    finally:
        fcntl.lockf(fd, fcntl.LOCK_UN)


def interrupt(signum, frame):
    raise KeyboardInterrupt


def run_driver(fd, ready_fd, profile, run_as):
    matrix = create_matrix(run_as=run_as or None, **profile)
    try:
        canvas = matrix.CreateFrameCanvas()
        width = getattr(canvas, "width", profile["cols"] * profile["chain"])
        height = getattr(canvas, "height", profile["rows"] * profile["parallel"])
        os.write(ready_fd, b"1")
        os.close(ready_fd)
        print(f"LED driver {os.getpid()}: {width} x {height}", flush=True)
        previous = 0
        while True:
            data = read_frame(fd)
            serial, rotation = HEADER.unpack_from(data)
            if serial and serial != previous:
                frame = Image.frombytes("RGB", (SIZE, SIZE), data[HEADER.size:])
                canvas = swap_frame(matrix, canvas, frame, str(rotation * 90), width, height)
                previous = serial
            time.sleep(0.01)
    finally:
        matrix.Clear()


def main():
    from functools import partial
    from pathlib import Path

    mode, fd, *args = sys.argv[1:]
    fd = int(fd)
    signal.signal(signal.SIGTERM, interrupt)
    try:
        if mode == "driver":
            ready_fd, profile, run_as = args
            run_driver(fd, int(ready_fd), json.loads(profile), run_as)
        else:
            from .hardware_control import HardwareBridge
            from .receiver import serve

            layout, directory, port, bind, control_fd, input_options = args
            layout = Path(layout)
            with socket.socket(fileno=int(control_fd)) as control, control.makefile("rb") as incoming:
                control.settimeout(20)
                serve(Path(directory), int(port), bind, frame_output=partial(publish_frame, fd),
                      initial_path=layout, initial_directory=layout.parent,
                      hardware=HardwareBridge(control, incoming), input_options=json.loads(input_options))
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
