"""Compose module images in logical pixels, independently of the output device."""

import math
import re
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .analog_styles import styled_clock
from .digital_styles import GLYPHS, digital_face
from .display import output_frame
from .layout import SIZE
from .settings import settings_for
from .weather import coordinates


@lru_cache(maxsize=64)
def font(size, path=None):
    if path:
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


NAMES = {
    "de": ("Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag",
           "Mo Di Mi Do Fr Sa So",
           "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
           "Jan Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez"),
    "en": ("Monday Tuesday Wednesday Thursday Friday Saturday Sunday",
           "Mon Tue Wed Thu Fri Sat Sun",
           "January February March April May June July August September October November December",
           "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec"),
}


def calendar_text(now, pattern, language):
    days, short_days, months, short_months = NAMES[language]
    names = {"%A": days.split()[now.weekday()], "%a": short_days.split()[now.weekday()],
             "%B": months.split()[now.month-1], "%b": short_months.split()[now.month-1]}
    def expand(match):
        token = match.group()
        if token in names:
            return names[token]
        return now.strftime(token)
    return re.sub(r"%[%aAbBdHmMSYyIp]", expand, pattern)


def draw_text(tile, xy, text, face, anchor, settings):
    mask = Image.new("L", tile.size)
    ImageDraw.Draw(mask).text(xy, text, font=face, anchor=anchor,
                              fill=round(255 * settings["opacity"] / 100))
    tile.paste(settings["color"], (0, 0, *tile.size), mask)


def calendar(tile, window, now, elapsed, directory, settings):
    label = calendar_text(now, settings["format"], settings["language"])
    path = directory / settings["font"] if settings["font"] else None
    size = settings["size"] or tile.height
    face = font(size, path)
    if not settings["size"]:
        while size > 1 and face.getlength(label) > tile.width:
            size -= 1
            face = font(size, path)
    draw_text(tile, (tile.width // 2, tile.height // 2), label, face, "mm", settings)


def clock(tile, window, now, elapsed, directory, settings):
    style = settings["style"]
    if style == "Text":
        calendar(tile, window, now, elapsed, directory, settings)
        return
    label = calendar_text(now, settings["format"], settings["language"])
    if not label or any(char not in GLYPHS for char in label):
        calendar(tile, window, now, elapsed, directory, settings)
        return
    color = settings["color"]
    if color == "#b5fbe3":
        color = "#ff743a" if style == "Segment" else "#f1f5ed"
    height = min(settings["size"] or tile.height, tile.height)
    face = digital_face(label, style, color, (tile.width, height))
    alpha = face.getchannel("A")
    if settings["opacity"] != 100:
        alpha = alpha.point(lambda value: round(value * settings["opacity"] / 100))
    tile.paste(face, ((tile.width-face.width)//2, (tile.height-face.height)//2), alpha)


def ticker(tile, window, now, elapsed, directory, settings):
    path = directory / settings["font"] if settings["font"] else None
    face = font(settings["size"] or min(15, tile.height), path)
    draw = ImageDraw.Draw(tile)
    span = int(draw.textlength(window.content, font=face)) + tile.width
    x = tile.width - int(elapsed * 24 + tile.width) % span
    draw_text(tile, (x, tile.height // 2), window.content, face, "lm", settings)


def landscape():
    image = Image.new("RGBA", (120, 71), "#193659")
    draw = ImageDraw.Draw(image)
    draw.ellipse((82, 9, 99, 25), fill="#ffc16b")
    draw.polygon([(0,71), (0,51), (38,19), (88,71)], fill="#458187")
    draw.polygon([(0,71), (79,31), (120,62), (120,71)], fill="#234e53")
    return image


@lru_cache(maxsize=12)
def fitted_photo(path, modified, size, mode, zoom):
    if path:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
    else:
        image = landscape()
    w, h = (max(1, round(n * zoom / 100)) for n in size)
    if mode == "fill":
        return ImageOps.fit(image, (w, h))
    ratio = min(w / image.width, h / image.height)
    return image.resize((max(1, round(image.width * ratio)), max(1, round(image.height * ratio))),
                        Image.Resampling.LANCZOS)


def photo(tile, window, now, elapsed, directory, settings):
    path = directory / window.content if window.content else None
    try:
        picture = fitted_photo(path, path.stat().st_mtime_ns if path else None, tile.size,
                               settings["mode"], settings["zoom"])
        tile.paste(picture, ((tile.width - picture.width) // 2,
                             (tile.height - picture.height) // 2), picture.getchannel("A"))
    except (OSError, ValueError):
        ImageDraw.Draw(tile).text((1, 1), "Photo unavailable", fill="orange", font=font(10))


def weather(tile, window, now, elapsed, directory, settings, reading=None):
    temperature, code = reading if reading is not None else (None, None)
    label = "--°C" if temperature is None else f"{temperature:.0f}°C"
    condition_tile(tile, label, code, directory, settings)


def forecast(tile, window, now, elapsed, directory, settings, reading=None):
    if reading:
        offset = ("today", "tomorrow", "day after tomorrow").index(settings["day"])
        day, low, high, code = reading[offset]
        label = f"{day:%d.%m.} {low:.0f}/{high:.0f}°C"
    else:
        label, code = "--/--°C", None
    condition_tile(tile, label, code, directory, settings)


def condition_tile(tile, label, code, directory, settings):
    icon = Image.new("RGBA", (16, 16))
    pen = ImageDraw.Draw(icon)
    if code in (0, 1, 2):
        pen.ellipse((2, 1, 11, 10), fill="#ffce55")
    if code is not None and code != 0:
        pen.ellipse((5, 4, 12, 11), fill="#cedce8")
        pen.rounded_rectangle((1, 7, 15, 11), radius=2, fill="#cedce8")
        if code in (45, 48):
            pen.line((2, 14, 13, 14), fill="#b3bcc0")
        elif code >= 95:
            pen.polygon([(8, 9), (12, 9), (7, 15), (8, 12), (5, 12)], fill="#ffd74d")
        elif code in (71, 73, 75, 77, 85, 86):
            for x in (4, 8, 12):
                pen.point((x, 14), fill="white")
        elif code >= 51:
            for x in (4, 8, 12):
                pen.line((x, 12, x-1, 14), fill="#5bbafa")
    side = min(tile.height, tile.width // 3)
    if side and code is not None:
        icon = icon.resize((side, side), Image.Resampling.NEAREST)
        tile.paste(icon, (0, (tile.height-side)//2), icon)
    path = directory / settings["font"] if settings["font"] else None
    size = settings["size"] or max(1, min(tile.height, (tile.width-side)//3))
    if not settings["size"]:
        while size > 1 and font(size, path).getlength(label) > tile.width-side:
            size -= 1
    draw_text(tile, ((tile.width+side)//2, tile.height//2), label,
              font(size, path), "mm", settings)


def analog(tile, window, now, elapsed, directory, settings):
    if settings["style"] != "Classic":
        size = min(tile.size)
        color = settings["color"]
        if color == "#ffffff":
            color = "#e4f6fd" if settings["style"] == "Ocean" else "#ffe9bd"
        face = styled_clock(size, settings["style"], color, settings["seconds"] == "on",
                            now.hour % 12, now.minute, now.second)
        tile.paste(face, ((tile.width-size)//2, (tile.height-size)//2), face)
        return
    draw = ImageDraw.Draw(tile)
    cx, cy = (tile.width-1)/2, (tile.height-1)/2
    radius = min(cx, cy)
    color = settings["color"]

    def point(turn, length):
        angle = math.tau * turn
        return (round(cx + radius * length * math.sin(angle)),
                round(cy - radius * length * math.cos(angle)))

    draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline=color)
    for hour in range(12):
        draw.line([point(hour/12, 0.83), point(hour/12, 1)], fill=color)
    minute = now.minute + now.second/60
    draw.line([(cx, cy), point((now.hour + minute/60)/12, 0.53)], fill=color, width=2)
    draw.line([(cx, cy), point(minute/60, 0.80)], fill=color)
    if settings["seconds"] == "on":
        draw.line([(cx, cy), point(now.second/60, 0.88)], fill="#ff594d")


MODULES = {"analog": analog, "forecast": forecast, "display": output_frame, "weather": weather, "clock": clock, "date": calendar, "photo": photo, "ticker": ticker}


def render(layout, now, elapsed, directory, weather_at=None, forecast_at=None):
    frame = Image.new("RGB", (SIZE, SIZE))
    display = None
    for window in layout.windows:
        if window.visible:
            settings = settings_for(window.module, window.settings)
            if window.module == "display":
                display = settings
                continue
            size = (window.width, window.height)
            if settings["background"] == "transparent":
                tile = frame.crop((window.x, window.y, window.x + size[0], window.y + size[1]))
            else:
                tile = Image.new("RGB", size, settings["background"])
            args = (tile, window, now, elapsed, directory, settings)
            if window.module == "weather" and weather_at is not None:
                weather(*args, reading=weather_at(coordinates(settings["location"])))
            elif window.module == "forecast" and forecast_at is not None:
                forecast(*args, reading=forecast_at(coordinates(settings["location"])))
            else:
                MODULES[window.module](*args)
            frame.paste(tile, (window.x, window.y))
    return output_frame(frame, now, directory, display) if display else frame
