"""Optional Raspberry Pi button, motion and ambient light inputs."""

import json
import logging
from contextlib import ExitStack, contextmanager
from threading import Event, Thread

from PIL import ImageDraw

from .typography import font

BUTTONS = {"previous": "Previous scene", "next": "Next scene", "power": "Power"}
GPIO_INPUTS = (*BUTTONS, "motion")
REGULAR_GPIO = (
    {4, 7, 8, 9, 10, 11, 15, 17, 18, 22, 23, 24, 25, 27},
    {5, 6, 12, 13, 19, 20},
    {2, 3, 14, 16, 21, 26},
)
FEEDBACK_SECONDS = 1.2
VEML7700_ADDRESS = 0x10
VEML7700_CONFIG = 0x1000  # Gain 1/8, integration time 100 ms, ALS enabled.
VEML7700_LUX_PER_COUNT = 0.5376
LOGGER = logging.getLogger(__name__)


def load_inputs(path, *, missing_ok=False):
    try:
        options = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if missing_ok:
            return {}
        raise
    return validate_inputs(options)


def validate_inputs(options):
    if not isinstance(options, dict) or options.keys() - {*GPIO_INPUTS, "veml7700_bus"}:
        raise ValueError("Invalid input configuration")
    pins = []
    for name in GPIO_INPUTS:
        if name in options:
            pin = options[name]
            if type(pin) is not int or not 0 <= pin <= 27 or pin in pins:
                raise ValueError(f"{name} requires a distinct BCM GPIO number (0–27)")
            pins.append(pin)
    bus = options.get("veml7700_bus")
    if "veml7700_bus" in options:
        if type(bus) is not int or not 0 <= bus <= 255:
            raise ValueError("veml7700_bus requires an I²C bus number (0–255)")
        if bus == 1 and set(pins).intersection({2, 3}):
            raise ValueError("GPIO 2 and 3 are reserved for I²C bus 1")
    return options


def check_input_pins(options, profile):
    if profile["hardware_mapping"] != "regular" or not options:
        return
    occupied = set().union(*REGULAR_GPIO[:profile["parallel"]])
    pins = {options[name] for name in GPIO_INPUTS if name in options}
    if options.get("veml7700_bus") == 1:
        pins.update({2, 3})
    conflicts = sorted(occupied & pins)
    if conflicts:
        raise ValueError(f"Raspberry Pi inputs overlap the regular matrix mapping on BCM GPIO {conflicts}")


def sample_lux(bus_number, update, stop):
    try:
        from smbus2 import SMBus
    except ImportError as exc:
        LOGGER.warning("VEML7700 unavailable: %s", exc)
        return
    failing = False
    while not stop.is_set():
        try:
            with SMBus(bus_number) as bus:
                bus.write_word_data(VEML7700_ADDRESS, 0x00, VEML7700_CONFIG)
                if not stop.wait(0.25):
                    while not stop.is_set():
                        counts = bus.read_word_data(VEML7700_ADDRESS, 0x04)
                        update(round(counts * VEML7700_LUX_PER_COUNT, 2))
                        failing = False
                        stop.wait(1)
        except OSError as exc:
            if not failing:
                LOGGER.warning("VEML7700 unavailable: %s", exc)
            failing = True
            update(None)
            stop.wait(5)


class GPIOBindings:
    def __init__(self, press, motion):
        self.press, self.motion = press, motion
        self.devices = ExitStack()
        self.options = {}

    def setup(self, options, *, strict=False):
        self.devices.close()
        self.motion(None)
        if not options:
            return
        try:
            from gpiozero import DigitalInputDevice
        except ImportError as exc:
            if strict:
                raise RuntimeError("GPIO Zero is unavailable in the Pi environment") from exc
            LOGGER.warning("GPIO inputs unavailable: %s", exc)
            return
        for name, pin in options.items():
            try:
                with ExitStack() as device_stack:
                    device = device_stack.enter_context(DigitalInputDevice(
                        pin, pull_up=name != "motion", bounce_time=0.07))
                    if name == "motion":
                        device.when_activated = lambda: self.motion(True)
                        device.when_deactivated = lambda: self.motion(False)
                        self.motion(device.is_active)
                    else:
                        device.when_activated = lambda action=name: self.press(action, "gpio")
                    self.devices.callback(device_stack.pop_all().close)
            except Exception as exc:
                message = f"Input {name} on BCM GPIO {pin} unavailable: {exc}"
                if strict:
                    raise RuntimeError(message) from exc
                LOGGER.warning("%s", message)

    def prepare(self, options):
        previous = self.options

        def rollback():
            self.setup(previous)
            self.options = previous

        gpio = {name: options[name] for name in GPIO_INPUTS if name in options}
        try:
            self.setup(gpio, strict=True)
        except (OSError, RuntimeError):
            rollback()
            raise
        self.options = gpio
        return rollback


@contextmanager
def watch_inputs(options, press, motion, lux):
    with ExitStack() as stack:
        gpio = GPIOBindings(press, motion)
        stack.callback(gpio.devices.close)
        gpio.options = {name: options[name] for name in GPIO_INPUTS if name in options}
        gpio.setup(gpio.options)
        if "veml7700_bus" in options:
            stop = Event()
            worker = Thread(target=sample_lux, args=(options["veml7700_bus"], lux, stop), daemon=True)
            worker.start()
            stack.callback(worker.join, 1)
            stack.callback(stop.set)
        yield gpio


def draw_feedback(frame, message):
    draw = ImageDraw.Draw(frame)
    typeface = font(12)
    width = frame.width - 16
    if draw.textlength(message, font=typeface) > width:
        while draw.textlength(message + "…", font=typeface) > width:
            message = message[:-1]
        message += "…"
    draw.rounded_rectangle((3, frame.height - 25, frame.width - 4, frame.height - 4),
                           radius=3, fill="black", outline="#69bfd1")
    draw.text((frame.width // 2, frame.height - 15), message, fill="white", font=typeface, anchor="mm")
