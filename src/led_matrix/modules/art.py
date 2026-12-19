"""Show a slideshow or a single piece of bundled artwork."""

from functools import lru_cache
from pathlib import Path
from random import Random

from ..layer_types import BACKGROUND, Field, Module
from ..layout import SIZE, Window
from .photo import IMAGE_MODE, draw_photo, prefetch


ARTWORK_DIR = Path(__file__).resolve().parents[1] / "artwork"
ORIGINAL_ARTWORK = tuple(sorted((ARTWORK_DIR / "matrix-art").glob("[0-9][0-9]-*.png")))
ORIGINAL_STYLES = {
    "Waterhouse": ("01", "02", "03", "04"),
    "Japan": ("05", "06", "07", "08"),
    "Art Deco": ("09",),
    "Bauhaus": ("10",),
    "Fauvism": ("11",),
    "Cubism": ("12",),
    "Impressionism": ("13",),
    "Dutch Still Life": ("14",),
    "Art Nouveau": ("15",),
    "Romanticism": ("16",),
    "M.C. Escher": (),
    "Dali": (),
    "Van Gogh": (),
    "Klimt": (),
    "Hundertwasser": (),
    "Magritte": (),
    "Hokusai": (),
    "Pop Art": (),
    "Op Art": (),
    "Expressionism": (),
    "Pointillism": (),
}


def collection(directory):
    return tuple(sorted((ARTWORK_DIR / directory).glob("*.png")))


NEW_ARTWORK = {
    style: collection("styles/" + style.lower().replace(".", "").replace(" ", "-"))
    for style in ORIGINAL_STYLES
}
ART_STYLES = {
    style: tuple(image for image in ORIGINAL_ARTWORK if image.name[:2] in numbers)
    + NEW_ARTWORK[style]
    for style, numbers in ORIGINAL_STYLES.items()
}
FINE_ART = ORIGINAL_ARTWORK + tuple(image for images in NEW_ARTWORK.values() for image in images)
THEMES = {
    name: collection(name.lower().replace(" & ", "-and-").replace(" ", "-"))
    for name in (
        "Fantasy", "Space", "Wildlife", "Ocean", "Travel", "Neon City", "Stained Glass", "Science",
        "Bioluminescence", "Fire & Ice", "Blacklight", "Fractal Art", "Kaleidoscope",
        "Silhouettes", "Macro", "Weather Extremes", "Retro Pixel Art", "Paper Cut", "National Landmarks",
    )
}
COLLECTIONS = {
    "All": FINE_ART + tuple(image for images in THEMES.values() for image in images),
    "Art": FINE_ART,
    **THEMES,
    **ART_STYLES,
}
SLIDESHOW = "Slideshow"
RANDOM = "Random"
DRAW_BLOCK_SIZE = 65_536


def image_title(path):
    prefix, _, title = path.stem.partition("-")
    return (title if prefix.isdecimal() else path.stem).replace("-", " ").title()


IMAGES_BY_TITLE = {image_title(path): path for path in COLLECTIONS["All"]}


@lru_cache(maxsize=8)
def random_schedule(style, size=None):
    """Record a long sequence of queue draws and its effect on the queue order."""
    rng = Random(style)
    images = list(COLLECTIONS[style] if size is None else range(size))
    rng.shuffle(images)
    window = min(10, max(1, len(images) // 2))
    queue = list(range(len(images)))
    draws = []
    for _ in range(DRAW_BLOCK_SIZE):
        chosen = queue.pop(rng.randrange(window))
        draws.append(chosen)
        queue.append(chosen)
    return tuple(images), tuple(draws), tuple(queue)


@lru_cache(maxsize=64)
def random_image(style, slot, size=None):
    images, draws, permutation = random_schedule(style, size)
    block, offset = divmod(slot, len(draws))
    # Repeat the draw positions, carrying the queue forward across blocks.
    # Follow just this position's cycle to skip directly to any Unix time slot.
    index = draws[offset]
    cycle = [index]
    while permutation[cycle[-1]] != index:
        cycle.append(permutation[cycle[-1]])
    return images[cycle[block % len(cycle)]]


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


def art(tile, window, settings, context):
    selection = settings["image"]
    mode = settings.get("mode", "fit")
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
    if mode == "auto":
        image = matching_variant(image, tile.size)
        if upcoming:
            upcoming = matching_variant(upcoming, tile.size)
        mode = "fit"
    draw_photo(tile, image, mode, 100, context.resample)
    if upcoming and tile is not None:
        prefetch(upcoming, tile.size, mode, context.resample)


ART = Module(
    Window("Art", "art", 0, 0, SIZE, SIZE, visible=False),
    {
        "image": Field("Image", SLIDESHOW, (SLIDESHOW, RANDOM, *sorted(IMAGES_BY_TITLE))),
        "style": Field("Style", "All", tuple(COLLECTIONS)),
        "mode": Field("Image mode", "fit", (*IMAGE_MODE.choices, "auto")),
        "background": BACKGROUND,
        "interval": Field("Time per image", 10, bounds=(1, 120), unit="s"),
    },
    art,
)
