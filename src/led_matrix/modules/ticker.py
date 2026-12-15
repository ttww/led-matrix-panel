"""Scrolling text layer."""

from PIL import ImageDraw

from ..layer_types import TEXT, Module, color_field
from ..layout import Window
from .text_rendering import draw_text
from ..typography import font, font_path


def ticker(tile, window, settings, context):
    path = font_path(settings, context.directory)
    size = settings["size"] or min(15 * context.scale, tile.height)
    face = font(size, path)
    draw = ImageDraw.Draw(tile)
    span = int(draw.textlength(window.content, font=face)) + tile.width
    x = tile.width - int(context.elapsed * 24 * context.scale + tile.width) % span
    draw_text(tile, (x, tile.height // 2), window.content, size, path, "lm", settings, context)


TICKER = Module(
    Window("news", "ticker", 0, 110, 128, 16, content="Willkommen zu Hause!"),
    {**TEXT, "color": color_field("Text color", "#ffce71")},
    ticker,
)
