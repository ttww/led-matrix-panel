"""Font selection and rasterization shared by display layers."""

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_LEGACY = "Built-in / custom"
FONT_BUILTIN = "Built-in"
FONT_CUSTOM = "Custom file"

FONT_FILES = {
    "Silkscreen": "silkscreen/Silkscreen-Regular.ttf",
    "Press Start 2P": "pressstart2p/PressStart2P-Regular.ttf",
    "Barlow Condensed": "barlowcondensed/BarlowCondensed-SemiBold.ttf",
    "IBM Plex Mono": "ibmplexmono/IBMPlexMono-Medium.ttf",
}


DOWNSCALE_FILTERS = {
    name: Image.Resampling[name]
    for name in ("BOX", "BILINEAR", "HAMMING", "BICUBIC", "LANCZOS", "NEAREST")
}

FONT_CHOICES = (FONT_BUILTIN, *FONT_FILES, FONT_CUSTOM)


def custom_font(settings):
    if settings.get("font_preset", FONT_LEGACY) in (FONT_CUSTOM, FONT_LEGACY):
        return settings.get("font", "")
    return ""


def font_path(settings, directory):
    bundled = FONT_FILES.get(settings["font_preset"])
    if bundled:
        return Path(__file__).with_name("fonts") / bundled
    custom = custom_font(settings)
    return directory / custom if custom else None


@lru_cache(maxsize=128)
def font(size, path=None):
    if path:
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def text_draw(image, smooth):
    draw = ImageDraw.Draw(image)
    draw.fontmode = "L" if smooth else "1"
    return draw


def downsample(image, size, resample=Image.Resampling.BOX):
    return image if image.size == size else image.resize(size, resample)
