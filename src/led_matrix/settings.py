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
FIELDS = {
    "analog": {"style": Field("Style", "Classic", ("Classic", "Ocean", "Amber")),
               "background": BACKGROUND, "color": Field("Hands and dial", "#ffffff"),
               "seconds": Field("Seconds hand", "on", ("on", "off"))},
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
    "clock": {**CALENDAR, "style": Field("Style", "Text", ("Text", "Segment", "Flip")),
              "format": Field("Time format", "%H:%M")},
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
        if key in ("background", "color") and not (key == "background" and value == "transparent"):
            if len(ImageColor.getrgb(value)) != 3:
                raise ValueError(f"{field.label}: expected an RGB color")
        if key == "location":
            coordinates(value)
        values[key] = value
    return values
