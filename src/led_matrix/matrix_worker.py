"""Publish the latest RGB frame from the unprivileged receiver."""

import fcntl
import json
import mmap
import os
import signal
import socket
import struct
import sys
import time
from functools import partial
from pathlib import Path

from PIL import Image

from .hardware import panel_rotation
from .layout import SIZE

HEADER = struct.Struct("!QB")
FRAME_BYTES = HEADER.size + SIZE * SIZE * 3


def publish_frame(fd, buffer, notify, frame, layout):
    # The driver channel always carries one native RGB24 frame.
    if frame.size != (SIZE, SIZE):
        from .render import active_display
        from .typography import DOWNSCALE_FILTERS
        display = active_display(layout)
        method = display.settings.get("downscale_filter", "LANCZOS") if display else "LANCZOS"
        frame = frame.resize((SIZE, SIZE), DOWNSCALE_FILTERS[method])
    pixels = frame.tobytes()
    turns = int(panel_rotation(layout)) // 90
    fcntl.lockf(fd, fcntl.LOCK_EX)
    try:
        # A restarted driver reads the last complete frame before waiting.
        serial, previous_turns = HEADER.unpack_from(buffer)
        if serial and turns == previous_turns and buffer[HEADER.size:] == pixels:
            return
        buffer[HEADER.size:] = pixels
        HEADER.pack_into(buffer, 0, time.monotonic_ns(), turns)
    finally:
        fcntl.lockf(fd, fcntl.LOCK_UN)
    try:
        os.write(notify, b"1")
    except BlockingIOError:
        # A full pipe already guarantees a wakeup for the latest frame.
        pass


def interrupt(signum, frame):
    raise KeyboardInterrupt


def main():
    from .hardware_control import HardwareBridge
    from .receiver import serve

    fd, notify, layout, directory, port, bind, control_fd, input_options = sys.argv[1:]
    fd, notify, layout = int(fd), int(notify), Path(layout)
    os.set_blocking(notify, False)
    signal.signal(signal.SIGTERM, interrupt)
    try:
        with mmap.mmap(fd, FRAME_BYTES) as buffer, socket.socket(fileno=int(control_fd)) as control:
            control.settimeout(20)
            with control.makefile("rb") as incoming:
                serve(Path(directory), int(port), bind, frame_output=partial(publish_frame, fd, buffer, notify),
                      initial_path=layout, initial_directory=layout.parent,
                      hardware=HardwareBridge(control, incoming), input_options=json.loads(input_options))
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
