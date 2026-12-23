"""Current weather and forecast display layers."""

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from ..layer_types import composite, Field, LOCATION, Module, TEXT, color_field
from ..layout import Window
from .text_rendering import draw_text
from ..typography import FONT_LEGACY, downsample, font, font_path
from ..weather import coordinates


FORECAST_START = ("today", "tomorrow", "day after tomorrow")
WEEKDAYS = {
    "en": ("MO", "TU", "WE", "TH", "FR", "SA", "SU"),
    "de": ("MO", "DI", "MI", "DO", "FR", "SA", "SO"),
}
WEEKDAY_FIELD = Field("Weekday labels", "de", tuple(WEEKDAYS))
TEMPERATURE_COLORS = {
    "high_color": color_field("High temperature", "#ffd889"),
    "low_color": color_field("Low temperature", "#7cceff"),
}
OUTLOOK_COLORS = {**TEMPERATURE_COLORS, "divider_color": color_field("Divider", "#34465b")}


def weather(tile, window, settings, context):
    location = coordinates(settings["location"])
    reading = context.weather_at(location) if context.weather_at is not None else None
    temperature, code = reading if reading is not None else (None, None)
    if settings["style"] == "Dashboard":
        today = context.forecast_at(location) if context.forecast_at is not None else None
        dashboard(tile, temperature, code, today[0] if today else None, settings, context)
        return
    label = "--°C" if temperature is None else f"{temperature:.0f}°C"
    condition_tile(tile, label, code, settings, context)


def forecast(tile, window, settings, context):
    reading = context.forecast_at(coordinates(settings["location"])) if context.forecast_at is not None else None
    offset = FORECAST_START.index(settings["day"])
    if settings["style"] == "Four days":
        outlook(tile, reading[offset:offset+4] if reading else (), settings, context)
        return
    if reading and offset < len(reading):
        day, low, high, code = reading[offset]
        label = f"{day:%d.%m.} {low:.0f}/{high:.0f}°C"
    else:
        label, code = "--/--°C", None
    condition_tile(tile, label, code, settings, context)


def dashboard_font(settings, context):
    if settings["font_preset"] == FONT_LEGACY and not settings["font"]:
        preset = "Barlow Condensed" if smooth_preview(settings, context) else "Silkscreen"
        settings = {**settings, "font_preset": preset}
    return font_path(settings, context.directory)


@lru_cache(maxsize=512)
def fitted_label(text, width, height, max_size, samples, path):
    while max_size > 0:
        face = font(max_size * samples, path)
        x0, y0, x1, y1 = face.getbbox(text, anchor="mm")
        if x1 - x0 <= width * samples and y1 - y0 <= height * samples:
            return max_size, (width / 2 - (x0 + x1) / (2 * samples),
                              height / 2 - (y0 + y1) / (2 * samples))
        max_size -= 1
    return 0, (0, 0)


def fit_label(tile, box, text, settings, context, path, color=None):
    width, height = box[2] - box[0], box[3] - box[1]
    if min(width, height) < 1:
        return
    if smooth_preview(settings, context):
        padding = min(height // 8, 2 * context.scale)
        box = (box[0], box[1] + padding, box[2], box[3] - padding)
        height -= 2 * padding
    size, center = fitted_label(text, width, height, min(settings["size"] or 128 * context.scale, height * 2),
                                context.samples, path)
    if size == 0:
        return
    region = tile.crop(box)
    palette = settings if color is None else {**settings, "color": color}
    draw_text(region, center, text, size, path, "mm", palette, context)
    tile.paste(region, box[:2])


def degrees(value):
    return "--" if value is None else f"{value:.0f}°"


def smooth_preview(settings, context):
    return context.scale > 1 and settings["antialias"] == "Smooth"


def paste_icon(tile, code, box, settings, context, face=False):
    left, top, right, bottom = box
    side = min(right - left, bottom - top)
    if code is None or side < 1:
        return
    renderer = smooth_weather_icon if smooth_preview(settings, context) else pixel_weather_icon
    icon = renderer(code, side, face)
    composite(tile, icon, ((left + right - side) // 2, (top + bottom - side) // 2))


def dashboard(tile, temperature, code, today, settings, context):
    width, height = tile.size
    split = width * 45 // 100
    middle = (split + width) // 2
    band = height * 67 // 100
    _, low, high, _ = today if today else (None, None, None, None)
    path = dashboard_font(settings, context)
    paste_icon(tile, code, (1, 0, split, height - 1), settings, context, face=True)
    fit_label(tile, (split, 1, width - 1, band), degrees(temperature), settings, context, path)
    fit_label(tile, (split, band, middle, height - 2), degrees(high), settings, context,
              path, settings["high_color"])
    fit_label(tile, (middle, band, width, height - 2), degrees(low), settings, context,
              path, settings["low_color"])


def outlook(tile, readings, settings, context):
    width, height = tile.size
    icon_top, icon_bottom = height * 23 // 100, height * 62 // 100
    low_top = height * 81 // 100
    path = dashboard_font(settings, context)
    draw = ImageDraw.Draw(tile)
    for column in range(4):
        x0, x1 = width * column // 4, width * (column + 1) // 4
        if x1 <= x0:
            continue
        day, low, high, code = readings[column] if column < len(readings) else (None, None, None, None)
        caption = WEEKDAYS[settings["language"]][day.weekday()] if day else "--"
        if column and x1 - x0 > 4:
            draw.line((x0, icon_top, x0, height - 1), fill=settings["divider_color"])
            x0 += 1
        inset = 2 if x1 - x0 > 8 else 0
        fit_label(tile, (x0+inset, 0, x1-inset, icon_top), caption, settings, context, path)
        paste_icon(tile, code, (x0, icon_top, x1, icon_bottom), settings, context)
        fit_label(tile, (x0, icon_bottom, x1, low_top), degrees(high),
                  settings, context, path, settings["high_color"])
        fit_label(tile, (x0, low_top, x1, height), degrees(low),
                  settings, context, path, settings["low_color"])


@lru_cache(maxsize=32)
def smooth_weather_icon(code, side, face):
    """Draw curves at the requested size with subpixel edge coverage."""
    size = side * (4 if side <= 256 else 2)
    icon = Image.new("RGBA", (size, size))
    pen = ImageDraw.Draw(icon)
    scale = size / 100

    def xy(*values):
        return tuple(round(v * scale) for v in values)

    def disc(x, y, radius, color):
        pen.ellipse(xy(x-radius, y-radius, x+radius, y+radius), fill=color)

    def stroke(x, y, end_x, end_y, width, color):
        pen.line(xy(x, y, end_x, end_y), fill=color, width=max(1, round(width * scale)))
        disc(x, y, width/2, color)
        disc(end_x, end_y, width/2, color)

    if code in (0, 1, 2):
        x, y, radius = (50, 50, 27) if code == 0 else (34, 34, 18)
        for ray in range(12):
            angle = ray * math.pi / 6
            dx, dy = math.cos(angle) * radius, math.sin(angle) * radius
            stroke(x+1.25*dx, y+1.25*dy, x+1.58*dx, y+1.58*dy, 4, "#ffc247")
        disc(x, y, radius, "#ffad30")
        disc(x, y-2, radius-2, "#ffda61")
        if face and code == 0:
            for eye in (40, 60):
                stroke(eye, 43, eye, 47, 4, "#593825")
            pen.arc(xy(38, 42, 62, 63), 18, 162, fill="#593825", width=max(1, round(3*scale)))
    if code != 0:
        offset = 8 if code < 45 else 0
        for shift, color in ((5, "#a9c8e3"), (0, "#eef7ff")):
            baseline = 66 + shift + offset
            for x, radius in ((28, 17), (51, 24), (73, 16)):
                disc(x, baseline-radius, radius, color)
            pen.rectangle(xy(28, baseline-18, 73, baseline), fill=color)
        if code in (45, 48):
            for y in (80, 90):
                stroke(22, y, 78, y, 4, "#acbfd4")
        elif code >= 95:
            pen.polygon([xy(x, y) for x, y in ((48, 57), (65, 57), (53, 73),
                         (65, 73), (38, 97), (46, 79), (35, 79))], fill="#ffc638")
        elif code in (71, 73, 75, 77, 85, 86):
            for x in (28, 50, 72):
                for angle in (0, math.pi/3, -math.pi/3):
                    dx, dy = 7*math.cos(angle), 7*math.sin(angle)
                    stroke(x-dx, 84-dy, x+dx, 84+dy, 2.8, "#d5f3ff")
        elif code >= 51:
            for x, y in ((31, 78), (52, 81), (73, 78)):
                stroke(x, y, x-6, y+11, 5, "#54bdff")
    return icon.resize((side, side), Image.Resampling.LANCZOS)


@lru_cache(maxsize=128)
def pixel_weather_icon(code, side, face):
    icon = Image.new("RGBA", (24, 24))
    draw = ImageDraw.Draw(icon)
    if code in (0, 1, 2):
        x, y = (12, 12) if code == 0 else (8, 8)
        gold, light = "#ffb43d", "#ffe473"
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            draw.line((x+dx*8, y+dy*8, x+dx*10, y+dy*10), fill=gold, width=2)
        for dx, dy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            draw.line((x+dx*6, y+dy*6, x+dx*8, y+dy*8), fill=light, width=1)
        draw.polygon(((x-3, y-6), (x+3, y-6), (x+6, y-3), (x+6, y+3),
                      (x+3, y+6), (x-3, y+6), (x-6, y+3), (x-6, y-3)), fill=gold)
        draw.rectangle((x-4, y-3, x+3, y+3), fill=light)
        if code == 0 and face:
            for eye in (x-3, x+2):
                draw.line((eye, y-2, eye, y-1), fill="#5a3826")
            draw.line(((x-2, y+1), (x-1, y+3), (x+1, y+3), (x+2, y+1)), fill="#5a3826")
    if code != 0:
        draw.polygon(((3, 15), (3, 12), (6, 9), (8, 9), (8, 7), (11, 5),
                      (15, 5), (18, 8), (18, 9), (20, 9), (22, 12), (22, 15),
                      (20, 17), (5, 17)), fill="#c6d9eb")
        draw.polygon(((6, 12), (9, 10), (10, 7), (15, 7), (17, 10), (19, 10),
                      (21, 12), (21, 14), (6, 14)), fill="#eff7ff")
        if code in (45, 48):
            for yy in (19, 22):
                draw.line((5, yy, 20, yy), fill="#9baec3", width=1)
        elif code >= 95:
            draw.polygon(((12, 15), (16, 15), (13, 19), (15, 19), (9, 23), (11, 18),
                          (9, 18)), fill="#ffd86e")
        elif code in (71, 73, 75, 77, 85, 86):
            for x in (7, 12, 17):
                draw.rectangle((x, 20, x+1, 21), fill="#eff7ff")
        elif code >= 51:
            for x, y in ((7, 19), (12, 20), (17, 19)):
                draw.line((x, y, x-1, y+2), fill="#65c8ff", width=2)
    return icon.resize((side, side), Image.Resampling.NEAREST)


@lru_cache(maxsize=32)
def weather_icon(side, samples, code, resample):
    size = side * samples
    icon = Image.new("RGBA", (size, size))
    pen = ImageDraw.Draw(icon)
    scale = size / 16

    def coords(*values):
        return tuple(round(value * scale) for value in values)

    line_width = max(1, round(scale))
    if code in (0, 1, 2):
        pen.ellipse(coords(2, 1, 11, 10), fill="#ffce55")
    if code != 0:
        pen.ellipse(coords(5, 4, 12, 11), fill="#cedce8")
        pen.rounded_rectangle(coords(1, 7, 15, 11), radius=round(2*scale), fill="#cedce8")
        if code in (45, 48):
            pen.line(coords(2, 14, 13, 14), fill="#b3bcc0", width=line_width)
        elif code >= 95:
            pen.polygon([coords(8, 9), coords(12, 9), coords(7, 15), coords(8, 12), coords(5, 12)],
                        fill="#ffd74d")
        elif code in (71, 73, 75, 77, 85, 86):
            for x in (4, 8, 12):
                pen.rectangle(coords(x, 14, x+1, 15), fill="white")
        elif code >= 51:
            for x in (4, 8, 12):
                pen.line(coords(x, 12, x-1, 14), fill="#5bbafa", width=line_width)
    return downsample(icon, (side, side), resample)


def condition_tile(tile, label, code, settings, context):
    side = min(tile.height, tile.width // 3)
    if side and code is not None:
        if smooth_preview(settings, context):
            icon = smooth_weather_icon(code, side, False)
        else:
            icon = weather_icon(side, context.samples, code, context.resample)
        composite(tile, icon, (0, (tile.height-side)//2))
    path = font_path(settings, context.directory)
    size = settings["size"] or max(1, min(tile.height, (tile.width-side)//3))
    if not settings["size"]:
        while size > 1 and font(size, path).getlength(label) > tile.width-side:
            size -= 1
    draw_text(tile, ((tile.width+side)//2, tile.height//2), label,
              size, path, "mm", settings, context)


WEATHER = Module(
    Window("weather", "weather", 64, 34, 60, 20),
    {"style": Field("Style", "Compact", ("Compact", "Dashboard")),
     **TEXT, "location": LOCATION, **TEMPERATURE_COLORS},
    weather,
    style_fields={"Dashboard": TEMPERATURE_COLORS},
)


FORECAST = Module(
    Window("forecast", "forecast", 4, 56, 120, 22, visible=False),
    {
        "style": Field("Style", "Single day", ("Single day", "Four days")),
        **TEXT,
        "location": LOCATION,
        "day": Field("Start day", "tomorrow", FORECAST_START),
        "language": WEEKDAY_FIELD,
        **OUTLOOK_COLORS,
    },
    forecast,
    style_fields={"Four days": {"language": WEEKDAY_FIELD, **OUTLOOK_COLORS}},
)
