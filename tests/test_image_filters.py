import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from led_matrix.modules.art import (
    COLLECTIONS, DRAW_BLOCK_SIZE, RANDOM, SLIDESHOW, art, image_title,
    random_image, random_schedule, slide_at,
)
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

    @patch("led_matrix.modules.art.prefetch")
    @patch("led_matrix.modules.art.draw_photo")
    def test_random_stays_in_sync_across_restarts_and_prefetch(self, draw, prefetch):
        settings = {"image": RANDOM, "style": "Japan", "interval": 10}
        tile = Image.new("RGB", (64, 64))

        def slide(timestamp):
            context = SimpleNamespace(now=datetime.fromtimestamp(timestamp, timezone.utc),
                                      resample=Image.Resampling.BOX)
            art(tile, None, settings, context)
            return draw.call_args.args[1]

        timestamp = 1_800_000_000
        current = slide(timestamp)
        upcoming = prefetch.call_args.args[0]
        random_image.cache_clear()
        random_schedule.cache_clear()
        self.assertEqual(slide(timestamp + 19.99), upcoming)
        self.assertEqual(slide(timestamp + 9.99), current)

    def test_random_draws_from_queue_front_even_across_block_boundaries(self):
        for size, window in ((420, 10), (12, 6), (11, 5)):
            style = f"test-{size}"
            images = tuple(range(size))
            with self.subTest(size=size), patch.dict(COLLECTIONS, {style: images}):
                start = DRAW_BLOCK_SIZE * 27_321
                # After every image has appeared, last-use order is the queue.
                queue = []
                for slot in range(start - 3 * len(images), start - 1):
                    image = slide_at(style, RANDOM, slot)
                    if image in queue:
                        queue.remove(image)
                    queue.append(image)
                self.assertCountEqual(queue, images)
                positions = set()
                for slot in range(start - 1, start + 20 * len(images)):
                    image = slide_at(style, RANDOM, slot)
                    position = queue.index(image)
                    self.assertLess(position, window)
                    positions.add(position)
                    queue.append(queue.pop(position))
                self.assertEqual(positions, set(range(window)))

    def test_random_tiny_collections(self):
        for size in (1, 2, 3):
            style = f"tiny-{size}"
            images = tuple(range(size))
            with patch.dict(COLLECTIONS, {style: images}):
                slides = [slide_at(style, RANDOM, slot) for slot in range(size * 3)]
                self.assertCountEqual(slides[:size], images)
                self.assertEqual(slides, slides[:size] * 3)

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
