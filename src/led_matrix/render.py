"""Compose module images in logical pixels, independently of the output device."""

import math
import re
from functools import lru_cache

from PIL import Image, ImageDraw, ImageOps

from .analog_styles import STYLED_PARTS, analog_colors, paint, styled_clock
from .digital_styles import GLYPHS, digital_face
from .display import output_frame
from .eyes import eyes
from .layout import SIZE
from .life import life
from .settings import CLOCK_PALETTES, rgba_color, settings_for
from .tesseract import tesseract
from .typography import DOWNSCALE_FILTERS, downsample, font, font_path, text_draw
from .weather import coordinates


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


def draw_text(tile, xy, text, size, path, anchor, settings):
    samples = settings["render_scale"]
    mask = Image.new("L", (tile.width*samples, tile.height*samples))
    draw = text_draw(mask, settings["antialias"] == "Smooth")
    draw_label(draw, tuple(coord*samples for coord in xy), text, font(size*samples, path),
               round(255 * settings["opacity"] / 100), anchor,
               settings.get("show_separators", True))
    tile.paste(settings["color"], (0, 0, *tile.size), downsample(mask, tile.size, settings["resample"]))


def calendar(tile, window, now, elapsed, directory, settings):
    label = calendar_text(now, settings["format"], settings["language"])
    path = font_path(settings, directory)
    size = settings["size"] or tile.height
    face = font(size, path)
    if not settings["size"]:
        while size > 1 and face.getlength(label) > tile.width:
            size -= 1
            face = font(size, path)
    draw_text(tile, (tile.width // 2, tile.height // 2), label, size, path, "mm", settings)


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


def clock(tile, window, now, elapsed, directory, settings):
    style = settings["style"]
    label = calendar_text(now, settings["format"], settings["language"])
    if not label:
        return
    show_separators = settings["blink_separators"] == "off" or now.microsecond < 500_000
    if style == "Text" or any(char not in GLYPHS for char in label):
        text_settings = {**settings, "show_separators": show_separators}
        *rgb, alpha = rgba_color(settings["color"])
        text_settings["color"] = tuple(rgb)
        text_settings["opacity"] = round(settings["opacity"] * alpha / 255)
        if settings["size"] or "\n" in label:
            calendar(tile, window, now, elapsed, directory, text_settings)
            return
        path = font_path(settings, directory)
        if settings["antialias"] == "Pixel":
            calendar(tile, window, now, elapsed, directory, text_settings)
            return
        mask = fitted_clock_text(label, path, tile.size, settings["render_scale"],
                                 settings["resample"], show_separators)
        if mask is not None:
            opacity = text_settings["opacity"]
            if opacity != 100:
                mask = mask.point(lambda value: round(value * opacity / 100))
            y = (tile.height - mask.height) // 2
            tile.paste(tuple(rgb), (0, y, tile.width, y+mask.height), mask)
        return
    height = min(settings["size"] or tile.height, tile.height)
    palette = tuple(rgba_color(settings[key]) for key in CLOCK_PALETTES[style])
    if style == "Segment":
        red, green, blue, alpha = palette[0]
        palette = ((red, green, blue, round(alpha * (100-settings["dim"]) / 100)),)
    face = digital_face(label, style, clock_foreground(settings), (tile.width, height), palette,
                        settings["render_scale"], settings["antialias"] == "Smooth",
                        font_path(settings, directory), settings["resample"], show_separators)
    alpha = face.getchannel("A")
    if settings["opacity"] != 100:
        alpha = alpha.point(lambda value: round(value * settings["opacity"] / 100))
    tile.paste(face, (0, (tile.height-face.height)//2), alpha)


def ticker(tile, window, now, elapsed, directory, settings):
    path = font_path(settings, directory)
    size = settings["size"] or min(15, tile.height)
    face = font(size, path)
    draw = ImageDraw.Draw(tile)
    span = int(draw.textlength(window.content, font=face)) + tile.width
    x = tile.width - int(elapsed * 24 + tile.width) % span
    draw_text(tile, (x, tile.height // 2), window.content, size, path, "lm", settings)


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


def condition_tile(tile, label, code, directory, settings):
    side = min(tile.height, tile.width // 3)
    if side and code is not None:
        icon = weather_icon(side, settings["render_scale"], code, settings["resample"])
        tile.paste(icon, (0, (tile.height-side)//2), icon)
    path = font_path(settings, directory)
    size = settings["size"] or max(1, min(tile.height, (tile.width-side)//3))
    if not settings["size"]:
        while size > 1 and font(size, path).getlength(label) > tile.width-side:
            size -= 1
    draw_text(tile, ((tile.width+side)//2, tile.height//2), label,
              size, path, "mm", settings)


def analog(tile, window, now, elapsed, directory, settings):
    colors = analog_colors(settings)
    samples = settings["render_scale"]
    if settings["style"] != "Classic":
        size = min(tile.size)
        palette = tuple(colors[key] for key in STYLED_PARTS)
        face = styled_clock(size, settings["style"], palette, settings["seconds"] == "on",
                            now.hour % 12, now.minute, now.second, samples,
                            settings["antialias"] == "Smooth", font_path(settings, directory), settings["resample"])
        tile.paste(face, ((tile.width-size)//2, (tile.height-size)//2), face)
        return
    image = Image.new("RGBA", (tile.width*samples, tile.height*samples))
    cx, cy = (image.width-1)/2, (image.height-1)/2
    radius = min(cx, cy)

    def point(turn, length):
        angle = math.tau * turn
        return (round(cx + radius * length * math.sin(angle)),
                round(cy - radius * length * math.cos(angle)))

    paint(image, lambda draw: draw.ellipse(
        (cx-radius, cy-radius, cx+radius, cy+radius), fill=colors["face_color"], outline=colors["color"], width=samples
    ))

    def marks(draw):
        for hour in range(12):
            draw.line([point(hour/12, 0.83), point(hour/12, 1)], fill=colors["hour_mark_color"], width=samples)

    paint(image, marks)
    minute = now.minute + now.second/60
    paint(image, lambda draw: draw.line([(cx, cy), point((now.hour + minute/60)/12, 0.53)],
                                        fill=colors["hour_color"], width=2*samples))
    paint(image, lambda draw: draw.line([(cx, cy), point(minute/60, 0.80)],
                                        fill=colors["minute_color"], width=samples))
    if settings["seconds"] == "on":
        paint(image, lambda draw: draw.line([(cx, cy), point(now.second/60, 0.88)],
                                            fill=colors["second_color"], width=samples))
    image = downsample(image, tile.size, settings["resample"])
    tile.paste(image, (0, 0), image)


MODULES = {"eyes": eyes, "tesseract": tesseract, "life": life, "analog": analog, "forecast": forecast, "display": output_frame, "weather": weather, "clock": clock, "date": calendar, "photo": photo, "ticker": ticker}


def render(layout, now, elapsed, directory, weather_at=None, forecast_at=None, *, life_states=None):
    frame = Image.new("RGB", (SIZE, SIZE))
    display = next((settings_for("display", window.settings)
                    for window in reversed(layout.windows)
                    if window.visible and window.module == "display"), None)
    resample = DOWNSCALE_FILTERS[display["downscale_filter"] if display else "BOX"]
    if life_states:
        ids = {w.id for w in layout.windows if w.module == "life"}
        for removed in life_states.keys() - ids:
            del life_states[removed]
    if display and display["pattern"] != "layout":
        return output_frame(frame, now, directory, display)
    for window in layout.windows:
        if window.visible and window.module != "display":
            settings = settings_for(window.module, window.settings)
            if "antialias" in settings:
                settings["resample"] = resample
                resolution = int(display["render_resolution"]) if display else 512
                settings["render_scale"] = resolution // SIZE if settings["antialias"] == "Smooth" else 1
            size = (window.width, window.height)
            red, green, blue, alpha = rgba_color(settings["background"])
            if alpha == 255:
                tile = Image.new("RGB", size, (red, green, blue))
            else:
                tile = frame.crop((window.x, window.y, window.x + size[0], window.y + size[1]))
                if alpha:
                    tile.paste((red, green, blue), (0, 0, *size), Image.new("L", size, alpha))
            args = (tile, window, now, elapsed, directory, settings)
            if window.module == "weather" and weather_at is not None:
                weather(*args, reading=weather_at(coordinates(settings["location"])))
            elif window.module == "forecast" and forecast_at is not None:
                forecast(*args, reading=forecast_at(coordinates(settings["location"])))
            elif window.module == "life":
                life(*args, states=life_states)
            else:
                MODULES[window.module](*args)
            frame.paste(tile, (window.x, window.y))
    return output_frame(frame, now, directory, display) if display else frame
