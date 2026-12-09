"""Styled analog dials drawn on a square canvas."""

import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

SCALE = 6
CENTER = 64
SECOND_COLOR = "#ff6141"


def point(turn, radius, offset=0):
    angle = math.tau * turn
    x = CENTER + radius * math.sin(angle) + offset * math.cos(angle)
    y = CENTER - radius * math.cos(angle) + offset * math.sin(angle)
    return round(x * SCALE), round(y * SCALE)


def dot(draw, xy, radius, color):
    x, y = xy
    r = round(radius * SCALE)
    draw.ellipse((x-r, y-r, x+r-1, y+r-1), fill=color)


def radial_line(draw, turn, start, end, width, color):
    draw.line((point(turn, start), point(turn, end)), fill=color, width=round(width * SCALE))


@lru_cache(maxsize=8)
def dial(style, color):
    image = Image.new("RGBA", (128 * SCALE, 128 * SCALE))
    draw = ImageDraw.Draw(image)
    ocean = style == "Ocean"
    rim, face = ("#0c2532", "#04111d") if ocean else ("#c89453", "#100d0b")
    accent = "#5bf4da" if ocean else "#ffb758"
    dot(draw, point(0, 0), 63, rim)
    dot(draw, point(0, 0), 62 if ocean else 61.7, face)
    for tick in range(60):
        turn = tick / 60
        if tick % 5 == 0:
            width = (3.8 if tick % 15 == 0 else 2.8) if ocean else 2.4
            tick_color = color if ocean and tick % 15 else accent
            radial_line(draw, turn, 53 if ocean else 54, 61 if ocean else 60, width, tick_color)
        elif ocean:
            dot(draw, point(turn, 59), .95, "#54839c")
        else:
            radial_line(draw, turn, 57, 59.5, 1.05, "#ad824c")

    face_font = ImageFont.load_default(size=(15 if ocean else 13) * SCALE)
    for number in ((3, 6, 9, 12) if ocean else range(1, 13)):
        label = str(number)
        x, y = point(number / 12, 42 if ocean else 43)
        left, top, right, bottom = face_font.getbbox(label)
        draw.text((x - (left+right)/2, y - (top+bottom)/2), label,
                  font=face_font, fill=color, stroke_width=2, stroke_fill=color)
    return image


def hand(draw, turn, length, width, color):
    profile = [(-4, 0), (0, -width/2), (length-4, -width*.4), (length, 0),
               (length-4, width*.4), (0, width/2)]
    draw.polygon([point(turn, radius, offset) for radius, offset in profile], fill=color)


@lru_cache(maxsize=24)
def styled_clock(size, style, color, seconds, hour, minute, second):
    image = dial(style, color).copy()
    draw = ImageDraw.Draw(image)
    ocean = style == "Ocean"
    minute_position = minute + second / 60
    hand(draw, (hour + minute_position/60)/12, 30, 6.6, "#57efcf" if ocean else "#ffb954")
    hand(draw, minute_position/60, 50 if ocean else 35, 4, color)
    if seconds:
        radial_line(draw, second/60, -14, 55, 1.65, SECOND_COLOR)
        dot(draw, point(second/60, -12), 2.3, SECOND_COLOR)
    dot(draw, point(0, 0), 4.2, SECOND_COLOR if seconds else color)
    dot(draw, point(0, 0), 1.9, "#06101a" if ocean else "#100d0b")
    return image.resize((size, size), Image.Resampling.LANCZOS)
