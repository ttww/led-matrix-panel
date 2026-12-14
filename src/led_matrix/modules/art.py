"""Show a slideshow or a single piece of bundled artwork."""

from pathlib import Path

from ..layer_types import BACKGROUND, Field, Module
from ..layout import SIZE, Window
from .photo import draw_photo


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
    name: collection(name.lower().replace(" ", "-"))
    for name in ("Fantasy", "Space", "Wildlife", "Ocean", "Travel", "Neon City", "Stained Glass")
}
COLLECTIONS = {
    "All": FINE_ART + tuple(image for images in THEMES.values() for image in images),
    "Art": FINE_ART,
    **THEMES,
    **ART_STYLES,
}
SLIDESHOW = "Slideshow"


def image_title(path):
    prefix, _, title = path.stem.partition("-")
    return (title if prefix.isdecimal() else path.stem).replace("-", " ").title()


IMAGES_BY_TITLE = {image_title(path): path for path in COLLECTIONS["All"]}


def art(tile, window, settings, context):
    if settings["image"] != SLIDESHOW:
        draw_photo(tile, IMAGES_BY_TITLE[settings["image"]], mode="fit", zoom=100, resample=context.resample)
        return
    images = COLLECTIONS[settings["style"]]
    if images:
        index = int(context.now.timestamp() // settings["interval"]) % len(images)
        draw_photo(tile, images[index], mode="fit", zoom=100, resample=context.resample)


ART = Module(
    Window("Art", "art", 0, 0, SIZE, SIZE, visible=False),
    {
        "image": Field("Image", SLIDESHOW, (SLIDESHOW, *sorted(IMAGES_BY_TITLE))),
        "style": Field("Style", "All", tuple(COLLECTIONS)),
        "background": BACKGROUND,
        "interval": Field("Time per image", 10, bounds=(1, 120), unit="s"),
    },
    art,
)
