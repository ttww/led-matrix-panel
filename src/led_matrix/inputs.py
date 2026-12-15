"""Optional ESP32 USB serial inputs."""

import json
import logging
from contextlib import contextmanager
from threading import Event, Thread
from time import monotonic

from PIL import ImageDraw

from .layout import SIZE
from .typography import font

BUTTONS = {"previous": "Previous scene", "next": "Next scene", "power": "Power"}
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
    if options.keys() - {"esp32_port"}:
        raise ValueError("Unknown input option. Expected esp32_port")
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


def watch_esp32(port, press, lux, stop):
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
    worker = Thread(target=watch_esp32, args=(options["esp32_port"], press, lux, stop), daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(1)


def draw_feedback(frame, message):
    draw = ImageDraw.Draw(frame)
    scale = max(1, frame.width // SIZE)
    typeface = font(12 * scale)
    width = frame.width - 16 * scale
    if draw.textlength(message, font=typeface) > width:
        while draw.textlength(message + "…", font=typeface) > width:
            message = message[:-1]
        message += "…"
    draw.rounded_rectangle((3*scale, frame.height - 25*scale, frame.width - 4*scale, frame.height - 4*scale),
                           radius=3*scale, width=scale, fill="black", outline="#69bfd1")
    draw.text((frame.width // 2, frame.height - 15*scale), message, fill="white", font=typeface, anchor="mm")
