"""Scrolling text and bilingual sayings."""

from bisect import bisect_right
from functools import lru_cache
from itertools import accumulate
from math import ceil

from PIL import ImageDraw

from ..layer_types import TEXT, Field, Module, color_field
from ..layout import Window
from ..typography import font, font_path
from .sayings import SAYINGS
from .text_rendering import draw_text

CUSTOM = "Custom text"
WISE = "Wise sayings"
LANGUAGE = Field("Language", "de", ("de", "en"))
SPEED = 24


@lru_cache(maxsize=32)
def saying_track(language, width, size, path):
    """Measure once in panel pixels so previews and the panel change lines together."""
    face = font(size, path)
    lines = tuple(saying.line(language) for saying in SAYINGS)
    ends = tuple(accumulate(width + ceil(face.getlength(line)) for line in lines))
    return lines, ends


@lru_cache(maxsize=256)
def rendered_width(line, size, path, samples):
    # Smooth previews can use a substitute font and supersampling.
    face = font(size * samples, path)
    return ceil(face.getlength(line) / samples)


def saying_position(window, settings, context, size, path):
    language = settings["language"]
    panel_path = path
    preset = window.settings.get("font_preset")
    if preset and preset != settings["font_preset"]:
        panel_path = font_path({"font_preset": preset}, context.directory)
    lines, ends = saying_track(language, window.width, size // context.scale, panel_path)
    elapsed = context.elapsed
    if context.states is not None:
        state = context.states.get(window.id)
        if not isinstance(state, dict) or state.get("language") != language or elapsed < state["start"]:
            state = context.states[window.id] = {"language": language, "start": elapsed}
        elapsed -= state["start"]

    distance = (elapsed * SPEED + min(12, window.width)) % ends[-1]
    index = bisect_right(ends, distance)
    start = ends[index - 1] if index else 0
    progress = (distance - start) / (ends[index] - start)
    line = lines[index]
    width = window.width * context.scale
    span = width + rendered_width(line, size, path, context.samples)
    return line, width - int(progress * span)


def ticker(tile, window, settings, context):
    path = font_path(settings, context.directory)
    size = settings["size"] or min(15 * context.scale, tile.height)
    if settings["style"] == WISE:
        # Pillow's built-in face lacks German umlauts and the sharp S.
        if path is None:
            path = font_path({"font_preset": "Barlow Condensed"}, context.directory)
        text, x = saying_position(window, settings, context, size, path)
    else:
        if context.states is not None:
            context.states.pop(window.id, None)
        text = window.content
        face = font(size, path)
        span = int(ImageDraw.Draw(tile).textlength(text, font=face)) + tile.width
        x = tile.width - int(context.elapsed * SPEED * context.scale + tile.width) % span
    draw_text(tile, (x, tile.height // 2), text, size, path, "lm", settings, context)


TICKER = Module(
    Window("news", "ticker", 0, 110, 128, 16, content="Willkommen zu Hause!"),
    {
        "style": Field("Source", CUSTOM, (CUSTOM, WISE)),
        "language": LANGUAGE,
        **TEXT,
        "color": color_field("Text color", "#ffce71"),
    },
    ticker,
    style_fields={WISE: {"language": LANGUAGE}},
    stateful=True,
)
