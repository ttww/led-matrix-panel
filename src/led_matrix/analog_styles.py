"""Styled analog dials drawn on a square canvas."""

import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .settings import rgba_color

SCALE = 6
CENTER = 64


def analog_colors(settings):
    style = settings["style"]
    base = settings["color"]
    ocean = style == "Ocean"
    styled = style != "Classic"
    default_color = base == "#ffffff"
    light = ("#e4f6fd" if ocean else "#ffe9bd") if default_color and styled else base
    accent = "#5bf4da" if ocean else "#ffb758"
    seconds = settings["seconds"] == "on"
    defaults = {
        "color": ("#0c2532" if ocean else "#c89453") if default_color and styled else base,
        "hour_color": ("#57efcf" if ocean else "#ffb954") if styled else base,
        "minute_color": light,
        "second_color": "#ff6141" if styled else "#ff594d",
        "hour_mark_color": (light if ocean else accent) if styled else base,
        "face_color": "#04111d" if ocean else "#100d0b",
        "minute_mark_color": "#54839c" if ocean else "#ad824c",
        "accent_mark_color": accent,
        "numeral_color": light,
        "hub_color": "#ff6141" if seconds else light,
        "hub_pin_color": "#06101a" if ocean else "#100d0b",
    }
    return {key: rgba_color(default if key == "color" or settings[key] == "auto" else settings[key])
            for key, default in defaults.items()}


def paint(image, operation):
    layer = Image.new("RGBA", image.size)
    operation(ImageDraw.Draw(layer))
    image.alpha_composite(layer)


def point(turn, radius, offset=0):
    angle = math.tau * turn
    x = CENTER + radius * math.sin(angle) + offset * math.cos(angle)
    y = CENTER - radius * math.cos(angle) + offset * math.sin(angle)
    return round(x * SCALE), round(y * SCALE)


STYLED_PARTS = ("color", "face_color", "hour_mark_color", "minute_mark_color",
                "accent_mark_color", "numeral_color", "hour_color", "minute_color",
                "second_color", "hub_color", "hub_pin_color")


def dot(draw, xy, radius, color):
    x, y = xy
    r = round(radius * SCALE)
    draw.ellipse((x-r, y-r, x+r-1, y+r-1), fill=color)


def radial_line(draw, turn, start, end, width, color):
    draw.line((point(turn, start), point(turn, end)), fill=color, width=round(width * SCALE))


@lru_cache(maxsize=8)
def dial(style, rim, face, hour_mark, minute_mark, accent, numeral):
    image = Image.new("RGBA", (128 * SCALE, 128 * SCALE))
    draw = ImageDraw.Draw(image)
    ocean = style == "Ocean"
    dot(draw, point(0, 0), 62 if ocean else 61.7, face)
    radius = 63 * SCALE
    center = CENTER * SCALE
    draw.ellipse((center-radius, center-radius, center+radius-1, center+radius-1),
                 outline=rim, width=round((1 if ocean else 1.3)*SCALE))
    marks = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(marks)
    for tick in range(60):
        turn = tick / 60
        if tick % 5 == 0:
            width = (3.8 if tick % 15 == 0 else 2.8) if ocean else 2.4
            tick_color = hour_mark if tick % 15 else accent
            radial_line(draw, turn, 53 if ocean else 54, 61 if ocean else 60, width, tick_color)
        elif ocean:
            dot(draw, point(turn, 59), .95, minute_mark)
        else:
            radial_line(draw, turn, 57, 59.5, 1.05, minute_mark)

    face_font = ImageFont.load_default(size=(15 if ocean else 13) * SCALE)
    for number in ((3, 6, 9, 12) if ocean else range(1, 13)):
        label = str(number)
        x, y = point(number / 12, 42 if ocean else 43)
        left, top, right, bottom = face_font.getbbox(label)
        draw.text((x - (left+right)/2, y - (top+bottom)/2), label,
                  font=face_font, fill=numeral, stroke_width=2, stroke_fill=numeral)
    image.alpha_composite(marks)
    return image


def hand(draw, turn, length, width, color):
    profile = [(-4, 0), (0, -width/2), (length-4, -width*.4), (length, 0),
               (length-4, width*.4), (0, width/2)]
    draw.polygon([point(turn, radius, offset) for radius, offset in profile], fill=color)


@lru_cache(maxsize=24)
def styled_clock(size, style, palette, seconds, hour, minute, second):
    rim, face, hour_mark, minute_mark, accent, numeral, hour_ink, minute_ink, second_ink, hub, pin = palette
    image = dial(style, rim, face, hour_mark, minute_mark, accent, numeral).copy()
    minute_position = minute + second / 60
    paint(image, lambda draw: hand(draw, (hour + minute_position/60)/12, 30, 6.6, hour_ink))
    paint(image, lambda draw: hand(draw, minute_position/60, 50 if style == "Ocean" else 35, 4, minute_ink))
    if seconds:
        def seconds_hand(draw):
            radial_line(draw, second/60, -14, 55, 1.65, second_ink)
            dot(draw, point(second/60, -12), 2.3, second_ink)

        paint(image, seconds_hand)
    paint(image, lambda draw: dot(draw, point(0, 0), 4.2, hub))
    paint(image, lambda draw: dot(draw, point(0, 0), 1.9, pin))
    return image.resize((size, size), Image.Resampling.LANCZOS)
