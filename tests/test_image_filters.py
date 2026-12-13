import unittest
from types import SimpleNamespace

from PIL import Image

from led_matrix.modules.art import COLLECTIONS, SLIDESHOW, art, image_title
from led_matrix.modules.photo import photo
from led_matrix.typography import DOWNSCALE_FILTERS


class ImageFilterTests(unittest.TestCase):
    def test_filter_changes_for_cached_images(self):
        path = COLLECTIONS["All"][0]
        window = SimpleNamespace(content=path.name)
        with Image.open(path) as source:
            image = source.convert("RGB")
        for draw, settings in (
            (art, {"image": image_title(path)}),
            (art, {"image": SLIDESHOW, "style": "All", "interval": 10}),
            (photo, {"mode": "fit", "zoom": 100}),
            (photo, {"mode": "fill", "zoom": 100}),
        ):
            for name, method in DOWNSCALE_FILTERS.items():
                with self.subTest(settings=settings, filter=name):
                    context = SimpleNamespace(directory=path.parent, elapsed=0, resample=method)
                    tile = Image.new("RGB", (64, 64))
                    draw(tile, window, settings, context)
                    self.assertEqual(tile, image.resize(tile.size, method))
