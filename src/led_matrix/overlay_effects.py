"""Small pixel icons and compositing effects for runtime text overlays."""

import math

from PIL import Image, ImageDraw

from .layer_types import composite, paint_background, rgba_color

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
    pixels = fx.get("pixels")
    scale = context.scale
    color = (*rgba_color(settings["color"])[:3], round(255 * settings["opacity"] / 100))
    size = min(window.height - 2, window.width // 3, 32)
    unit = max(1, size // 8) * scale
    if pixels:
        width = height = max(1, size) * scale
    elif icon:
        width, height = len(icon[0]) * unit, len(icon) * unit
    else:
        width = 0
    inset = width + 4 * scale if width else 0
    if inset >= tile.width:
        inset = 0
    meter = fx.get("meter")
    strip = {"Battery": 8, "Bar": 4, "Trend": 10}.get(meter, 0) * scale
    if strip >= tile.height or tile.width - inset < 12 * scale:
        strip = 0
    if not inset and not strip:
        draw_text(tile, window, settings, context)
    else:
        text = tile.crop((inset, 0, tile.width, tile.height - strip))
        draw_text(text, window, settings, context)
        *rgb, alpha = rgba_color(settings["background"])
        paint_background(tile, tuple(rgb), alpha)
        tile.paste(text, (inset, 0))
        details = Image.new("RGBA", tile.size) if tile.mode == "RGBA" else tile
        draw = ImageDraw.Draw(details, "RGBA")
        if inset:
            top = (tile.height - height) // 2
            if fx["animation"] == "Bounce":
                top += round(2 * scale * math.sin(elapsed * math.tau))
            if pixels:
                offset = (int(elapsed * 4) % (len(pixels) // 2048)) * 2048
                image = Image.frombytes("RGBA", (16, 16), bytes.fromhex(pixels[offset:offset + 2048]))
                image = image.resize((width, height), Image.Resampling.NEAREST)
                mask = image.getchannel("A").point(lambda v: v * color[3] // 255)
                composite(tile, image, (2 * scale, top), mask)
            else:
                for y, row in enumerate(icon):
                    for x, bit in enumerate(row):
                        if bit == "1":
                            left, up = 2 * scale + x * unit, top + y * unit
                            draw.rectangle((left, up, left + unit - 1, up + unit - 1), fill=color)
        if strip:
            x, y = inset + scale, tile.height - strip + scale
            right, bottom = tile.width - scale, tile.height - scale
            if meter == "Battery":
                right -= 2 * scale
                draw.rectangle((x, y, right - 1, bottom - 1), outline=color, width=scale)
                draw.rectangle((right, y + 2 * scale, right + 2 * scale - 1, bottom - 2 * scale - 1), fill=color)
                x, y, right, bottom = x + 2 * scale, y + 2 * scale, right - 2 * scale, bottom - 2 * scale
            if meter == "Trend":
                values = fx["trend"]
                step = (right - x - 1) / max(1, len(values) - 1)
                points = [(right - 1 - round(i * step), bottom - 1 - round(v * (bottom - y - 1)))
                          for i, v in enumerate(reversed(values))]
                draw.line(points, fill=color, width=scale)
                end_x, end_y = points[0]
                draw.rectangle((end_x - scale, end_y - scale, end_x, end_y), fill=color)
            else:
                fill = round((right - x) * fx["level"])
                draw.rectangle((x, y, right - 1, bottom - 1), fill=(*color[:3], color[3] // 4))
                if fill:
                    draw.rectangle((x, y, x + fill - 1, bottom - 1), fill=color)
        if details is not tile:
            tile.alpha_composite(details)
    amount = 1.0
    if fx["animation"] == "Blink" and elapsed % 1 >= .6:
        amount = 0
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
        if tile.mode == "RGBA":
            tile.putalpha(tile.getchannel("A").point(lambda value: round(value * amount)))
        else:
            tile.paste(Image.blend(original, tile, amount))
