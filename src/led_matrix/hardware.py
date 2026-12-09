"""Output rendered frames to a hzeller/rpi-rgb-led-matrix device."""

import os
import pwd

from PIL import Image

from .settings import settings_for


def create_matrix(rows, cols, chain, parallel, hardware_mapping, brightness, tuning=None):
    try:
        from rgbmatrix import RGBMatrix, RGBMatrixOptions
    except ImportError as exc:
        raise RuntimeError("Hardware output requires the rgbmatrix Python binding") from exc

    user = None
    if os.geteuid() == 0:
        try:
            uid = int(os.environ["SUDO_UID"])
            gid = int(os.environ["SUDO_GID"])
            user = pwd.getpwuid(uid)
            if uid == 0 or user.pw_gid != gid:
                raise ValueError("Invalid invoking user")
        except (KeyError, ValueError, OverflowError) as exc:
            raise RuntimeError("Start matrix mode with sudo from a non-root user account") from exc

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


def show_frame(matrix, canvas, frame, layout, width, height):
    rotation = "0"
    for window in layout.windows:
        if window.module == "display" and window.visible:
            rotation = settings_for("display", window.settings)["rotation"]
    transforms = {"90": Image.Transpose.ROTATE_270,
                  "180": Image.Transpose.ROTATE_180,
                  "270": Image.Transpose.ROTATE_90}
    if rotation != "0":
        frame = frame.transpose(transforms[rotation])
    if frame.size != (width, height):
        frame = frame.resize((width, height), Image.Resampling.NEAREST)
    canvas.SetImage(frame)
    return matrix.SwapOnVSync(canvas)


def serve(layout_path, directory, rows=64, cols=64, chain=2, parallel=2,
          hardware_mapping="regular", brightness=100, receiver_dir=None,
          port=8765, bind="127.0.0.1", tuning=None):
    from .receiver import serve as serve_receiver

    matrix = create_matrix(rows, cols, chain, parallel, hardware_mapping, brightness, tuning)
    try:
        serve_receiver(receiver_dir or directory / ".receiver", port, bind, matrix=matrix,
                       matrix_size=(cols * chain, rows * parallel),
                       initial_path=layout_path, initial_directory=directory)
    finally:
        matrix.Clear()
