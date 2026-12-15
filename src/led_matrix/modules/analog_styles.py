"""Styled analog dials drawn on a square canvas."""

import math
from functools import lru_cache

from PIL import Image, ImageDraw

from ..layer_types import ANTIALIAS, BACKGROUND, FONT_FIELDS, Field, Module, color_field, rgba_color
from ..layout import Window
from ..typography import downsample, font, font_path, text_draw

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
        "face_color": ("#04111d" if ocean else "#100d0b") if styled else "transparent",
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


def point(scale, turn, radius, offset=0):
    angle = math.tau * turn
    x = CENTER + radius * math.sin(angle) + offset * math.cos(angle)
    y = CENTER - radius * math.cos(angle) + offset * math.sin(angle)
    return round(x * scale), round(y * scale)


STYLED_PARTS = ("color", "face_color", "hour_mark_color", "minute_mark_color",
                "accent_mark_color", "numeral_color", "hour_color", "minute_color",
                "second_color", "hub_color", "hub_pin_color")


def dot(draw, scale, xy, radius, color):
    x, y = xy
    r = max(1, round(radius * scale))
    draw.ellipse((x-r, y-r, x+r-1, y+r-1), fill=color)


def radial_line(draw, scale, turn, start, end, width, color):
    draw.line((point(scale, turn, start), point(scale, turn, end)), fill=color,
              width=max(1, round(width * scale)))


@lru_cache(maxsize=8)
def dial(size, style, rim, face, hour_mark, minute_mark, accent, numeral, smooth, path):
    scale = size / 128
    image = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(image)
    ocean = style == "Ocean"
    dot(draw, scale, point(scale, 0, 0), 62 if ocean else 61.7, face)
    radius = max(1, round(63 * scale))
    center = round(CENTER * scale)
    draw.ellipse((center-radius, center-radius, center+radius-1, center+radius-1),
                 outline=rim, width=max(1, round((1 if ocean else 1.3)*scale)))
    marks = Image.new("RGBA", image.size)
    draw = text_draw(marks, smooth)
    for tick in range(60):
        turn = tick / 60
        if tick % 5 == 0:
            width = (3.8 if tick % 15 == 0 else 2.8) if ocean else 2.4
            tick_color = hour_mark if tick % 15 else accent
            radial_line(draw, scale, turn, 53 if ocean else 54, 61 if ocean else 60, width, tick_color)
        elif ocean:
            dot(draw, scale, point(scale, turn, 59), .95, minute_mark)
        else:
            radial_line(draw, scale, turn, 57, 59.5, 1.05, minute_mark)

    face_font = font(max(1, round((15 if ocean else 13) * scale)), path)
    for number in ((3, 6, 9, 12) if ocean else range(1, 13)):
        label = str(number)
        x, y = point(scale, number / 12, 42 if ocean else 43)
        left, top, right, bottom = face_font.getbbox(label)
        draw.text((x - (left+right)/2, y - (top+bottom)/2), label,
                  font=face_font, fill=numeral, stroke_width=round(scale/3), stroke_fill=numeral)
    image.alpha_composite(marks)
    return image


def hand(draw, scale, turn, length, width, color):
    profile = [(-4, 0), (0, -width/2), (length-4, -width*.4), (length, 0),
               (length-4, width*.4), (0, width/2)]
    draw.polygon([point(scale, turn, radius, offset) for radius, offset in profile], fill=color)


@lru_cache(maxsize=24)
def styled_clock(size, style, palette, seconds, hour, minute, second, samples, smooth, path, resample):
    rim, face, hour_mark, minute_mark, accent, numeral, hour_ink, minute_ink, second_ink, hub, pin = palette
    scale = size * samples / 128
    image = dial(size*samples, style, rim, face, hour_mark, minute_mark, accent, numeral, smooth, path).copy()
    minute_position = minute + second / 60
    paint(image, lambda draw: hand(draw, scale, (hour + minute_position/60)/12, 30, 6.6, hour_ink))
    paint(image, lambda draw: hand(draw, scale, minute_position/60, 50 if style == "Ocean" else 35, 4, minute_ink))
    if seconds:
        def seconds_hand(draw):
            radial_line(draw, scale, second/60, -14, 55, 1.65, second_ink)
            dot(draw, scale, point(scale, second/60, -12), 2.3, second_ink)

        paint(image, seconds_hand)
    paint(image, lambda draw: dot(draw, scale, point(scale, 0, 0), 4.2, hub))
    paint(image, lambda draw: dot(draw, scale, point(scale, 0, 0), 1.9, pin))
    return downsample(image, (size, size), resample)


ANALOG_HANDS = {
    "face_color": color_field("Dial face", "auto"),
    "hour_color": color_field("Hour hand", "auto"),
    "minute_color": color_field("Minute hand", "auto"),
    "second_color": color_field("Seconds hand color", "auto"),
    "hour_mark_color": color_field("Hour marks", "auto"),
}
ANALOG_DIAL = {
    "minute_mark_color": color_field("Minute marks", "auto"),
    "accent_mark_color": color_field("Accent marks", "auto"),
    "numeral_color": color_field("Numerals", "auto"),
    "hub_color": color_field("Center cap", "auto"),
    "hub_pin_color": color_field("Center pin", "auto"),
}


def analog(tile, window, settings, context):
    now = context.now
    colors = analog_colors(settings)
    samples = context.samples
    if settings["style"] != "Classic":
        size = min(tile.size)
        palette = tuple(colors[key] for key in STYLED_PARTS)
        face = styled_clock(size, settings["style"], palette, settings["seconds"] == "on",
                            now.hour % 12, now.minute, now.second, samples,
                            settings["antialias"] == "Smooth", font_path(settings, context.directory), context.resample)
        tile.paste(face, ((tile.width-size)//2, (tile.height-size)//2), face)
        return
    image = Image.new("RGBA", (tile.width*samples, tile.height*samples))
    stroke = samples * context.scale
    cx, cy = (image.width-1)/2, (image.height-1)/2
    radius = min(cx, cy)

    def point(turn, length):
        angle = math.tau * turn
        return (round(cx + radius * length * math.sin(angle)),
                round(cy - radius * length * math.cos(angle)))

    paint(image, lambda draw: draw.ellipse(
        (cx-radius, cy-radius, cx+radius, cy+radius), fill=colors["face_color"], outline=colors["color"], width=stroke
    ))

    def marks(draw):
        for hour in range(12):
            draw.line([point(hour/12, 0.83), point(hour/12, 1)], fill=colors["hour_mark_color"], width=stroke)

    paint(image, marks)
    minute = now.minute + now.second/60
    paint(image, lambda draw: draw.line([(cx, cy), point((now.hour + minute/60)/12, 0.53)],
                                        fill=colors["hour_color"], width=2*stroke))
    paint(image, lambda draw: draw.line([(cx, cy), point(minute/60, 0.80)],
                                        fill=colors["minute_color"], width=stroke))
    if settings["seconds"] == "on":
        paint(image, lambda draw: draw.line([(cx, cy), point(now.second/60, 0.88)],
                                            fill=colors["second_color"], width=stroke))
    image = downsample(image, tile.size, context.resample)
    tile.paste(image, (0, 0), image)


ANALOG = Module(
    Window("analog", "analog", 4, 32, 54, 54, visible=False),
    {
        "style": Field("Style", "Classic", ("Classic", "Ocean", "Amber")),
        "background": BACKGROUND,
        "color": color_field("Dial rim / base color", "#ffffff"),
        "seconds": Field("Seconds hand", "on", ("on", "off")),
        "antialias": ANTIALIAS,
        **FONT_FIELDS,
        **ANALOG_HANDS,
        **ANALOG_DIAL,
    },
    analog,
    alpha_colors=True,
    style_fields={"Ocean": ANALOG_DIAL, "Amber": ANALOG_DIAL},
    editor_color=lambda settings, key: (analog_colors(settings)[key] if key != "background"
                                        else rgba_color(settings[key])),
)
