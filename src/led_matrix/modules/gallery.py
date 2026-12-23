"""One image layer for bundled collections and layout-relative photos."""

from functools import lru_cache
from io import BytesIO
from random import Random
from threading import BoundedSemaphore

from PIL import Image, ImageOps

from ..layer_types import Field, Module
from ..layout import SIZE, Window
from .art import (ART, ART_STYLES, ARTWORK_INFO, COLLECTIONS, IMAGES_BY_TITLE, RANDOM, SLIDESHOW,
                  THEMES, artwork_source, random_image)
from .photo import PHOTO, draw_photo, prefetch

SINGLE = "Single Image"
PHOTOS = "My Photos"
ALL = "All Artwork"
STYLES = "Art Styles"
GROUPS = {STYLES: ART_STYLES, "Themes": THEMES}
BUNDLED = {ALL: COLLECTIONS["All"], STYLES: COLLECTIONS["Art"], **ART_STYLES, **THEMES}
BY_COLLECTION = "By collection"
_thumbnail_workers = BoundedSemaphore(2)


@lru_cache(maxsize=128)
def thumbnail(path, modified):
    # Limit simultaneous full-resolution decodes when opening a page on the Pi.
    with _thumbnail_workers, Image.open(path) as source:
        source.thumbnail((112, 112))
        buffer = BytesIO()
        small = ImageOps.exif_transpose(source).convert("RGBA")
        small.info.clear()
        small.save(buffer, "PNG")
        return buffer.getvalue()


def migrate_gallery(windows):
    """Fold the unused stock photo layer into Art, keeping independent layers intact."""
    art = next((w for w in windows if w.module == "art" and w.id == "Art"), None)
    photo = next((w for w in windows if w.module == "photo" and w.id == "picture"), None)
    if art and photo and not photo.visible:
        windows.remove(photo)
    else:
        photo = None

    for w in windows:
        if w.module not in ("art", "photo"):
            continue
        s = w.settings.copy()
        if w.module == "photo":
            s.update(playback=SINGLE, collections=[PHOTOS], photos=[w.content] if w.content else [])
        else:
            style = s.pop("style", "All")
            selected = s.pop("image", SLIDESHOW)
            collection = {"All": ALL, "Art": STYLES}.get(style, style)
            if selected in IMAGES_BY_TITLE:
                if IMAGES_BY_TITLE[selected] not in BUNDLED[collection]:
                    collection = ALL
                s.update(playback=SINGLE, image=selected)
            else:
                s["playback"] = selected
            s["collections"] = [collection]
            if photo and photo.content:
                s["photos"] = [photo.content]
        w.module, w.settings, w.content = "gallery", s, ""
        if w.id in ("Art", "picture") and not any(other.id == "Gallery" for other in windows):
            w.id = "Gallery"


def validate_gallery(settings):
    names, photos, image = (settings[k] for k in ("collections", "photos", "image"))
    if (not all(isinstance(n, str) and (n == PHOTOS or n in BUNDLED) for n in names)
            or len(set(names)) != len(names)
            or (ALL in names and any(n not in (ALL, PHOTOS) for n in names))
            or (STYLES in names and any(n in ART_STYLES for n in names))):
        raise ValueError("Choose distinct, non-overlapping collections")
    if not all(isinstance(p, str) and p and "\0" not in p for p in photos):
        raise ValueError("Invalid photo reference")
    if image and image not in IMAGES_BY_TITLE:
        index = image[6:]
        if not (image.startswith("photo:") and index.isascii() and index.isdecimal()
                and len(index) <= 8 and int(index) < len(photos)):
            raise ValueError("Unknown gallery image")


@lru_cache(maxsize=32)
def playlists(names, photo_count):
    # Use indices for photos so paths can change during publishing without changing the order.
    groups = []
    for name in names:
        items = tuple(range(photo_count)) if name == PHOTOS else BUNDLED[name]
        if items:
            groups.append((name, items))
    return groups, tuple(item for _, items in groups for item in items)


@lru_cache(maxsize=64)
def collection_order(size, round_number):
    """Shuffle each round without repeating a collection at the boundary."""
    if size == 2:
        return (0, 1)
    order = list(range(size))
    Random(round_number).shuffle(order)
    previous = list(range(size))
    Random(round_number - 1).shuffle(previous)
    # Only swap the first two, so the previous round's last entry is predictable.
    if order[0] == previous[-1]:
        order[0], order[1] = order[1], order[0]
    return tuple(order)


def gallery_slide(settings, slot):
    groups, images = playlists(tuple(settings["collections"]), len(settings["photos"]))
    if not images:
        return None
    if settings["playback"] == SINGLE:
        title = settings["image"]
        selected = int(title[6:]) if title.startswith("photo:") else IMAGES_BY_TITLE.get(title)
        return selected if selected in images else images[0]
    if settings["playback"] == SLIDESHOW:
        return images[slot % len(images)]
    if settings["weighting"] == BY_COLLECTION and len(groups) > 1:
        # Each round visits every collection once, independently of its size.
        slot, offset = divmod(slot, len(groups))
        order = collection_order(len(groups), slot)
        groups = [groups[order[offset]]]
    if len(groups) == 1:
        name, images = groups[0]
        if name != PHOTOS:
            return random_image({ALL: "All", STYLES: "Art"}.get(name, name), slot)
    seed = "|".join(name for name, _ in groups)
    return images[random_image(seed, slot, len(images))]


def slide_info(item):
    if isinstance(item, int):
        return {"title": f"Photo {item + 1}", "style": None, "theme": None}
    return ARTWORK_INFO[item].copy()


def gallery(tile, window, settings, context):
    mode, zoom = settings["mode"], settings["zoom"]
    slot = int(context.now.timestamp() // settings["interval"])

    def resolve(item):
        if isinstance(item, int):
            item = context.directory / settings["photos"][item]
        elif item:
            return artwork_source(item, tile.size, mode)
        return item, "fit" if mode == "auto" else mode

    current = gallery_slide(settings, slot)
    if context.frame_info is not None:
        context.frame_info.pop("gallery", None)
    if current is None and not (settings["playback"] == SINGLE and settings["collections"] == [PHOTOS]):
        return
    path, fit = resolve(current)
    options = {"cache": context.photo_cache} if getattr(context, "photo_cache", None) else {}
    drawn = draw_photo(tile, path, fit, zoom, context.resample, **options)
    if drawn and current is not None and context.frame_info is not None:
        # Identify the original slide, even if a wide or portrait variant was drawn.
        context.frame_info["gallery"] = slide_info(current)
    if settings["playback"] != SINGLE:
        following = gallery_slide(settings, slot + 1)
        if following != current:
            path, fit = resolve(following)
            prefetch(path, tile.size, fit, context.resample, zoom, **options)


GALLERY = Module(
    Window("Gallery", "gallery", 0, 0, SIZE, SIZE, visible=False),
    {
        "playback": Field("Playback", SLIDESHOW, (SINGLE, SLIDESHOW, RANDOM)),
        "weighting": Field("Random selection", "By image", ("By image", BY_COLLECTION)),
        "interval": ART.fields["interval"],
        "collections": Field("Collections", [ALL]),
        "photos": Field(PHOTOS, []),
        "image": Field("Single image", ""),
        "mode": ART.fields["mode"],
        "zoom": PHOTO.fields["zoom"],
        "background": ART.fields["background"],
    },
    gallery,
)
