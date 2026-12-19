"""Photo layer with fit and fill modes."""

from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from PIL import Image, ImageDraw, ImageOps

from ..image_cache import ImageCache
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


IMAGE_MODE = Field("Image mode", "fit", ("fit", "fill", "stretch"))
pictures = ImageCache(32 * 1024 * 1024)
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="art")
_busy = Lock()


def fitted_photo(path, modified, size, mode, zoom, resample):
    key = path, modified, size, mode, zoom, resample
    picture = pictures.get(key)
    if picture is None:
        picture = resize_photo(path, size, mode, zoom, resample)
        pictures.put(key, picture)
    return picture


def prefetch(path, size, mode, resample, zoom=100):
    # Drop speculative requests while busy instead of queuing stale slides.
    try:
        modified = path.stat().st_mtime_ns
    except OSError:
        return
    if pictures.get((path, modified, size, mode, zoom, resample)) is not None:
        return
    if not _busy.acquire(blocking=False):
        return

    def prepare():
        try:
            fitted_photo(path, modified, size, mode, zoom, resample)
        except (OSError, ValueError):
            pass  # The foreground renderer handles missing images.
        finally:
            _busy.release()

    _worker.submit(prepare)


def resize_photo(path, size, mode, zoom, resample):
    if path:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
    else:
        image = landscape()
    w, h = (max(1, round(n * zoom / 100)) for n in size)
    if mode == "stretch":
        return image.resize((w, h), resample)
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
        return True
    except (OSError, ValueError):
        ImageDraw.Draw(tile).text((1, 1), "Photo unavailable", fill="orange", font=font(10))
        return False


def photo(tile, window, settings, context):
    path = context.directory / window.content if window.content else None
    draw_photo(tile, path, settings["mode"], settings["zoom"], context.resample)


PHOTO = Module(
    Window("picture", "photo", 4, 33, 120, 71),
    {
        "background": BACKGROUND,
        "mode": IMAGE_MODE,
        "zoom": Field("Zoom", 100, bounds=(10, 400), unit="%"),
    },
    photo,
)
