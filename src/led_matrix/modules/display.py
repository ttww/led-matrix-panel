"""Global display controls, applied after composing all layers."""

import math
from calendar import isleap
from datetime import timezone
from functools import lru_cache

from PIL import Image, ImageDraw, ImageEnhance

from ..layer_types import Field, LOCATION, Module
from ..layout import SIZE, Window
from ..typography import DOWNSCALE_FILTERS
from ..weather import coordinates


SOLID_TEST_COLORS = {
    "test white": (255, 255, 255),
    "test red": (255, 0, 0),
    "test green": (0, 255, 0),
    "test blue": (0, 0, 255),
}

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
            if math.isfinite(value) and value >= 0:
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


def output_frame(frame, now, directory, settings, ambient_lux=None, *, elapsed=0, state=None):
    pattern = settings["pattern"]
    if pattern == "layout":
        if settings["saturation"] != 100:
            frame = ImageEnhance.Color(frame).enhance(settings["saturation"] / 100)
        if settings["contrast"] != 100:
            frame = ImageEnhance.Contrast(frame).enhance(settings["contrast"] / 100)
    elif pattern in SOLID_TEST_COLORS:
        frame = Image.new("RGB", frame.size, SOLID_TEST_COLORS[pattern])
    elif pattern == "test":
        frame = Image.new("RGB", frame.size)
        draw = ImageDraw.Draw(frame)
        half, rows = frame.width // 2, frame.height // 2
        for index, color in enumerate(("red", "green", "blue", "white")):
            x, y = index % 2 * half, index // 2 * rows
            draw.rectangle((x, y, x+half-1, y+rows-1), outline=color)
            draw.rectangle((x+3, y+3, x+10, y+10), fill=color)
            draw.text((x+half//2, y+rows//2), str(index+1), anchor="mm", fill=color)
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
                lux = read_lux(directory / settings["lux_file"], int(now.timestamp()))
                source = "file" if lux is not None else "solar"
        target, level = auto_brightness(settings, lux, now, elapsed=elapsed, state=state)
    factor = settings.get("factor", 100) / 100 if settings["pattern"] == "layout" else 1
    return level * factor, {"source": source, "lux": lux, "target": round(target * factor, 1),
                            "current": round(level * factor, 1)}


RESOLUTIONS = tuple(str(SIZE * factor) for factor in range(1, 9)) + ("2048",)


DISPLAY = Module(
    Window("display", "display", 0, 0, SIZE, SIZE, visible=False),
    {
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
        "pattern": Field("Output", "layout", ("layout", "test", *SOLID_TEST_COLORS)),
        "rotation": Field("Panel rotation (clockwise)", "0", ("0", "90", "180", "270")),
        "factor": Field("Scene brightness", 100, bounds=(0, 100), unit="%"),
        "contrast": Field("Contrast", 100, bounds=(0, 200), unit="%"),
        "saturation": Field("Color saturation", 100, bounds=(0, 200), unit="%"),
    },
    None,
    stateful=True,
)
