"""Photo layer with fit and fill modes."""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageOps

from ..layer_types import BACKGROUND, Field, Module
from ..layout import Window
from ..typography import font


def landscape():
    image = Image.new("RGBA", (120, 71), "#193659")
    draw = ImageDraw.Draw(image)
    draw.ellipse((82, 9, 99, 25), fill="#ffc16b")
    draw.polygon([(0,71), (0,51), (38,19), (88,71)], fill="#458187")
    draw.polygon([(0,71), (79,31), (120,62), (120,71)], fill="#234e53")
    return image


@lru_cache(maxsize=12)
def fitted_photo(path, modified, size, mode, zoom, resample):
    if path:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
    else:
        image = landscape()
    w, h = (max(1, round(n * zoom / 100)) for n in size)
    if mode == "fill":
        method = resample if w < image.width and h < image.height else Image.Resampling.BICUBIC
        return ImageOps.fit(image, (w, h), method=method)
    ratio = min(w / image.width, h / image.height)
    return image.resize((max(1, round(image.width * ratio)), max(1, round(image.height * ratio))),
                        resample if ratio < 1 else Image.Resampling.LANCZOS)


def draw_photo(tile, path, mode, zoom, resample):
    try:
        picture = fitted_photo(path, path.stat().st_mtime_ns if path else None, tile.size, mode, zoom, resample)
        tile.paste(picture, ((tile.width - picture.width) // 2,
                             (tile.height - picture.height) // 2), picture.getchannel("A"))
    except (OSError, ValueError):
        ImageDraw.Draw(tile).text((1, 1), "Photo unavailable", fill="orange", font=font(10))


def photo(tile, window, settings, context):
    path = context.directory / window.content if window.content else None
    draw_photo(tile, path, settings["mode"], settings["zoom"], context.resample)


PHOTO = Module(
    Window("picture", "photo", 4, 33, 120, 71),
    {
        "background": BACKGROUND,
        "mode": Field("Image mode", "fit", ("fit", "fill")),
        "zoom": Field("Zoom", 100, bounds=(10, 400), unit="%"),
    },
    photo,
)
