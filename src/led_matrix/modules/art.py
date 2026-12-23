"""Show a slideshow or a single piece of bundled artwork."""

from functools import lru_cache

from ..art_catalog import IMAGES, load_catalog
from ..layer_types import BACKGROUND, Field, Module
from ..layout import SIZE, Window
from ..shuffle import DRAW_BLOCK_SIZE, shuffle_schedule, shuffled_item
from .photo import IMAGE_MODE, draw_photo, prefetch


ARTWORK_DIR = IMAGES
ART_STYLES = {}
THEMES = {}
ARTWORK_INFO = {}
IMAGES_BY_TITLE = {}
FINE_ART = []
# Catalog order preserves both the published slide sequence and random seeds.
for item in load_catalog()["images"]:
    path = ARTWORK_DIR / item["file"]
    style = item.get("style")
    theme = None if style else item["category"]
    if style:
        ART_STYLES.setdefault(style, []).append(path)
        FINE_ART.append(path)
    else:
        THEMES.setdefault(theme, []).append(path)
    ARTWORK_INFO[path] = {"title": item["title"], "style": style, "theme": theme}
    IMAGES_BY_TITLE[item["title"]] = path

ART_STYLES = {key: tuple(paths) for key, paths in ART_STYLES.items()}
THEMES = {key: tuple(paths) for key, paths in THEMES.items()}
FINE_ART = tuple(FINE_ART)
COLLECTIONS = {"All": tuple(ARTWORK_INFO), "Art": FINE_ART, **THEMES, **ART_STYLES}
SLIDESHOW = "Slideshow"
RANDOM = "Random"


def image_title(path):
    return ARTWORK_INFO[path]["title"]


@lru_cache(maxsize=8)
def random_schedule(style, size=None):
    return shuffle_schedule(style, COLLECTIONS[style] if size is None else range(size))


@lru_cache(maxsize=64)
def random_image(style, slot, size=None):
    return shuffled_item(random_schedule(style, size), slot)


def slide_at(style, mode, slot):
    if mode == RANDOM:
        return random_image(style, slot)
    images = COLLECTIONS[style]
    return images[slot % len(images)]


def matching_variant(path, size):
    width, height = size
    if width == height:
        return path
    folder = "wide" if width > height else "portrait"
    variant = path.parent / folder / path.name
    return variant if variant.is_file() else path


def artwork_source(path, size, mode):
    """Crop only the extra scenery on screens narrower than the 16:9 variant."""
    if mode != "auto":
        return path, mode
    variant = matching_variant(path, size)
    width, height = size
    if variant != path and width > height and width * 9 < height * 16:
        return variant, "fill"
    return variant, "fit"


def art(tile, window, settings, context):
    selection = settings["image"]
    mode = settings.get("mode", "auto")
    upcoming = None
    if selection in (SLIDESHOW, RANDOM):
        style = settings["style"]
        if not COLLECTIONS[style]:
            return
        slot = int(context.now.timestamp() // settings["interval"])
        image = slide_at(style, selection, slot)
        if len(COLLECTIONS[style]) > 1:
            upcoming = slide_at(style, selection, slot + 1)
    else:
        image = IMAGES_BY_TITLE[selection]
    original = image
    size = tile.size if tile is not None else (SIZE, SIZE)
    image, fit = artwork_source(image, size, mode)
    options = {"cache": context.photo_cache} if getattr(context, "photo_cache", None) else {}
    if draw_photo(tile, image, fit, 100, context.resample, **options) and getattr(context, "frame_info", None) is not None:
        context.frame_info["gallery"] = ARTWORK_INFO[original].copy()
    if upcoming and tile is not None:
        path, fit = artwork_source(upcoming, size, mode)
        prefetch(path, size, fit, context.resample, **options)


ART = Module(
    Window("Art", "art", 0, 0, SIZE, SIZE, visible=False),
    {
        "image": Field("Image", SLIDESHOW, (SLIDESHOW, RANDOM, *sorted(IMAGES_BY_TITLE))),
        "style": Field("Style", "All", tuple(COLLECTIONS)),
        "mode": Field("Image mode", "auto", (*IMAGE_MODE.choices, "auto")),
        "background": BACKGROUND,
        "interval": Field("Time per image", 10, bounds=(1, 120), unit="s"),
    },
    art,
)
