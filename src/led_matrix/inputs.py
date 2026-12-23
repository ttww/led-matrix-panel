"""Optional ESP32 USB serial inputs."""

import json
import logging
from contextlib import contextmanager
from threading import Event, Thread
from time import monotonic

from PIL import ImageDraw

from .layout import SIZE
from .layout_sets import valid_name
from .typography import font

BUTTONS = {"previous": "Previous scene", "next": "Next scene", "power": "Power"}
KEYES = {
    "0x46": "up", "0x44": "left", "0x40": "ok", "0x43": "right", "0x15": "down",
    "0x16": "1", "0x19": "2", "0x0D": "3", "0x0C": "4", "0x18": "5", "0x5E": "6",
    "0x08": "7", "0x1C": "8", "0x5A": "9", "0x42": "*", "0x52": "0", "0x4A": "#",
}
DEFAULT_IR = {
    "left": "previous", "right": "next", "ok": "power",
    "up": "brighter", "down": "dimmer", "0": "auto_brightness",
    "*": "random", "#": "cycle", **{str(i): f"slot:{i}" for i in range(1, 10)},
}
FEEDBACK_SECONDS = 1.2
LOGGER = logging.getLogger(__name__)


def load_inputs(path, *, missing_ok=False):
    try:
        options = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if missing_ok:
            return {"esp32_port": "auto"}
        raise
    if not isinstance(options, dict):
        raise ValueError("Expected an input configuration object")
    legacy = {"previous", "next", "power", "motion", "veml7700_bus"}
    if options.keys() & legacy:
        LOGGER.warning("Ignoring retired Pi inputs in %s. Configure esp32_port for USB inputs.", path)
        options = {key: value for key, value in options.items() if key not in legacy}
    if options.keys() - {"esp32_port", "ir_keys", "brightness_step", "cycle_seconds"}:
        raise ValueError("Unknown input option")
    for key, limit in (("brightness_step", 100), ("cycle_seconds", 86400)):
        if key in options and (type(options[key]) is not int or not 1 <= options[key] <= limit):
            raise ValueError(f"{key} must be an integer from 1 to {limit}")
    mapping = options.get("ir_keys", {})
    if not isinstance(mapping, dict) or mapping.keys() - DEFAULT_IR.keys():
        raise ValueError("Expected ir_keys with KEYES button names")
    for key, action in mapping.items():
        if action is None or action in DEFAULT_IR.values():
            continue
        if not isinstance(action, str) or not action.startswith("scene:") or not valid_name(action[6:]):
            raise ValueError(f"Invalid IR action for {key}")
    if "esp32_port" in options:
        port = options["esp32_port"]
        if port == "auto":
            return options
        if not isinstance(port, str) or not port.startswith("/dev/") or "\0" in port:
            raise ValueError("esp32_port requires auto or an absolute /dev/ serial device path")
    return options


def detect_esp32():
    from serial.tools.list_ports import comports

    # Only match native Espressif USB Serial/JTAG, never generic USB UARTs.
    matches = [p.device for p in comports() if (p.vid, p.pid) == (0x303A, 0x1001)]
    if len(matches) > 1:
        raise OSError("Multiple Espressif devices found. Set esp32_port in .hardware-inputs.json")
    return matches[0] if matches else None


def watch_esp32(port, press, lux, stop, ir_keys=None):
    mapping = {**DEFAULT_IR, **(ir_keys or {})}
    try:
        import serial
    except ImportError as exc:
        LOGGER.warning("ESP32 inputs unavailable: %s", exc)
        return

    failing = False
    while not stop.is_set():
        try:
            device_path = detect_esp32() if port == "auto" else port
            if device_path is None:
                failing = False
                stop.wait(2)
                continue
            with serial.Serial(device_path, baudrate=115200, timeout=0.25, exclusive=True) as device:
                LOGGER.info("ESP32 serial connected on %s", device_path)
                failing = False
                line = bytearray()
                discard = False
                last_lux = None
                while not stop.is_set():
                    chunk = device.read_until(b"\n", size=128)
                    if not discard:
                        line.extend(chunk)
                        discard = len(line) > 128
                    if chunk.endswith(b"\n"):
                        if not discard:
                            try:
                                event = json.loads(line.decode("ascii"))
                            except (UnicodeError, ValueError, RecursionError):
                                event = None
                            if isinstance(event, dict):
                                action = event.get("button")
                                value = event.get("lux")
                                if isinstance(action, str) and action in BUTTONS:
                                    press(action, "esp32")
                                elif (event.get("ir") == "NEC" and event.get("address") == "0x00"
                                      and event.get("repeat") is False and isinstance(event.get("command"), str)):
                                    action = mapping.get(KEYES.get(event["command"]))
                                    if action:
                                        press(action, "ir")
                                elif "lux" in event and (
                                    value is None or type(value) in (int, float) and 0 <= value <= 1_000_000
                                ):
                                    lux(value)
                                    last_lux = monotonic() if value is not None else None
                        line.clear()
                        discard = False
                    if last_lux is not None and monotonic() - last_lux > 4:
                        lux(None)
                        last_lux = None
        except OSError as exc:
            if not failing:
                LOGGER.warning("ESP32 inputs unavailable on %s: %s", port, exc)
            failing = True
            lux(None)
            stop.wait(2)


@contextmanager
def watch_inputs(options, press, lux):
    if "esp32_port" not in options:
        yield
        return
    stop = Event()
    worker = Thread(target=watch_esp32, args=(options["esp32_port"], press, lux, stop,
                                               options.get("ir_keys")), daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(1)


def draw_feedback(frame, message):
    draw = ImageDraw.Draw(frame)
    scale = max(1, min(frame.size) // SIZE)
    typeface = font(12 * scale)
    width = frame.width - 16 * scale
    if draw.textlength(message, font=typeface) > width:
        while draw.textlength(message + "…", font=typeface) > width:
            message = message[:-1]
        message += "…"
    draw.rounded_rectangle((3*scale, frame.height - 25*scale, frame.width - 4*scale, frame.height - 4*scale),
                           radius=3*scale, width=scale, fill="black", outline="#69bfd1")
    draw.text((frame.width // 2, frame.height - 15*scale), message, fill="white", font=typeface, anchor="mm")
