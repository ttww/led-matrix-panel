"""Shared text rasterization for clocks, calendars, and text layers."""

from PIL import Image

from ..layer_types import paint_mask
from ..typography import downsample, font, text_draw


def draw_label(draw, xy, text, face, fill, anchor, show_separators):
    draw.text(xy, text, font=face, anchor=anchor, fill=fill)
    if show_separators or ":" not in text:
        return

    # Clear the separator glyphs in the mask while keeping every glyph's advance.
    lines = text.split("\n")
    x, y = xy
    step = face.getbbox("A", mode=draw.fontmode)[3] + 4
    if anchor == "mm":
        width = max(face.getlength(line, mode=draw.fontmode) for line in lines)
        x -= int(width / 2)
        y -= (len(lines) - 1) * step / 2
    left, top, right, bottom = face.getbbox(":", mode=draw.fontmode, anchor="l" + anchor[1])
    advance = face.getlength(":", mode=draw.fontmode)
    for line in lines:
        for index, char in enumerate(line):
            if char == ":":
                offset = face.getlength(line[:index+1], mode=draw.fontmode) - advance
                colon_x = round(x + offset)
                if right > left and bottom > top:
                    draw.rectangle((colon_x+left, round(y)+top, colon_x+right-1, round(y)+bottom-1), fill=0)
        y += step


def draw_text(tile, xy, text, size, path, anchor, settings, context):
    samples = context.samples
    mask = Image.new("L", (tile.width*samples, tile.height*samples))
    draw = text_draw(mask, settings["antialias"] == "Smooth")
    draw_label(draw, tuple(coord*samples for coord in xy), text, font(size*samples, path),
               round(255 * settings["opacity"] / 100), anchor,
               settings.get("show_separators", True))
    paint_mask(tile, settings["color"], (0, 0), downsample(mask, tile.size, context.resample))
