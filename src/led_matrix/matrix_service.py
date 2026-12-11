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

from .hardware import matrix_user
from .hardware_control import manual_profile_path, poll_control, read_message, write_profile
from .inputs import GPIO_INPUTS, check_input_pins, load_inputs, validate_inputs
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


def start_driver(command, fd, profile, run_as):
    read_fd, write_fd = os.pipe()
    process = None
    try:
        process = subprocess.Popen(
            [*command, "driver", str(fd), str(write_fd), json.dumps(profile), run_as or ""],
            pass_fds=(fd, write_fd), start_new_session=True,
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
    check_input_pins(input_options, profile)
    command = [sys.executable, "-m", "led_matrix.matrix_worker"]
    control, client = socket.socketpair()
    with control, client, control.makefile("rb") as incoming, tempfile.TemporaryFile() as frames, process_signals() as pending:
        frames.truncate(FRAME_BYTES)
        fd = frames.fileno()
        client_fd = client.fileno()
        receiver = subprocess.Popen(
            [*command, "receiver", str(fd), str(layout), str(directory), str(port), bind,
             str(client_fd), json.dumps(input_options)],
            pass_fds=(fd, client_fd), start_new_session=True, **credentials,
        )
        client.close()
        driver = None
        next_attempt = 0
        control_open = True

        def apply_profile(candidate):
            nonlocal driver
            check_input_pins(input_options, candidate)
            if candidate != profile or driver is None or driver.poll() is not None:
                stop_process(driver)
                driver = None
                driver = start_driver(command, fd, candidate, run_as)

        def dispatch(request):
            nonlocal profile, driver, overrides, input_options, control_open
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
            elif action == "apply_inputs":
                pins = request.get("profile")
                if not isinstance(pins, dict) or pins.keys() - set(GPIO_INPUTS):
                    raise ValueError("Expected button and motion GPIO assignments")
                fixed = {name: value for name, value in input_options.items() if name not in GPIO_INPUTS}
                candidate = validate_inputs({**fixed, **pins})
                check_input_pins(candidate, profile)
                saved = load_inputs(input_path, missing_ok=input_config is None)
                saved_fixed = {name: value for name, value in saved.items() if name not in GPIO_INPUTS}
                persisted = validate_inputs({**saved_fixed, **pins})
                check_input_pins(persisted, profile)
                if candidate != input_options:
                    # The receiver tests the new bindings before the supervisor writes them.
                    control.sendall(json.dumps({"status": 100, "inputs": candidate}).encode() + b"\n")
                    if not select.select([control], [], [], 10)[0]:
                        control_open = False
                        control.shutdown(socket.SHUT_RDWR)
                        raise RuntimeError("Timed out applying GPIO assignments")
                    confirmation = read_message(incoming)
                    if confirmation.get("ok") is not True:
                        raise RuntimeError(confirmation.get("error", "Could not apply GPIO assignments"))
                if persisted != saved:
                    write_profile(input_path, persisted)
                input_options = candidate
            elif action != "read":
                raise ValueError("Unknown hardware action")
            return {"profile": {**{key: profile[key] for key in BASE_OPTIONS}, **profile["tuning"]},
                    "cli": cli_options, "defaults": DEFAULT_OPTIONS, "overrides": overrides,
                    "inputs": input_options, "editable_gpio": True}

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
                if control_open:
                    poll_control(control, incoming, dispatch)
                if (driver is None or driver.poll() is not None) and time.monotonic() >= next_attempt:
                    try:
                        driver = start_driver(command, fd, profile, run_as)
                    except (OSError, RuntimeError) as exc:
                        print(f"{exc}; retrying in 2 seconds", file=sys.stderr, flush=True)
                    next_attempt = time.monotonic() + 2
                time.sleep(0.05)
        finally:
            stop_process(driver)
            stop_process(receiver)
