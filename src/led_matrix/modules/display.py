"""Device and scene output controls, applied after composing all layers."""

import math
from calendar import isleap
from datetime import timezone
from functools import lru_cache

from PIL import Image, ImageDraw, ImageEnhance

from ..layer_types import Field, LOCATION
from ..layout import SIZE
from ..typography import DOWNSCALE_FILTERS
from ..weather import coordinates


SOLID_TEST_COLORS = {
    "test white": (255, 255, 255),
    "test red": (255, 0, 0),
    "test green": (0, 255, 0),
    "test blue": (0, 0, 255),
}


# sRGB, row-major from the top left. The editor uses the same patches at full intensity.
CALIBRATION_COLORS = (
    "000000", "333333", "666666", "999999", "cccccc", "ffffff",
    "ff0000", "00ff00", "0000ff", "00ffff", "ff00ff", "ffff00",
    "600000", "006000", "000060", "ff8000", "8000ff", "00c0a0",
    "ffaaaa", "aaffaa", "aaaaff", "ff99cc", "e0c8a0", "fff0cc",
    "c68668", "d6b77c", "6699cc", "80b040", "245838", "007b99",
    "800000", "008000", "000080", "008080", "800080", "808000",
)
CALIBRATION_GRID = Image.frombytes("RGB", (6, 6), bytes.fromhex("".join(CALIBRATION_COLORS)))


def calibration_chart(size):
    return CALIBRATION_GRID.resize(size, Image.Resampling.NEAREST)


def solar_elevation(now, location):
    """Estimate solar elevation using the NOAA solar-position equations in UTC."""
    lat, lon = coordinates(location)
    utc = now.astimezone(timezone.utc)
    hour = utc.hour + utc.minute / 60 + utc.second / 3600
    year_days = 365 + isleap(utc.year)
    g = math.tau / year_days * (utc.timetuple().tm_yday - 1 + (hour - 12) / 24)
    sin, cos = math.sin, math.cos
    eq = 229.18 * (0.000075 + 0.001868*cos(g) - 0.032077*sin(g)
                   - 0.014615*cos(2*g) - 0.040849*sin(2*g))
    decl = (0.006918 - 0.399912*cos(g) + 0.070257*sin(g) - 0.006758*cos(2*g)
            + 0.000907*sin(2*g) - 0.002697*cos(3*g) + 0.00148*sin(3*g))
    lat = math.radians(lat)
    angle = math.radians(hour*15 + lon + eq/4 - 180)
    return math.degrees(math.asin(max(-1, min(1, sin(lat)*sin(decl) + cos(lat)*cos(decl)*cos(angle)))))


def sunlight(now, location):
    elevation = solar_elevation(now, location)
    return max(0, min(1, (elevation + 6) / 26))


@lru_cache(maxsize=8)
def read_lux(path, second):
    try:
        if path.is_file():
            with path.open(encoding="ascii") as source:
                value = float(source.read(64))
            if 0 <= value <= 1_000_000:
                return value
    except (OSError, ValueError):
        pass
    return None


def validate_lux_curve(points):
    previous = -1
    for point in points:
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError("Expected [lux, brightness] pairs")
        lux, level = point
        if type(lux) not in (int, float) or not 0 <= lux <= 1_000_000 or lux <= previous:
            raise ValueError("Lux values must increase strictly from 0 to 1000000 lx")
        if type(level) is not int or not 0 <= level <= 100:
            raise ValueError("Point brightness must be an integer from 0 to 100%")
        previous = lux


def curve_brightness(lux, points):
    """Interpolate absolute percentages in linear lux, holding both endpoints."""
    if lux <= points[0][0]:
        return points[0][1]
    for index in range(1, len(points)):
        right, high = points[index]
        if lux <= right:
            left, low = points[index - 1]
            return low + (high - low) * ((lux - left) / (right - left))
    return points[-1][1]


def auto_brightness(settings, lux, now=None, *, elapsed=0, state=None):
    """Return the target and applied levels for the renderer and curve editor."""
    maximum = settings["brightness"]
    floor = min(settings["minimum"], maximum)
    points = settings["lux_curve"] if settings["mode"] == "lux" else []
    if lux is None:
        fraction = sunlight(now, settings["location"])
    elif points:
        fraction = curve_brightness(lux, points) / 100
    else:
        fraction = min(1, math.log1p(lux) / math.log1p(settings["full_lux"]))
    if points:
        # Use the same scale for custom points and transitions to the solar fallback.
        if lux is None:
            fraction = (floor + fraction * (maximum - floor)) / 100
        floor, maximum = 0, 100
    target = floor + fraction * (maximum - floor)
    if state is not None and settings["mode"] == "lux":
        if state.get("curve") != points:
            state["curve"] = points
            state.pop("lux", None)
        fraction = smooth_lux(fraction, elapsed, settings["lux_smoothing"], state)
    return target, floor + fraction * (maximum - floor)


def smooth_lux(target, elapsed, seconds, state):
    """Filter the brightness fraction independently of the render frame rate."""
    if state is None:
        return target
    previous, timestamp = state.get("lux", (target, elapsed))
    if seconds and elapsed >= timestamp:
        # Three time constants bring the output within 5% of the target.
        remaining = (previous - target) * math.exp(-3 * (elapsed - timestamp) / seconds)
        if abs(remaining) > 0.0001:
            target += remaining
    state["lux"] = target, elapsed
    return target


@lru_cache(maxsize=32)
def _color_table(red, green, blue, gamma):
    if red == green == blue == 100 and gamma == 1:
        return None
    curve = [255 * (value / 255) ** (1 / gamma) for value in range(256)]
    return bytes(min(255, round(value * gain / 100)) for gain in (red, green, blue) for value in curve)


def color_table(settings):
    """Three 8-bit channel curves, applied before the display brightness limit."""
    return _color_table(settings.get("red", 100), settings.get("green", 100),
                        settings.get("blue", 100), settings.get("gamma", 1))


def output_frame(frame, now, directory, settings, ambient_lux=None, *, elapsed=0, state=None):
    pattern = settings["pattern"]
    if pattern == "layout":
        if settings["saturation"] != 100:
            frame = ImageEnhance.Color(frame).enhance(settings["saturation"] / 100)
        if settings["contrast"] != 100:
            frame = ImageEnhance.Contrast(frame).enhance(settings["contrast"] / 100)
    elif pattern in SOLID_TEST_COLORS:
        frame = Image.new("RGB", frame.size, SOLID_TEST_COLORS[pattern])
    elif pattern == "color calibration":
        frame = calibration_chart(frame.size)
    elif pattern == "test":
        frame = Image.new("RGB", frame.size)
        draw = ImageDraw.Draw(frame)
        half, rows = frame.width // 2, frame.height // 2
        for index, color in enumerate(("red", "green", "blue", "white")):
            x, y = index % 2 * half, index // 2 * rows
            draw.rectangle((x, y, x+half-1, y+rows-1), outline=color)
            draw.rectangle((x+3, y+3, x+10, y+10), fill=color)
            draw.text((x+half//2, y+rows//2), str(index+1), anchor="mm", fill=color)
    table = color_table(settings)
    if table is not None:
        frame = frame.point(table)
    level, info = brightness_level(settings, now, directory, ambient_lux, elapsed=elapsed, state=state)
    if level != 100:
        frame = ImageEnhance.Brightness(frame).enhance(level / 100)
    frame.info["brightness"] = info
    return frame


def brightness_level(settings, now, directory, ambient_lux=None, *, elapsed=0, state=None):
    level = target = settings["brightness"]
    mode = source = settings["mode"]
    lux = None
    if mode != "manual":
        if mode == "lux":
            lux = ambient_lux
            if lux is None:
                if settings["lux_file"]:
                    lux = read_lux(directory / settings["lux_file"], int(now.timestamp()))
                source = "file" if lux is not None else "solar"
        target, level = auto_brightness(settings, lux, now, elapsed=elapsed, state=state)
    factor = settings.get("factor", 100) / 100 if settings["pattern"] == "layout" else 1
    return level * factor, {"source": source, "lux": lux, "target": round(target * factor, 1),
                            "current": round(level * factor, 1)}


RESOLUTIONS = tuple(str(SIZE * factor) for factor in range(1, 9)) + ("2048",)


DISPLAY_FIELDS = {
    "mode": Field("Brightness source", "manual", ("manual", "solar", "lux")),
    "lux_curve": Field("Lux curve", []),
    "brightness": Field("Brightness / maximum", 100, bounds=(0, 100), unit="%"),
    "minimum": Field("Automatic minimum", 10, bounds=(0, 100), unit="%"),
    "full_lux": Field("Illuminance for maximum brightness", 500, bounds=(1, 100000), unit="lx"),
    "lux_smoothing": Field("Lux smoothing", 5, bounds=(0, 60), unit="s"),
    "location": LOCATION, "lux_file": Field("Lux sensor file", "ambient-lux.txt"),
    "preview_resolution": Field("Preview resolution", str(SIZE), RESOLUTIONS),
    "render_resolution": Field("Smoothing target (px)", "256", RESOLUTIONS),
    "downscale_filter": Field("Downscale filter", "LANCZOS", tuple(DOWNSCALE_FILTERS)),
    "pattern": Field("Output", "layout", ("layout", "test", "color calibration", *SOLID_TEST_COLORS)),
    "rotation": Field("Panel rotation (clockwise)", "0", ("0", "90", "180", "270")),
    "red": Field("Red", 100, bounds=(0, 200), unit="%"),
    "green": Field("Green", 100, bounds=(0, 200), unit="%"),
    "blue": Field("Blue", 100, bounds=(0, 200), unit="%"),
    "gamma": Field("Gamma", 1.0, bounds=(0.5, 3.0)),
    "factor": Field("Scene brightness", 100, bounds=(0, 100), unit="%"),
    "contrast": Field("Contrast", 100, bounds=(0, 200), unit="%"),
    "saturation": Field("Color saturation", 100, bounds=(0, 200), unit="%"),
}
