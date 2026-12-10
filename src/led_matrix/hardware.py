"""Output rendered frames to a hzeller/rpi-rgb-led-matrix device."""

import os
import pwd

from PIL import Image

from .settings import settings_for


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


def panel_rotation(layout):
    rotation = "0"
    for window in layout.windows:
        if window.module == "display" and window.visible:
            rotation = settings_for("display", window.settings)["rotation"]
    return rotation


def show_frame(matrix, canvas, frame, layout, width, height):
    return swap_frame(matrix, canvas, frame, panel_rotation(layout), width, height)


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
