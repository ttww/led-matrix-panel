"""Shared field definitions and the rendering contract for display layers."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Tuple, TYPE_CHECKING

from PIL import Image, ImageColor

from .typography import FONT_CHOICES, FONT_LEGACY

FRAME_RATE = 25

if TYPE_CHECKING:
    from .layout import Window
    from .photo_cache import PhotoCache


@dataclass(frozen=True)
class Field:
    label: str
    default: object
    choices: Tuple[str, ...] = ()
    bounds: Tuple[float, ...] = ()
    unit: str = ""
    is_color: bool = False


def color_field(label, default):
    return Field(label, default, is_color=True)


def rgba_color(value):
    return (0, 0, 0, 0) if value == "transparent" else ImageColor.getcolor(value, "RGBA")


def paint_background(tile, rgb, alpha):
    if tile.mode == "RGBA":
        tile.alpha_composite(Image.new("RGBA", tile.size, (*rgb, alpha)))
    elif alpha:
        mask = Image.new("L", tile.size, alpha) if alpha < 255 else None
        tile.paste(rgb, (0, 0, *tile.size), mask)


def composite(tile, image, position=(0, 0), mask=None):
    """Preserve straight alpha on web layers and the fast RGB paste on the panel."""
    if tile.mode == "RGB":
        tile.paste(image, position, image if mask is None else mask)
        return
    if mask is not None:
        image = image.convert("RGBA")
        image.putalpha(mask)
    tile.alpha_composite(image, dest=position)


def paint_mask(tile, color, position, mask):
    if tile.mode == "RGB":
        x, y = position
        tile.paste(color, (x, y, x + mask.width, y + mask.height), mask)
    else:
        source = Image.new("RGBA", mask.size, color)
        source.putalpha(mask)
        tile.alpha_composite(source, dest=position)


@dataclass(frozen=True)
class RenderContext:
    now: datetime
    elapsed: float
    directory: Path
    samples: int
    resample: Image.Resampling
    weather_at: Optional[Callable] = None
    forecast_at: Optional[Callable] = None
    states: Optional[Dict[str, object]] = None
    scale: int = 1
    system_stats: Optional[Mapping[str, object]] = None
    panel_samples: int = 1
    frame_info: Optional[Dict[str, object]] = None
    photo_cache: Optional["PhotoCache"] = None
    scroll_seconds: Optional[float] = None


# Returning False skips the entire layer, including its background, for this frame.
LayerRenderer = Callable[[Image.Image, "Window", dict, RenderContext], Optional[bool]]


@dataclass(frozen=True)
class Module:
    window: "Window"
    fields: Mapping[str, Field]
    render: Optional[LayerRenderer] = None
    alpha_colors: bool = False
    style_fields: Optional[Mapping[str, Mapping[str, Field]]] = None
    editor_color: Optional[Callable[[dict, str], tuple]] = None
    stateful: bool = False
    draws_background: bool = False

    def supports_alpha(self, key):
        return key == "background" or (self.alpha_colors and self.fields[key].is_color)


BACKGROUND = color_field("Background", "#000000")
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
    "color": color_field("Text color", "#b5fbe3"),
}
CALENDAR = {**TEXT, "language": Field("Day and month names", "de", ("de", "en"))}
LOCATION = Field("Latitude, longitude", "48.52, 9.06")
