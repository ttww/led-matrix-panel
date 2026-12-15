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

def sunlight(now, location):
    """Estimate daylight using the NOAA solar-position equations in UTC."""
    lat, lon = coordinates(location)
    utc = now.astimezone(timezone.utc)
    hour = utc.hour + utc.minute / 60
    year_days = 365 + isleap(utc.year)
    g = math.tau / year_days * (utc.timetuple().tm_yday - 1 + (hour - 12) / 24)
    sin, cos = math.sin, math.cos
    eq = 229.18 * (0.000075 + 0.001868*cos(g) - 0.032077*sin(g)
                   - 0.014615*cos(2*g) - 0.040849*sin(2*g))
    decl = (0.006918 - 0.399912*cos(g) + 0.070257*sin(g) - 0.006758*cos(2*g)
            + 0.000907*sin(2*g) - 0.002697*cos(3*g) + 0.00148*sin(3*g))
    lat = math.radians(lat)
    angle = math.radians(hour*15 + lon + eq/4 - 180)
    elevation = math.degrees(math.asin(max(-1, min(1, sin(lat)*sin(decl) + cos(lat)*cos(decl)*cos(angle)))))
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
        half = frame.width // 2
        for index, color in enumerate(("red", "green", "blue", "white")):
            x, y = index % 2 * half, index // 2 * half
            draw.rectangle((x, y, x+half-1, y+half-1), outline=color)
            draw.rectangle((x+3, y+3, x+10, y+10), fill=color)
            draw.text((x+half//2, y+half//2), str(index+1), anchor="mm", fill=color)
    level = target = settings["brightness"]
    mode = source = settings["mode"]
    lux = None
    if mode != "manual":
        if mode == "lux":
            lux = ambient_lux
            if lux is None:
                lux = read_lux(directory / settings["lux_file"], int(now.timestamp()))
                source = "file" if lux is not None else "solar"
        fraction = (sunlight(now, settings["location"]) if lux is None else
                    min(1, math.log1p(lux) / math.log1p(settings["full_lux"])))
        floor = min(settings["minimum"], level)
        target = floor + fraction * (level - floor)
        if mode == "lux":
            fraction = smooth_lux(fraction, elapsed, settings["lux_smoothing"], state)
        level = floor + fraction * (level - floor)
    if level != 100:
        frame = ImageEnhance.Brightness(frame).enhance(level / 100)
    # Keep the measurement and both percentages tied to the same rendered frame.
    frame.info["brightness"] = {"source": source, "lux": lux,
                                "target": round(target, 1), "current": round(level, 1)}
    return frame


RESOLUTIONS = tuple(str(SIZE * factor) for factor in range(1, 9)) + ("2048",)


DISPLAY = Module(
    Window("display", "display", 0, 0, SIZE, SIZE, visible=False),
    {
        "preview_resolution": Field("Preview resolution", str(SIZE), RESOLUTIONS),
        "render_resolution": Field("Smoothing target (px)", "256", RESOLUTIONS),
        "downscale_filter": Field("Downscale filter", "LANCZOS", tuple(DOWNSCALE_FILTERS)),
        "pattern": Field("Output", "layout", ("layout", "test", *SOLID_TEST_COLORS)),
        "rotation": Field("Panel rotation (clockwise)", "0", ("0", "90", "180", "270")),
        "mode": Field("Brightness source", "manual", ("manual", "solar", "lux")),
        "brightness": Field("Brightness / maximum", 100, bounds=(0, 100), unit="%"),
        "minimum": Field("Automatic minimum", 10, bounds=(0, 100), unit="%"),
        "full_lux": Field("Illuminance for maximum brightness", 500, bounds=(1, 100000), unit="lx"),
        "lux_smoothing": Field("Lux smoothing", 5, bounds=(0, 60), unit="s"),
        "location": LOCATION, "lux_file": Field("Lux sensor file", "ambient-lux.txt"),
        "contrast": Field("Contrast", 100, bounds=(0, 200), unit="%"),
        "saturation": Field("Color saturation", 100, bounds=(0, 200), unit="%"),
    },
    None,
    stateful=True,
)
