"""Digital clock layers and styles."""

from functools import lru_cache

from PIL import Image

from .date_layer import calendar, calendar_text
from .digital_styles import GLYPHS, digital_face
from ..layer_types import composite, paint_mask, CALENDAR, Field, Module, color_field, rgba_color
from ..layout import Window
from .text_rendering import draw_label
from ..typography import FONT_LEGACY, downsample, font, font_path, text_draw


CLOCK_PALETTES = {
    "Segment": {"inactive_color": color_field("Inactive segments", "#18100c")},
    "Flip": {
        "upper_color": color_field("Upper flap", "#303c4b"),
        "lower_color": color_field("Lower flap", "#1b242e"),
        "seam_color": color_field("Flap seam", "#080d13"),
    },
}

CLOCK_PADDING = Field("Background padding", 2, bounds=(0, 63), unit="px")
CLOCK_STYLE_FIELDS = {
    "Segment": {**CLOCK_PALETTES["Segment"], "dim": Field("DIM", 0, bounds=(0, 100), unit="%"),
                "padding": CLOCK_PADDING},
    "Flip": {**CLOCK_PALETTES["Flip"], "padding": CLOCK_PADDING},
}


def clock_foreground(settings):
    color = settings["color"]
    if color == "#b5fbe3":
        color = {"Segment": "#ff743a", "Flip": "#f1f5ed"}.get(settings["style"], color)
    return rgba_color(color)


@lru_cache(maxsize=64)
def fitted_clock_text(label, path, size, samples, resample, show_separators):
    width, height_limit = size
    face = font(height_limit * samples, path)
    left, top, right, bottom = face.getbbox(label)
    if left == right or top == bottom:
        return None
    mask = Image.new("L", (right-left, bottom-top))
    draw_label(text_draw(mask, True), (-left, -top), label, face, 255, "la", show_separators)
    height = min(height_limit, max(1, round(mask.height * width / mask.width)))
    mask = mask.resize((width*samples, height*samples), Image.Resampling.BICUBIC)
    return downsample(mask, (width, height), resample)


def clock(tile, window, settings, context):
    style = settings["style"]
    label = calendar_text(context.now, settings["format"], settings["language"])
    if not label:
        return
    show_separators = settings["blink_separators"] == "off" or context.now.microsecond < 500_000
    if style == "Text" or any(char not in GLYPHS for char in label):
        text_settings = {**settings, "show_separators": show_separators}
        *rgb, alpha = rgba_color(settings["color"])
        text_settings["color"] = tuple(rgb)
        text_settings["opacity"] = round(settings["opacity"] * alpha / 255)
        if settings["size"] or "\n" in label:
            calendar(tile, window, text_settings, context)
            return
        path = font_path(settings, context.directory)
        if settings["antialias"] == "Pixel":
            calendar(tile, window, text_settings, context)
            return
        mask = fitted_clock_text(label, path, tile.size, context.samples,
                                 context.resample, show_separators)
        if mask is not None:
            opacity = text_settings["opacity"]
            if opacity != 100:
                mask = mask.point(lambda value: round(value * opacity / 100))
            y = (tile.height - mask.height) // 2
            paint_mask(tile, tuple(rgb), (0, y), mask)
        return
    padding = min(settings["padding"], (min(window.width, window.height) - 1) // 2) * context.scale
    width = tile.width - 2 * padding
    inner_height = tile.height - 2 * padding
    height = min(settings["size"] or inner_height, inner_height)
    palette = tuple(rgba_color(settings[key]) for key in CLOCK_PALETTES[style])
    if style == "Segment":
        red, green, blue, alpha = palette[0]
        palette = ((red, green, blue, round(alpha * (100-settings["dim"]) / 100)),)
    path = font_path(settings, context.directory)
    if style == "Flip" and settings["font_preset"] == FONT_LEGACY and path is None:
        path = font_path({"font_preset": "Barlow Condensed"}, context.directory)
    face = digital_face(label, style, clock_foreground(settings), (width, height), palette,
                        context.samples, settings["antialias"] == "Smooth",
                        path, context.resample, show_separators)
    alpha = face.getchannel("A")
    if settings["opacity"] != 100:
        alpha = alpha.point(lambda value: round(value * settings["opacity"] / 100))
    composite(tile, face, (padding, (tile.height-face.height)//2), alpha)


CLOCK = Module(
    Window("time", "clock", 16, 3, 96, 27),
    {
        "style": Field("Style", "Text", ("Text", "Segment", "Flip")),
        **CALENDAR,
        "format": Field("Time format", "%H:%M"),
        "blink_separators": Field("Blink separators", "on", ("on", "off")),
        **CLOCK_STYLE_FIELDS["Segment"],
        **CLOCK_STYLE_FIELDS["Flip"],
    },
    clock,
    alpha_colors=True,
    style_fields=CLOCK_STYLE_FIELDS,
    editor_color=lambda settings, key: (clock_foreground(settings) if key == "color"
                                        else rgba_color(settings[key])),
)
