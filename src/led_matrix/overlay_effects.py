"""Small pixel icons and compositing effects for runtime text overlays."""

import math

from PIL import Image, ImageDraw

from .layer_types import paint_background, rgba_color

ICONS = {
    "Door": ("01111100", "01000100", "01000100", "01000100", "01010100", "01000100", "01000100", "11111110"),
    "Bell": ("0001000", "0011100", "0100010", "0100010", "0100010", "1000001", "1111111", "0001000"),
    "Thermometer": ("0011100", "0010101", "0010100", "0011101", "0011100", "0111110", "0111110", "0011100"),
    "Heart": ("0110110", "1111111", "1111111", "1111111", "0111110", "0011100", "0001000"),
    "Warning": ("0001000", "0011100", "0010100", "0110110", "0111110", "1110111", "1111111"),
    "Power": ("0001000", "0101010", "1001001", "1001001", "1000001", "0100010", "0011100"),
    "Sun": ("1001001", "0100010", "0011100", "1011101", "0011100", "0100010", "1001001"),
}


def draw_overlay(tile, window, settings, context, draw_text):
    fx = window.effects
    elapsed = max(0, context.now.timestamp() - fx["start"])
    transition = fx["transition"]
    original = tile.copy()
    icon = ICONS.get(fx["icon"])
    scale = context.scale
    unit = max(1, min(window.height - 2, window.width // 3) // 8) * scale
    inset = 0 if not icon else len(icon[0]) * unit + 4 * scale
    if inset >= tile.width:
        inset = 0
    if not inset:
        draw_text(tile, window, settings, context)
    else:
        text = tile.crop((inset, 0, tile.width, tile.height))
        draw_text(text, window, settings, context)
        tile.paste(text, (inset, 0))
        side = original.crop((0, 0, inset, tile.height))
        *rgb, alpha = rgba_color(settings["background"])
        paint_background(side, tuple(rgb), alpha)
        draw = ImageDraw.Draw(side, "RGBA")
        top = (side.height - len(icon) * unit) // 2
        if fx["animation"] == "Bounce":
            top += round(2 * scale * math.sin(elapsed * math.tau))
        color = (*rgba_color(settings["color"])[:3], round(255 * settings["opacity"] / 100))
        for y, row in enumerate(icon):
            for x, bit in enumerate(row):
                if bit == "1":
                    left, up = 2 * scale + x * unit, top + y * unit
                    draw.rectangle((left, up, left + unit - 1, up + unit - 1), fill=color)
        tile.paste(side, (0, 0))
    amount = 1.0
    if fx["animation"] == "Pulse":
        amount = .75 + .25 * math.cos(elapsed * math.tau / 1.6)
    if transition != "None":
        progress = min(1, elapsed / .35)
        if fx["end"] is not None:
            progress = min(progress, max(0, (fx["end"] - context.now.timestamp()) / .35))
        progress = progress * progress * (3 - 2 * progress)
        if transition == "Slide":
            shifted = original.copy()
            shifted.paste(tile, (0, round(tile.height * (1 - progress))))
            tile.paste(shifted)
        else:
            amount *= progress
    if amount < 1:
        tile.paste(Image.blend(original, tile, amount))
