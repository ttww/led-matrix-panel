"""Incremental RGB composition and display correction for the native client."""

from typing import NamedTuple, Optional

from PIL import Image, ImageEnhance, ImageStat

from led_matrix.modules.display import color_table


class Tile(NamedTuple):
    key: object
    image: Optional[Image.Image]
    box: tuple
    opacity: int


def compose_region(box, tiles):
    """Rebuild a changed rectangle from all intersecting layers in stack order."""
    left, top, right, bottom = box
    frame = Image.new("RGB", (right-left, bottom-top))
    for _, tile, (x, y, end_x, end_y), opacity in tiles.values():
        if tile is None or not opacity:
            continue
        x0, y0 = max(left, x), max(top, y)
        x1, y1 = min(right, end_x), min(bottom, end_y)
        if x1 <= x0 or y1 <= y0:
            continue
        if tile.size != (end_x-x, end_y-y):
            tile = tile.resize((end_x-x, end_y-y), Image.Resampling.BILINEAR)
        if (x1-x0, y1-y0) != tile.size:
            tile = tile.crop((x0-x, y0-y, x1-x, y1-y))
        mask = tile.getchannel("A") if tile.mode == "RGBA" else None
        if opacity < 100:
            mask = (mask or Image.new("L", tile.size, 255)).point(lambda i: round(i*opacity/100))
        frame.paste(tile, (x0-left, y0-top), mask)
    return frame


def tone_table(mean, contrast, brightness, calibration):
    """Apply Pillow's own rounding and clipping to all 256 possible channel values."""
    ramp = Image.frombytes("L", (256, 1), bytes(range(256)))
    if contrast != 100:
        ramp = Image.blend(Image.new("L", ramp.size, mean), ramp, contrast/100)
    if calibration is not None:
        ramp = ramp.convert("RGB").point(calibration)
    if brightness != 100:
        ramp = ImageEnhance.Brightness(ramp).enhance(brightness/100)
    if calibration is None:
        return ramp.tobytes() * 3
    return b"".join(channel.tobytes() for channel in ramp.split())


def luminance_sum(image):
    return ImageStat.Stat(image.convert("L")).sum[0]


class Composite:
    """Keep at most two canvases regardless of the number of layers."""

    def __init__(self, size):
        self.size = size
        self.full = (0, 0, *size)
        self.regions = None
        self.base = self.corrected = self.signature = self.levels = self.total = None

    def render(self, tiles, changed, settings):
        saturation = settings["saturation"]
        contrast = settings["contrast"]
        brightness = settings["brightness"]
        # A move, removal or reorder can also uncover pixels at the old location.
        signature = saturation, tuple((key, tile.box, tile.opacity) for key, tile in tiles.items())
        if signature != self.signature or self.full in changed:
            changed = [self.full]
            self.signature = signature
        for box in changed:
            patch = compose_region(box, tiles)
            if saturation != 100:
                patch = ImageEnhance.Color(patch).enhance(saturation/100)
            if box == self.full:
                self.base = patch
                self.total = luminance_sum(patch) if contrast != 100 else None
            else:
                # Contrast depends on the rounded mean of the entire saturated image.
                if self.total is not None:
                    self.total += luminance_sum(patch) - luminance_sum(self.base.crop(box))
                self.base.paste(patch, box)

        mean = 0
        if contrast == 100:
            self.total = None
        else:
            if self.total is None:
                self.total = luminance_sum(self.base)
            mean = int(self.total / (self.size[0]*self.size[1]) + .5)
        calibration = color_table(settings)
        levels = mean, contrast, brightness, calibration
        self.regions = changed if self.full not in changed and self.levels == levels else None
        if contrast == brightness == 100 and calibration is None:
            self.corrected = None
            self.levels = levels
            return self.base.copy()
        if self.levels != levels:
            self.table = tone_table(*levels)
            self.levels = levels
            self.corrected = self.base.point(self.table)
        elif self.full in changed:
            self.corrected = self.base.point(self.table)
        else:
            for box in changed:
                self.corrected.paste(self.base.crop(box).point(self.table), box)
        # The display loop paints transient touch marks directly onto its frame.
        return self.corrected.copy()
