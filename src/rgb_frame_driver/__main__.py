# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Thomas Welsch
"""Display raw RGB24 frames from stdin or a shared latest-frame buffer."""

import argparse
import fcntl
import json
import mmap
import os
import pwd
import signal
import struct
import sys

from PIL import Image

HEADER = struct.Struct("!QB")


def matrix_user(run_as=None):
    if os.geteuid() != 0:
        if run_as is not None:
            raise RuntimeError("--run-as requires a privileged launcher")
        return None
    try:
        if run_as is None:
            uid = int(os.environ["SUDO_UID"])
            gid = int(os.environ["SUDO_GID"])
            user = pwd.getpwuid(uid)
            if user.pw_gid != gid:
                raise ValueError("Invalid invoking group")
        else:
            user = pwd.getpwnam(run_as)
        if user.pw_uid == 0:
            raise ValueError("Expected a non-root account")
        return user
    except (KeyError, ValueError, OverflowError) as exc:
        raise RuntimeError("Start matrix mode with sudo from a non-root user account or specify --run-as") from exc


def create_matrix(rows, cols, chain, parallel, hardware_mapping, brightness, tuning=None, run_as=None):
    try:
        from rgbmatrix import RGBMatrix, RGBMatrixOptions
    except ImportError as exc:
        raise RuntimeError("Hardware output requires the rgbmatrix Python binding") from exc

    user = matrix_user(run_as)

    options = RGBMatrixOptions()
    options.rows = rows
    options.cols = cols
    options.chain_length = chain
    options.parallel = parallel
    options.hardware_mapping = hardware_mapping
    options.brightness = brightness
    # Optional driver timing options; None keeps the library default.
    for name, value in (tuning or {}).items():
        if value is not None:
            setattr(options, name, value)
    if user:
        options.drop_privileges = False
    matrix = RGBMatrix(options=options)
    try:
        if user:
            os.initgroups(user.pw_name, user.pw_gid)
            os.setgid(user.pw_gid)
            os.setuid(user.pw_uid)
    except OSError:
        matrix.Clear()
        raise
    return matrix


def swap_frame(matrix, canvas, frame, rotation, width, height):
    transforms = {"90": Image.Transpose.ROTATE_270,
                  "180": Image.Transpose.ROTATE_180,
                  "270": Image.Transpose.ROTATE_90}
    if rotation != "0":
        frame = frame.transpose(transforms[rotation])
    if frame.size != (width, height):
        frame = frame.resize((width, height), Image.Resampling.NEAREST)
    canvas.SetImage(frame)
    return matrix.SwapOnVSync(canvas)


def shared_frames(fd, notify, length):
    previous = 0
    with mmap.mmap(fd, HEADER.size + length, access=mmap.ACCESS_READ) as buffer:
        while True:
            # Snapshot before waiting so a restarted driver can show a static frame.
            fcntl.lockf(fd, fcntl.LOCK_SH)
            try:
                serial, turns = HEADER.unpack_from(buffer)
                pixels = buffer[HEADER.size:] if serial and serial != previous else None
            finally:
                fcntl.lockf(fd, fcntl.LOCK_UN)
            if pixels is not None:
                if turns > 3:
                    raise ValueError("Invalid rotation")
                previous = serial
                yield pixels, str(turns * 90)
            if not os.read(notify, 65536):
                return


def stdin_frames(length):
    while pixels := sys.stdin.buffer.read(length):
        if len(pixels) != length:
            raise ValueError("Incomplete RGB24 frame")
        yield pixels, "0"


def interrupt(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, nargs=2, default=(128, 128), metavar=("WIDTH", "HEIGHT"))
    parser.add_argument("--profile", type=json.loads, default={}, help="JSON hardware options")
    parser.add_argument("--run-as")
    parser.add_argument("--shared", nargs=2, type=int, metavar=("BUFFER_FD", "NOTIFY_FD"))
    parser.add_argument("--ready-fd", type=int)
    args = parser.parse_args()
    if min(args.size) < 1 or not isinstance(args.profile, dict):
        parser.error("Expected positive dimensions and a JSON object")
    profile = dict(rows=64, cols=64, chain=2, parallel=2, hardware_mapping="regular", brightness=100)
    profile.update(args.profile)
    length = args.size[0] * args.size[1] * 3
    frames = shared_frames(*args.shared, length) if args.shared else stdin_frames(length)
    signal.signal(signal.SIGTERM, interrupt)
    matrix = create_matrix(run_as=args.run_as, **profile)
    try:
        canvas = matrix.CreateFrameCanvas()
        width = getattr(canvas, "width", profile["cols"] * profile["chain"])
        height = getattr(canvas, "height", profile["rows"] * profile["parallel"])
        if args.ready_fd is not None:
            os.write(args.ready_fd, b"1")
            os.close(args.ready_fd)
        print(f"LED driver {os.getpid()}: {width} x {height}", flush=True)
        for pixels, rotation in frames:
            frame = Image.frombytes("RGB", tuple(args.size), pixels)
            canvas = swap_frame(matrix, canvas, frame, rotation, width, height)
    finally:
        matrix.Clear()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
