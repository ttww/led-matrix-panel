"""Verify that the zoom visits several regions and returns to the overview."""

import unittest
from datetime import datetime
from pathlib import Path

from led_matrix.layout import Layout, Window
from led_matrix.modules.mandelbrot import CYCLE_FRAMES, FPS, TARGETS
from led_matrix.render import render


class MandelbrotTests(unittest.TestCase):
    def test_tour_changes_zoom_targets_and_repeats(self):
        layout = Layout([Window("mandelbrot", "mandelbrot", 0, 0, 48, 48)])
        now = datetime(2026, 12, 11)
        duration = CYCLE_FRAMES / FPS

        def frame(elapsed):
            return render(layout, now, elapsed, Path(".")).tobytes()

        overview = frame(0)
        closeups = []
        for index in range(len(TARGETS)):
            start = index * duration
            self.assertEqual(frame(start), overview)
            self.assertEqual(frame(start + duration / 4), frame(start + 3 * duration / 4))
            closeups.append(frame(start + duration / 2))
        self.assertEqual(len(set(closeups)), len(TARGETS))
        self.assertNotIn(overview, closeups)
        self.assertEqual(frame((len(TARGETS) + 0.5) * duration), closeups[0])

        layout.windows[0].settings["speed"] = 0
        self.assertEqual(frame(1.5 * duration), overview)
