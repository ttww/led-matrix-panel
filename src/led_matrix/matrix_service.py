"""Supervise the unprivileged receiver and independently restart the GPIO worker."""

import json
import os
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from .hardware import matrix_user
from .hardware_control import manual_profile_path, poll_control, read_message, write_profile
from .inputs import load_inputs
from .layout import SIZE
from .matrix_worker import FRAME_BYTES

NUMBER_OPTIONS = {
    "rows": (1, 255), "cols": (1, 65535), "chain": (1, 255), "parallel": (1, 3),
    "brightness": (1, 100), "gpio_slowdown": (0, 60), "pwm_bits": (1, 11),
    "pwm_lsb_nanoseconds": (1, 4294967295), "limit_refresh_rate_hz": (0, 10000),
    "multiplexing": (0, 255), "row_address_type": (0, 255), "scan_mode": (0, 1),
}
STRING_OPTIONS = {"hardware_mapping", "pixel_mapper_config", "panel_type"}
BOOLEAN_OPTIONS = {"disable_hardware_pulsing"}
DEFAULT_OPTIONS = {
    "rows": 64, "cols": 64, "chain": 2, "parallel": 2, "hardware_mapping": "regular", "brightness": 100,
}
BASE_OPTIONS = DEFAULT_OPTIONS.keys()


def read_overrides(path, *, missing_ok=False):
    if path is None:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if missing_ok:
            return {}
        raise


def validate_profile(defaults, overrides):
    if not isinstance(overrides, dict):
        raise ValueError("Hardware profile must be a JSON object")
    options = {**defaults, **overrides}
    for name, value in options.items():
        if name in NUMBER_OPTIONS:
            low, high = NUMBER_OPTIONS[name]
            valid = type(value) is int and low <= value <= high
        elif name in STRING_OPTIONS:
            valid = isinstance(value, str) and value.isprintable() and len(value) <= 256
        elif name in BOOLEAN_OPTIONS:
            valid = type(value) is bool
        else:
            raise ValueError(f"Unknown hardware option: {name}")
        if not valid:
            raise ValueError(f"Invalid hardware option: {name}")
    if Path("/sys/module/snd_bcm2835").is_dir():
        if options.get("disable_hardware_pulsing") is False:
            raise ValueError("Onboard audio requires software-timed LED pulses")
        options["disable_hardware_pulsing"] = True
    tuning = {name: value for name, value in options.items() if name not in BASE_OPTIONS}
    return {name: options[name] for name in sorted(BASE_OPTIONS)} | {"tuning": tuning}


def stop_process(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


@contextmanager
def process_signals():
    pending = {"reload": False, "stop": False}

    def handle(signum, frame):
        pending["reload" if signum == signal.SIGHUP else "stop"] = True

    previous = {sig: signal.signal(sig, handle) for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT)}
    try:
        yield pending
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


@contextmanager
def frame_channel():
    frames = (os.fdopen(os.memfd_create("rgb24"), "r+b") if hasattr(os, "memfd_create")
              else tempfile.TemporaryFile())
    with frames:
        frames.truncate(FRAME_BYTES)
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb", buffering=0) as reader, os.fdopen(write_fd, "wb", buffering=0) as writer:
            yield frames.fileno(), reader.fileno(), writer


def start_driver(fd, notify, profile, run_as):
    read_fd, write_fd = os.pipe()
    process = None
    try:
        process = subprocess.Popen(
            [sys.executable, "-m", "rgb_frame_driver", "--shared", str(fd), str(notify),
             "--size", str(SIZE), str(SIZE), "--ready-fd", str(write_fd), "--profile", json.dumps(profile),
             *(["--run-as", run_as] if run_as else [])],
            pass_fds=(fd, notify, write_fd), start_new_session=True,
        )
        os.close(write_fd)
        write_fd = None
        if select.select([read_fd], [], [], 5)[0] and os.read(read_fd, 1) == b"1":
            return process
        raise RuntimeError("LED driver did not initialize")
    except BaseException:
        stop_process(process)
        raise
    finally:
        os.close(read_fd)
        if write_fd is not None:
            os.close(write_fd)


def serve_matrix(layout, directory, port, bind, cli_options, config, run_as, input_config):
    user = matrix_user(run_as)
    credentials = {}
    if user is not None:
        credentials = dict(user=user.pw_uid, group=user.pw_gid,
                           extra_groups=os.getgrouplist(user.pw_name, user.pw_gid))
    defaults = {**DEFAULT_OPTIONS, **cli_options}
    optional_config = config is None
    if config is None:
        if user is not None and sys.platform == "linux":
            config = manual_profile_path(user.pw_uid)
        else:
            config = directory / "hardware.json"
            directory.mkdir(parents=True, exist_ok=True)
    overrides = read_overrides(config, missing_ok=optional_config)
    profile = validate_profile(defaults, overrides)
    input_path = input_config or layout.with_name(".hardware-inputs.json")
    input_options = load_inputs(input_path, missing_ok=input_config is None)
    command = [sys.executable, "-m", "led_matrix.matrix_worker"]
    control, client = socket.socketpair()
    with control, client, control.makefile("rb") as incoming, process_signals() as pending, frame_channel() as channel:
        fd, notify, writer = channel
        client_fd = client.fileno()
        receiver = subprocess.Popen(
            [*command, str(fd), str(writer.fileno()), str(layout), str(directory), str(port), bind,
             str(client_fd), json.dumps(input_options)],
            pass_fds=(fd, writer.fileno(), client_fd), start_new_session=True, **credentials,
        )
        writer.close()
        client.close()
        driver = None
        next_attempt = 0

        def apply_profile(candidate):
            nonlocal driver
            if candidate != profile or driver is None or driver.poll() is not None:
                stop_process(driver)
                driver = None
                driver = start_driver(fd, notify, candidate, run_as)

        def dispatch(request):
            nonlocal profile, driver, overrides
            action = request.get("action")
            if action == "apply":
                options = request.get("profile")
                candidate = validate_profile(defaults, options)
                apply_profile(candidate)
                try:
                    write_profile(config, options)
                except OSError:
                    if candidate != profile:
                        stop_process(driver)
                        driver = None
                    raise
                profile = candidate
                overrides = options
                print("Hardware profile applied", flush=True)
            elif action != "read":
                raise ValueError("Unknown hardware action")
            return {"profile": {**{key: profile[key] for key in BASE_OPTIONS}, **profile["tuning"]},
                    "cli": cli_options, "defaults": DEFAULT_OPTIONS, "overrides": overrides,
                    "inputs": input_options}

        try:
            while not pending["stop"]:
                if receiver.poll() is not None:
                    raise RuntimeError(f"HTTP receiver exited with status {receiver.returncode}")
                if pending["reload"]:
                    pending["reload"] = False
                    try:
                        loaded = read_overrides(config, missing_ok=optional_config)
                        candidate = validate_profile(defaults, loaded)
                        apply_profile(candidate)
                        profile = candidate
                        overrides = loaded
                        print("Hardware profile applied", flush=True)
                    except (OSError, ValueError, RuntimeError) as exc:
                        print(f"Hardware reload failed, retaining the previous profile: {exc}",
                              file=sys.stderr, flush=True)
                poll_control(control, incoming, dispatch)
                if (driver is None or driver.poll() is not None) and time.monotonic() >= next_attempt:
                    try:
                        driver = start_driver(fd, notify, profile, run_as)
                    except (OSError, RuntimeError) as exc:
                        print(f"{exc}; retrying in 2 seconds", file=sys.stderr, flush=True)
                    next_attempt = time.monotonic() + 2
                time.sleep(0.05)
        finally:
            stop_process(driver)
            stop_process(receiver)
