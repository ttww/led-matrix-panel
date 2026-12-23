"""Scrolling text and multilingual sayings."""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from math import ceil, lcm

from PIL import Image

from ..image_cache import ImageCache
from ..layer_types import paint_mask, FRAME_RATE, TEXT, Field, Module, color_field, paint_background, rgba_color
from ..layout import Window
from ..overlay_effects import draw_overlay
from ..shuffle import shuffle_schedule, shuffled_item
from ..typography import downsample, font, font_path, text_draw
from .sayings import lines_for
from .text_rendering import draw_text as draw_uncached

CUSTOM = "Custom text"
WISE = "Wise sayings"
MOTION = Field("Short text", "Scroll", ("Scroll", "Center"))
LANGUAGE_FIELD = Field("Languages", ["de"])
PLAYS = Field("Plays per saying", 1, bounds=(1, 10), unit="×")
PAUSE = Field("Pause between sayings", 0, bounds=(0, 600), unit="s")
BACKGROUND_FADE = Field("Background fade", 1, bounds=(0, 5), unit="s")
SPEED = FRAME_RATE  # One physical pixel per panel tick.
_masks = ImageCache(8 * 1024 * 1024)
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ticker")


@lru_cache(maxsize=4096)
def rendered_width(line, size, path, samples):
    face = font(size * samples, path)
    return ceil(face.getlength(line) / samples)


@lru_cache(maxsize=8)
def saying_schedule(count):
    return shuffle_schedule(WISE, range(count), complete_rounds=True)


@lru_cache(maxsize=64)
def saying_index(slot, count):
    return shuffled_item(saying_schedule(count), slot)


def line_for_slot(lines, slot):
    index = saying_index(slot, len(lines))
    variants = lines[index]
    # Stagger the languages within a round and rotate each saying on its next draw.
    return variants[(index + slot // len(lines)) % len(variants)]


def line_at(lines, slot, distance, width, size, path, samples, plays, pause):
    """Advance the queue after the last pass and its pause, in panel ticks."""
    def span(line):
        return width + rendered_width(line, size, path, samples)

    while True:
        if slot % len(lines) == 0 and distance >= len(lines) * (width * plays + pause):
            # A full translation cycle includes each variant equally often.
            rounds = lcm(*{len(group) for group in lines})
            length = sum((span(line) * plays + pause) * (rounds // len(group))
                         for group in lines for line in group)
            cycles, distance = divmod(distance, length)
            slot += int(cycles) * rounds * len(lines)
        line = line_for_slot(lines, slot)
        panel_span = span(line)
        duration = panel_span * plays + pause
        if distance < duration:
            return slot, distance, panel_span
        distance -= duration
        slot += 1


def mask_key(text, size, path, height, settings, context):
    smooth = settings["antialias"] == "Smooth"
    opacity = round(255 * settings["opacity"] / 100)
    return text, size, path, height, context.samples, smooth, opacity, context.resample


def line_mask(key):
    """Rasterize once, leaving room for glyph overhangs and the downsampling filter."""
    mask = _masks.get(key)
    if mask is not None:
        return mask
    text, size, path, height, samples, smooth, opacity, resample = key
    width = rendered_width(text, size, path, samples) + 2 * size
    if width * height * samples**2 > 2_000_000:
        return None
    mask = Image.new("L", (width * samples, height * samples))
    draw = text_draw(mask, smooth)
    draw.text((size * samples, (height // 2) * samples), text,
              font=font(size * samples, path), fill=opacity, anchor="lm")
    mask = downsample(mask, (width, height), resample)
    mask.info["ink"] = mask.getbbox()
    _masks.put(key, mask)
    return mask


def draw_ticker(tile, x, text, size, path, settings, context):
    """Scroll a reusable alpha mask over the live background."""
    mask = line_mask(mask_key(text, size, path, tile.height, settings, context))
    if mask is None:
        # Keep very long messages and large previews bounded by the viewport.
        draw_uncached(tile, (x, tile.height // 2), text, size, path, "lm", settings, context)
        return
    left = x - size
    if settings["style"] == WISE:
        # A fade spans all repeats. Keep the background steady at their boundaries.
        ink = mask.info["ink"]
        if not ink or (not settings["background_fade"] and
                       (left + ink[0] >= tile.width or left + ink[2] <= 0)):
            return False
    if context.scroll_seconds is not None and mask.width > tile.width:
        # Avoid allocating a full-length RGBA strip for every client frame.
        start, end = max(0, -left), min(mask.width, tile.width-left)
        if end <= start:
            return
        mask = mask.crop((start, 0, end, mask.height))
        left += start
    paint_mask(tile, settings["color"], (left, 0), mask)


def background_factor(elapsed, remaining, seconds):
    """Ease the background within the active interval, leaving the full pause clear."""
    if not seconds:
        return 1.0
    duration = min(seconds * SPEED, (elapsed + remaining) / 2)
    fraction = min(1.0, elapsed / duration, remaining / duration)
    return fraction * fraction * (3 - 2 * fraction)


def saying_position(window, settings, context, size, path, tile_width):
    languages = tuple(settings["languages"])
    lines = lines_for(languages)
    panel_path = path
    preset = window.settings.get("font_preset")
    if preset and preset != settings["font_preset"]:
        panel_path = font_path({"font_preset": preset}, context.directory)
    # Native displays interpolate between panel ticks and round only the final pixel.
    tick = round(context.elapsed * SPEED) if context.scroll_seconds is None else context.scroll_seconds * SPEED
    state = None
    lead = min(12, window.width)
    slot, start = 0, -lead
    if context.states is not None:
        state = context.states.get(window.id)
        if not isinstance(state, dict) or state.get("languages") != languages or tick < state["start"]:
            # Start on a round boundary. Reopening the layer picks a fresh round.
            slot = int(context.now.timestamp()) * len(lines)
            state = context.states[window.id] = {
                "languages": languages, "slot": slot, "start": tick - lead, "opened": tick,
            }
        slot, start = state["slot"], state["start"]

    plays = settings["plays"]
    slot, offset, panel_span = line_at(lines, slot, tick - start, window.width,
                                       size // context.scale, panel_path, context.panel_samples,
                                       plays, settings["pause"] * SPEED)
    remaining = panel_span * plays - offset
    if state is not None:
        state.update(slot=slot, start=tick - offset)
    if state is not None and context.scale == 1 and remaining <= 2 * SPEED:
        # Peek at the same queue slot that will be used after the pause.
        upcoming = line_for_slot(lines, slot + 1)
        key = mask_key(upcoming, size, path, window.height, settings, context)
        if state.get("prepared") != key:
            state["prepared"] = key
            _worker.submit(line_mask, key)
    if remaining <= 0:
        return None, 0, 0
    line = line_for_slot(lines, slot)
    width = tile_width
    span = width + rendered_width(line, size, path, context.samples)
    # The first line is already a few pixels on screen when the layer opens.
    elapsed = min(offset, max(0, tick - (state["opened"] if state else 0)))
    fade = background_factor(elapsed, remaining, settings["background_fade"])
    return line, width - round((offset % panel_span) * span / panel_span), fade


def ticker(tile, window, settings, context):
    if hasattr(window, "effects"):
        return draw_overlay(tile, window, settings, context, ticker_text)
    return ticker_text(tile, window, settings, context)


def ticker_text(tile, window, settings, context):
    path = font_path(settings, context.directory)
    size = settings["size"] or min(15 * context.scale, tile.height)
    if getattr(window, "effects", {}).get("fit"):
        lines = window.content.splitlines()[:min(8, tile.height)] or [""]
        row = tile.height // len(lines)
        size = min(size, max(1, int(row * .92)))
        width = max(rendered_width(line, size, path, context.samples) for line in lines)
        if width > tile.width:
            size = max(1, int(size * tile.width / width))
        red, green, blue, alpha = rgba_color(settings["background"])
        paint_background(tile, (red, green, blue), alpha)
        for i, line in enumerate(lines):
            if line:
                draw_uncached(tile, (tile.width // 2, (2*i+1)*tile.height // (2*len(lines))),
                              line, size, path, "mm", settings, context)
        return
    if settings["style"] == WISE:
        # Use the bundled face for accented characters across languages.
        if path is None:
            path = font_path({"font_preset": "Barlow Condensed"}, context.directory)
        text, x, fade = saying_position(window, settings, context, size, path, tile.width)
        if text is None:
            return False
    else:
        if context.states is not None:
            context.states.pop(window.id, None)
        text = window.content
        fade = 1.0
        width = rendered_width(text, size, path, context.samples)
        if settings.get("motion") == "Center" and width <= tile.width:
            x = (tile.width - width) // 2
        else:
            distance = (round(context.elapsed * SPEED) * context.scale if context.scroll_seconds is None
                        else round(context.scroll_seconds * SPEED * context.scale))
            x = tile.width - (distance + tile.width) % (width + tile.width)
    red, green, blue, alpha = rgba_color(settings["background"])
    if context.scroll_seconds is not None and tile.mode == "RGBA" and not hasattr(window, "effects"):
        tile.paste((red, green, blue, round(alpha * fade)), (0, 0, *tile.size))
    else:
        paint_background(tile, (red, green, blue), round(alpha * fade))
    return draw_ticker(tile, x, text, size, path, settings, context)


TICKER = Module(
    Window("news", "ticker", 0, 110, 128, 16, content="Willkommen zu Hause!"),
    {
        "style": Field("Source", CUSTOM, (CUSTOM, WISE)),
        "motion": MOTION,
        "languages": LANGUAGE_FIELD,
        "plays": PLAYS,
        "pause": PAUSE,
        "background_fade": BACKGROUND_FADE,
        **TEXT,
        "color": color_field("Text color", "#ffce71"),
    },
    ticker,
    style_fields={CUSTOM: {"motion": MOTION}, WISE: {"languages": LANGUAGE_FIELD, "plays": PLAYS, "pause": PAUSE,
                         "background_fade": BACKGROUND_FADE}},
    stateful=True,
    draws_background=True,
)
