import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from led_matrix.image_cache import ImageCache
from led_matrix.layout import Layout, Window
from led_matrix.modules.art import COLLECTIONS, matching_variant
from led_matrix.modules.photo import resize_photo
from led_matrix.render import render, widget_slot


class RenderCacheTests(unittest.TestCase):
    def setUp(self):
        widget_slot.cache_clear()
        self.now = datetime(2026, 12, 15, 23, 59, 59)

    def test_pixel_budget_and_recency(self):
        cache = ImageCache(32)
        tile = Image.new("RGBA", (2, 2))
        cache.put("a", tile)
        cache.put("b", tile)
        self.assertIs(cache.get("a"), tile)
        cache.put("c", tile)
        self.assertIsNone(cache.get("b"))
        cache.put("big", Image.new("RGB", (4, 4)))
        self.assertEqual(cache.used, 32)
        self.assertIsNone(cache.get("big"))

    def test_date_reuse_and_invalidation(self):
        date = Window("date", "date", 0, 0, 100, 20, settings={"background": "transparent"})
        layout = Layout([date])
        first = render(layout, self.now, 0, Path("."))
        slot = widget_slot("date", "date")
        cached = slot["last"]
        self.assertEqual(first, render(layout, self.now, 1, Path(".")))
        self.assertIs(cached, slot["last"])
        self.assertNotEqual(first, render(layout, self.now + timedelta(seconds=1), 2, Path(".")))
        self.assertIsNot(cached, slot["last"])
        layout.windows.insert(0, Window("photo", "photo", 0, 0, 100, 20))
        self.assertNotEqual(first, render(layout, self.now, 3, Path(".")))
        date.settings["background"] = "#ff0000"
        self.assertEqual(render(layout, self.now, 4, Path(".")).getpixel((0, 0)), (255, 0, 0))

    def test_weather_changes_without_time_change(self):
        layout = Layout([Window("w", "weather", 0, 0, 100, 30)])
        def frame(temp):
            return render(layout, self.now, 0, Path("."), weather_at=lambda _: (temp, 0))
        self.assertNotEqual(frame(12), frame(19))

    def test_rectangular_image_modes_and_optional_variant(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "square.png"
            Image.new("RGB", (20, 20)).save(path)
            for mode, expected in (("fit", (5, 5)), ("fill", (10, 5)), ("stretch", (10, 5))):
                self.assertEqual(resize_photo(path, (10, 5), mode, 100, Image.Resampling.LANCZOS).size,
                                 expected)
            self.assertEqual(matching_variant(path, (10, 5)), path)
            wide = path.parent / "wide" / path.name
            wide.parent.mkdir()
            wide.touch()
            self.assertEqual(matching_variant(path, (10, 5)), wide)
            self.assertEqual(matching_variant(path, (5, 5)), path)

    @patch("led_matrix.modules.art.prefetch")
    def test_prefetch_wraps_at_end(self, prefetch):
        layout = Layout([Window("art", "art", 0, 0, 100, 50, settings={"style": "Japan"})])
        render(layout, datetime.fromtimestamp(10 * len(COLLECTIONS["Japan"]) - 1), 0, Path("."))
        first = COLLECTIONS["Japan"][0]
        prefetch.assert_called_once_with(first.parent / "wide" / first.name, (100, 50), "fit",
                                         Image.Resampling.LANCZOS)
