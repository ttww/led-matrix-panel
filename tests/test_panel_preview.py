import io
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from led_matrix.layout import Layout, Window
from led_matrix.matrix_worker import FRAME_BYTES, publish_frame
from led_matrix.receiver import PreviewCache, next_tick, render_tick
from led_matrix.render import render


class PanelPreviewTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 16, 10, 30)
        self.display = Window("display", "display", 0, 0, 128, 128, settings={"preview_resolution": "256"})
        self.layout = Layout([Window("clock", "clock", 0, 0, 128, 64), self.display])
        self.states = {}

    def tick(self, elapsed=0, power=True):
        return render_tick(self.layout, self.now, elapsed, Path("."), {}, {}, self.states,
                           None, power, None)

    def test_preview_is_lazy_and_panel_pixels_are_independent(self):
        native = render(Layout([self.layout.windows[0], Window("d", "display", 0, 0, 128, 128)]),
                        self.now, 0, Path("."))
        with patch("led_matrix.receiver.render", wraps=render) as renderer:
            frame, preview = self.tick()
            self.assertEqual(renderer.call_count, 1)
            self.assertEqual(frame, native)
            self.assertEqual(preview().size, (256, 256))
            self.assertEqual(renderer.call_count, 2)
        self.display.settings["preview_resolution"] = "2048"
        self.assertEqual(self.tick()[0], native)
        frame, preview = self.tick(power=False)
        self.assertIsNone(frame.getbbox())
        self.assertEqual(frame.size, (128, 128))
        self.assertEqual(preview().size, (2048, 2048))

    def test_life_generation_is_frozen_until_drawn(self):
        self.layout.windows[0] = Window("life", "life", 0, 0, 128, 128)
        frame, preview = self.tick()
        self.tick(2)
        self.assertEqual(frame, preview().resize(frame.size, Image.Resampling.NEAREST))

    def test_cache_ignores_metadata_and_encodes_only_changes(self):
        cache = PreviewCache()
        frame, preview = self.tick()
        data, tag = cache.png(preview)
        with Image.open(io.BytesIO(data)) as png:
            self.assertEqual(png.size, (256, 256))
        with patch.object(Image.Image, "save", side_effect=AssertionError):
            same = preview()
            same.info["brightness"] = {}
            self.assertEqual(cache.png(same), (data, tag))
        self.assertNotEqual(cache.png(frame)[1], tag)

    def test_panel_skips_duplicates_but_preserves_rotation(self):
        frame, _ = self.tick()
        buffer = bytearray(FRAME_BYTES)
        with patch("led_matrix.matrix_worker.fcntl.lockf"), patch("led_matrix.matrix_worker.os.write") as write:
            publish_frame(1, buffer, 2, frame, self.layout)
            publish_frame(1, buffer, 2, frame.copy(), self.layout)
            self.assertEqual(write.call_count, 1)
            self.display.settings["rotation"] = "90"
            publish_frame(1, buffer, 2, frame, self.layout)
            self.assertEqual(write.call_count, 2)

    def test_deadlines_account_for_render_time_and_overruns(self):
        self.assertAlmostEqual(next_tick(1, 1.016), 1.04)
        self.assertAlmostEqual(next_tick(1, 1.094), 1.12)
