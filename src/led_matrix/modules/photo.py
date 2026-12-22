"""Photo layer with fit and fill modes."""

from PIL import Image, ImageDraw, ImageOps

from ..layer_types import BACKGROUND, Field, Module
from ..layout import Window
from ..photo_cache import PhotoCache
from ..typography import font


def landscape():
    image = Image.new("RGBA", (120, 71), "#193659")
    draw = ImageDraw.Draw(image)
    draw.ellipse((82, 9, 99, 25), fill="#ffc16b")
    draw.polygon([(0,71), (0,51), (38,19), (88,71)], fill="#458187")
    draw.polygon([(0,71), (79,31), (120,62), (120,71)], fill="#234e53")
    return image


IMAGE_MODE = Field("Image mode", "fit", ("fit", "fill", "stretch"))


def resize_photo(path, size, mode, zoom, resample):
    if path:
        with Image.open(path) as source:
            # Keep opaque masters in RGB until after resizing. This avoids
            # multiple full-size copies and alpha conversions on the Pi.
            ImageOps.exif_transpose(source, in_place=True)
            image = source if source.mode == "RGB" and "transparency" not in source.info else source.convert("RGBA")
            return fit_image(image, size, mode, zoom, resample).convert("RGBA")
    return fit_image(landscape(), size, mode, zoom, resample)


def fit_image(image, size, mode, zoom, resample):
    w, h = (max(1, round(n * zoom / 100)) for n in size)
    if mode == "stretch":
        return image.resize((w, h), resample)
    if mode == "fill":
        method = resample if w < image.width and h < image.height else Image.Resampling.BICUBIC
        return ImageOps.fit(image, (w, h), method=method)
    ratio = min(w / image.width, h / image.height)
    return image.resize((max(1, round(image.width * ratio)), max(1, round(image.height * ratio))),
                        resample if ratio < 1 else Image.Resampling.LANCZOS)


pictures = PhotoCache(resize_photo)


def prefetch(path, size, mode, resample, zoom=100, *, cache=None):
    (cache or pictures).prefetch(path, size, mode, zoom, resample)


def draw_photo(tile, path, mode, zoom, resample, *, cache=None):
    try:
        picture = (cache or pictures).get(path, tile.size, mode, zoom, resample)
        tile.paste(picture, ((tile.width - picture.width) // 2,
                             (tile.height - picture.height) // 2), picture.getchannel("A"))
        return True
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        ImageDraw.Draw(tile).text((1, 1), "Photo unavailable", fill="orange", font=font(10))
        return False


def photo(tile, window, settings, context):
    path = context.directory / window.content if window.content else None
    draw_photo(tile, path, settings["mode"], settings["zoom"], context.resample,
               cache=getattr(context, "photo_cache", None))


PHOTO = Module(
    Window("picture", "photo", 4, 33, 120, 71),
    {
        "background": BACKGROUND,
        "mode": IMAGE_MODE,
        "zoom": Field("Zoom", 100, bounds=(10, 400), unit="%"),
    },
    photo,
)
