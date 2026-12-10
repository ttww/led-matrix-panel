"""Current weather and forecast display layers."""

from functools import lru_cache

from PIL import Image, ImageDraw

from ..layer_types import Field, LOCATION, Module, TEXT
from ..layout import Window
from .text_rendering import draw_text
from ..typography import downsample, font, font_path
from ..weather import coordinates


def weather(tile, window, settings, context):
    reading = context.weather_at(coordinates(settings["location"])) if context.weather_at is not None else None
    temperature, code = reading if reading is not None else (None, None)
    label = "--°C" if temperature is None else f"{temperature:.0f}°C"
    condition_tile(tile, label, code, settings, context)


def forecast(tile, window, settings, context):
    reading = context.forecast_at(coordinates(settings["location"])) if context.forecast_at is not None else None
    if reading:
        offset = ("today", "tomorrow", "day after tomorrow").index(settings["day"])
        day, low, high, code = reading[offset]
        label = f"{day:%d.%m.} {low:.0f}/{high:.0f}°C"
    else:
        label, code = "--/--°C", None
    condition_tile(tile, label, code, settings, context)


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
        icon = weather_icon(side, context.samples, code, context.resample)
        tile.paste(icon, (0, (tile.height-side)//2), icon)
    path = font_path(settings, context.directory)
    size = settings["size"] or max(1, min(tile.height, (tile.width-side)//3))
    if not settings["size"]:
        while size > 1 and font(size, path).getlength(label) > tile.width-side:
            size -= 1
    draw_text(tile, ((tile.width+side)//2, tile.height//2), label,
              size, path, "mm", settings, context)


WEATHER = Module(
    Window("weather", "weather", 64, 34, 60, 20),
    {**TEXT, "location": LOCATION},
    weather,
)


FORECAST = Module(
    Window("forecast", "forecast", 4, 56, 120, 22, visible=False),
    {
        **TEXT,
        "location": LOCATION,
        "day": Field("Forecast day", "tomorrow", ("today", "tomorrow", "day after tomorrow")),
    },
    forecast,
)
