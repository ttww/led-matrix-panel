"""Loop through the bundled artwork."""

from pathlib import Path

from ..layer_types import BACKGROUND, Field, Module
from ..layout import SIZE, Window
from .photo import draw_photo


ARTWORK = tuple(sorted(
    (Path(__file__).resolve().parents[1] / "artwork" / "matrix-art").glob("[0-9][0-9]-*.png")
))


def art(tile, window, settings, context):
    if ARTWORK:
        index = int(context.elapsed // settings["interval"]) % len(ARTWORK)
        draw_photo(tile, ARTWORK[index], mode="fit", zoom=100)


ART = Module(
    Window("Art", "art", 0, 0, SIZE, SIZE, visible=False),
    {
        "background": BACKGROUND,
        "interval": Field("Time per image", 10, bounds=(1, 120), unit="s"),
    },
    art,
)
