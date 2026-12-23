"""Matrix launcher credentials and display rotation."""

import os
import pwd

from .render import display_settings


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


def panel_rotation(layout):
    display = display_settings(layout)
    return display.get("rotation", "0")
