"""Shared module settings for the editor, layout loader and renderer."""

from dataclasses import dataclass
from typing import Tuple

from PIL import ImageColor

from .weather import coordinates


@dataclass(frozen=True)
class Field:
    label: str
    default: object
    choices: Tuple[str, ...] = ()
    bounds: Tuple[int, ...] = ()


BACKGROUND = Field("Background (color or transparent)", "#000000")
TEXT = {
    "background": BACKGROUND,
    "opacity": Field("Text opacity (%)", 100, bounds=(0, 100)),
    "font": Field("Font file (empty = built-in)", ""),
    "size": Field("Font size (0 = automatic)", 0, bounds=(0, 128)),
    "color": Field("Text color", "#b5fbe3"),
}
CALENDAR = {**TEXT, "language": Field("Day and month names", "de", ("de", "en"))}
LOCATION = Field("Latitude, longitude", "48.52, 9.06")
CLOCK_PALETTES = {
    "Segment": {"inactive_color": Field("Inactive segments", "#18100c")},
    "Flip": {
        "upper_color": Field("Upper flap", "#303c4b"),
        "lower_color": Field("Lower flap", "#1b242e"),
        "seam_color": Field("Flap seam", "#080d13"),
    },
}
ANALOG_HANDS = {
    "hour_color": Field("Hour hand", "auto"),
    "minute_color": Field("Minute hand", "auto"),
    "second_color": Field("Seconds hand color", "auto"),
    "hour_mark_color": Field("Hour marks", "auto"),
}
ANALOG_DIAL = {
    "face_color": Field("Dial face", "auto"),
    "minute_mark_color": Field("Minute marks", "auto"),
    "accent_mark_color": Field("Accent marks", "auto"),
    "numeral_color": Field("Numerals", "auto"),
    "hub_color": Field("Center cap", "auto"),
    "hub_pin_color": Field("Center pin", "auto"),
}
CLOCK_PARTS = {
    "clock": CLOCK_PALETTES,
    "analog": {"Ocean": ANALOG_DIAL, "Amber": ANALOG_DIAL},
}
ALPHA_MODULES = {*CLOCK_PARTS, "life"}
COLOR_FIELDS = {"color", "background", "trail_color", *ANALOG_HANDS, *ANALOG_DIAL} | {
    key for palette in CLOCK_PALETTES.values() for key in palette
}


def rgba_color(value):
    return (0, 0, 0, 0) if value == "transparent" else ImageColor.getcolor(value, "RGBA")


FIELDS = {
    "life": {
        "background": BACKGROUND,
        "color": Field("Live cells", "#66f5c2"),
        "trail_color": Field("Afterglow", "#427ddd"),
        "cell_size": Field("Cell size (px)", 1, bounds=(1, 8)),
        "step_ms": Field("Generation interval (ms)", 110, bounds=(40, 2000)),
        "glow_ms": Field("Afterglow duration (ms)", 850, bounds=(0, 10000)),
        "seed_interval": Field("New pattern interval (s)", 5, bounds=(1, 120)),
    },
    "analog": {"style": Field("Style", "Classic", ("Classic", "Ocean", "Amber")),
               "background": BACKGROUND, "color": Field("Dial rim / base color", "#ffffff"),
               "seconds": Field("Seconds hand", "on", ("on", "off")),
               **ANALOG_HANDS, **ANALOG_DIAL},
    "forecast": {**TEXT, "location": LOCATION,
                 "day": Field("Forecast day", "tomorrow", ("today", "tomorrow", "day after tomorrow"))},
    "display": {
        "pattern": Field("Output", "layout", ("layout", "test")),
        "rotation": Field("Panel rotation (clockwise)", "0", ("0", "90", "180", "270")),
        "mode": Field("Brightness source", "manual", ("manual", "solar", "lux")),
        "brightness": Field("Brightness / maximum (%)", 100, bounds=(0, 100)),
        "minimum": Field("Automatic minimum (%)", 10, bounds=(0, 100)),
        "location": LOCATION, "lux_file": Field("Lux sensor file", "ambient-lux.txt"),
        "full_lux": Field("Lux for maximum brightness", 500, bounds=(1, 100000)),
    },
    "weather": {**TEXT, "location": LOCATION},
    "clock": {"style": Field("Style", "Text", ("Text", "Segment", "Flip")), **CALENDAR,
              "format": Field("Time format", "%H:%M"),
              **CLOCK_PALETTES["Segment"], **CLOCK_PALETTES["Flip"]},
    "date": {**CALENDAR, "format": Field("Date format", "%a, %d. %b")},
    "ticker": {**TEXT, "color": Field("Text color", "#ffce71")},
    "photo": {
        "background": BACKGROUND,
        "mode": Field("Image mode", "fit", ("fit", "fill")),
        "zoom": Field("Zoom (%)", 100, bounds=(10, 400)),
    },
}


def settings_for(module, overrides):
    fields = FIELDS[module]
    if not isinstance(overrides, dict) or overrides.keys() - fields.keys():
        raise ValueError(f"Invalid settings for {module}")
    values = {}
    for key, field in fields.items():
        value = overrides.get(key, field.default)
        if type(value) is not type(field.default):
            raise ValueError(f"Invalid type for {field.label}")
        if field.choices and value not in field.choices:
            raise ValueError(f"{field.label}: choose from {', '.join(field.choices)}")
        if field.bounds and not field.bounds[0] <= value <= field.bounds[1]:
            raise ValueError(f"{field.label}: expected {field.bounds[0]} to {field.bounds[1]}")
        if key in COLOR_FIELDS:
            if value == "auto" and field.default == "auto":
                pass
            elif module in ALPHA_MODULES:
                rgba_color(value)
            elif not (key == "background" and value == "transparent") and len(ImageColor.getrgb(value)) != 3:
                raise ValueError(f"{field.label}: expected an RGB color")
        if key == "location":
            coordinates(value)
        values[key] = value
    return values
