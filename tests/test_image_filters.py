import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from led_matrix.modules.art import COLLECTIONS, RANDOM, SLIDESHOW, art, image_title
from led_matrix.modules.photo import photo
from led_matrix.typography import DOWNSCALE_FILTERS


class ImageFilterTests(unittest.TestCase):
    @patch("led_matrix.modules.art.draw_photo")
    def test_slideshow_uses_shared_time_across_restarts(self, draw):
        settings = {"image": SLIDESHOW, "style": "All", "interval": 10}
        for timestamp, index in ((19.99, 1), (20, 2), (10 * len(COLLECTIONS["All"]), 0)):
            for elapsed, zone in ((0, timezone.utc), (137, timezone(timedelta(hours=1)))):
                context = SimpleNamespace(now=datetime.fromtimestamp(timestamp, zone),
                                          elapsed=elapsed, resample=Image.Resampling.BOX)
                art(None, None, settings, context)
                self.assertEqual(draw.call_args.args[1], COLLECTIONS["All"][index])

    @patch("led_matrix.modules.art.draw_photo")
    def test_random_shuffles_each_round_and_stays_in_sync(self, draw):
        settings = {"image": RANDOM, "style": "Japan", "interval": 10}
        images = COLLECTIONS["Japan"]

        def slide(timestamp):
            context = SimpleNamespace(now=datetime.fromtimestamp(timestamp, timezone.utc),
                                      resample=Image.Resampling.BOX)
            art(None, None, settings, context)
            return draw.call_args.args[1]

        size = len(images)
        slides = [slide(i * 10) for i in range(3 * size)]
        for start in range(0, len(slides), size):
            self.assertCountEqual(slides[start:start + size], images)
        self.assertNotEqual(slides[:size], slides[size:2 * size])
        self.assertTrue(all(a != b for a, b in zip(slides, slides[1:])))
        for i, image in enumerate(slides):
            self.assertEqual(slide(i * 10 + 9.99), image)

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
                    context = SimpleNamespace(directory=path.parent, elapsed=0, resample=method,
                                              now=datetime.fromtimestamp(0, timezone.utc))
                    tile = Image.new("RGB", (64, 64))
                    draw(tile, window, settings, context)
                    self.assertEqual(tile, image.resize(tile.size, method))
