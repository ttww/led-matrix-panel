"""Shared module settings for the editor, layout loader and renderer."""

from dataclasses import dataclass
from typing import Tuple

from PIL import ImageColor

from .typography import DOWNSCALE_FILTERS, FONT_CHOICES, FONT_LEGACY
from .weather import coordinates


@dataclass(frozen=True)
class Field:
    label: str
    default: object
    choices: Tuple[str, ...] = ()
    bounds: Tuple[int, ...] = ()
    unit: str = ""


BACKGROUND = Field("Background", "#000000")
FONT_FIELDS = {
    "font_preset": Field("Font", FONT_LEGACY, (*FONT_CHOICES, FONT_LEGACY)),
    "font": Field("Custom font file", ""),
}
ANTIALIAS = Field("Antialiasing", "Smooth", ("Smooth", "Pixel"))
TEXT = {
    **FONT_FIELDS,
    "antialias": ANTIALIAS,
    "background": BACKGROUND,
    "opacity": Field("Text opacity", 100, bounds=(0, 100), unit="%"),
    "size": Field("Font size (0 = automatic)", 0, bounds=(0, 128), unit="px"),
    "color": Field("Text color", "#b5fbe3"),
}
CALENDAR = {**TEXT, "language": Field("Day and month names", "de", ("de", "en"))}
LOCATION = Field("Latitude, longitude", "48.52, 9.06")
SOLID_TEST_COLORS = {
    "test white": (255, 255, 255),
    "test red": (255, 0, 0),
    "test green": (0, 255, 0),
    "test blue": (0, 0, 255),
}
CLOCK_PALETTES = {
    "Segment": {"inactive_color": Field("Inactive segments", "#18100c")},
    "Flip": {
        "upper_color": Field("Upper flap", "#303c4b"),
        "lower_color": Field("Lower flap", "#1b242e"),
        "seam_color": Field("Flap seam", "#080d13"),
    },
}
ANALOG_HANDS = {
    "face_color": Field("Dial face", "auto"),
    "hour_color": Field("Hour hand", "auto"),
    "minute_color": Field("Minute hand", "auto"),
    "second_color": Field("Seconds hand color", "auto"),
    "hour_mark_color": Field("Hour marks", "auto"),
}
ANALOG_DIAL = {
    "minute_mark_color": Field("Minute marks", "auto"),
    "accent_mark_color": Field("Accent marks", "auto"),
    "numeral_color": Field("Numerals", "auto"),
    "hub_color": Field("Center cap", "auto"),
    "hub_pin_color": Field("Center pin", "auto"),
}
CLOCK_PARTS = {
    "clock": {
        **CLOCK_PALETTES,
        "Segment": {**CLOCK_PALETTES["Segment"], "dim": Field("DIM", 0, bounds=(0, 100), unit="%")},
    },
    "analog": {"Ocean": ANALOG_DIAL, "Amber": ANALOG_DIAL},
}
ALPHA_MODULES = {*CLOCK_PARTS, "life", "tesseract", "eyes"}
COLOR_FIELDS = {"color", "background", "trail_color", "second_edge_color", "bridge_color", *ANALOG_HANDS, *ANALOG_DIAL} | {
    key for palette in CLOCK_PALETTES.values() for key in palette
}


def supports_alpha(module, key):
    return key == "background" or (module in ALPHA_MODULES and key in COLOR_FIELDS)


def rgba_color(value):
    return (0, 0, 0, 0) if value == "transparent" else ImageColor.getcolor(value, "RGBA")


FIELDS = {
    "eyes": {
        "style": Field("Style", "Echt", ("Echt", "Künstlich", "Katzenaugen", "Roboter", "Lady-Like", "Mordor", "Schneckenaugen")),
        "count": Field("Eye count", "2", ("1", "2")),
        "eye_height": Field("Eye height (0 = automatic)", 0, bounds=(0, 100), unit="%"),
        "blink": Field("Blink", True),
        "movement": Field("Random gaze", True),
        "antialias": ANTIALIAS,
        "color": Field("Iris / accent", "auto"),
        "background": BACKGROUND,
    },
    "tesseract": {
        "antialias": ANTIALIAS,
        "background": BACKGROUND,
        "color": Field("First cube edges", "#54efd8"),
        "second_edge_color": Field("Second cube edges", "#816eff"),
        "bridge_color": Field("Connecting edges", "#ffd387"),
        "speed": Field("Rotation speed", 38, bounds=(0, 180), unit="°/s"),
        "line_width": Field("Line width", 1, bounds=(1, 4), unit="px"),
    },
    "life": {
        "background": BACKGROUND,
        "color": Field("Live cells", "#66f5c2"),
        "trail_color": Field("Afterglow", "#427ddd"),
        "cell_size": Field("Cell size", 1, bounds=(1, 8), unit="px"),
        "step_ms": Field("Generation interval", 110, bounds=(40, 2000), unit="ms"),
        "glow_ms": Field("Afterglow duration", 850, bounds=(0, 10000), unit="ms"),
        "seed_interval": Field("New pattern interval", 5, bounds=(1, 120), unit="s"),
    },
    "analog": {"style": Field("Style", "Classic", ("Classic", "Ocean", "Amber")),
               "background": BACKGROUND, "color": Field("Dial rim / base color", "#ffffff"),
               "seconds": Field("Seconds hand", "on", ("on", "off")),
               "antialias": ANTIALIAS, **FONT_FIELDS,
               **ANALOG_HANDS, **ANALOG_DIAL},
    "forecast": {**TEXT, "location": LOCATION,
                 "day": Field("Forecast day", "tomorrow", ("today", "tomorrow", "day after tomorrow"))},
    "display": {
        "render_resolution": Field("Overrender resolution", "512", ("128", "256", "512")),
        "downscale_filter": Field("Downscale filter", "BOX", tuple(DOWNSCALE_FILTERS)),
        "pattern": Field("Output", "layout", ("layout", "test", *SOLID_TEST_COLORS)),
        "rotation": Field("Panel rotation (clockwise)", "0", ("0", "90", "180", "270")),
        "mode": Field("Brightness source", "manual", ("manual", "solar", "lux")),
        "brightness": Field("Brightness / maximum", 100, bounds=(0, 100), unit="%"),
        "minimum": Field("Automatic minimum", 10, bounds=(0, 100), unit="%"),
        "location": LOCATION, "lux_file": Field("Lux sensor file", "ambient-lux.txt"),
        "full_lux": Field("Illuminance for maximum brightness", 500, bounds=(1, 100000), unit="lx"),
    },
    "weather": {**TEXT, "location": LOCATION},
    "clock": {"style": Field("Style", "Text", ("Text", "Segment", "Flip")), **CALENDAR,
              "format": Field("Time format", "%H:%M"),
              "blink_separators": Field("Blink separators", "on", ("on", "off")),
              **CLOCK_PARTS["clock"]["Segment"], **CLOCK_PARTS["clock"]["Flip"]},
    "date": {**CALENDAR, "format": Field("Date format", "%a, %d. %b")},
    "ticker": {**TEXT, "color": Field("Text color", "#ffce71")},
    "photo": {
        "background": BACKGROUND,
        "mode": Field("Image mode", "fit", ("fit", "fill")),
        "zoom": Field("Zoom", 100, bounds=(10, 400), unit="%"),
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
            elif supports_alpha(module, key):
                rgba_color(value)
            elif len(ImageColor.getrgb(value)) != 3:
                raise ValueError(f"{field.label}: expected an RGB color")
        if key == "location":
            coordinates(value)
        values[key] = value
    return values
