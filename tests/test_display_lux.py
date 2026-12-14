import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from led_matrix.layout import Layout, Window
from led_matrix.render import render


class DisplayLuxTests(unittest.TestCase):
    def setUp(self):
        self.settings = {"mode": "lux", "pattern": "test white", "minimum": 0}
        self.layout = Layout([Window("display", "display", 0, 0, 128, 128, settings=self.settings)])
        self.states = {}

    def pixel(self, seconds, lux):
        frame = render(self.layout, datetime.now(timezone.utc), seconds, Path("."),
                       layer_states=self.states, ambient_lux=lux)
        self.brightness = frame.info["brightness"]
        return frame.getpixel((0, 0))[0]

    def test_logarithmic_mapping_and_rendered_brightness(self):
        self.settings.update(minimum=7, brightness=88)
        self.pixel(0, 0)
        self.assertEqual(self.brightness["current"], 7)
        for seconds, lux, target in [(1, 10, 38.2), (2, 100, 67.1), (3, 600, 88), (4, 0, 7)]:
            pixel = self.pixel(seconds, lux)
            self.assertEqual(self.brightness["target"], target)
            self.assertEqual(self.brightness["lux"], lux)
            self.assertNotEqual(self.brightness["current"], target)
            self.assertAlmostEqual(pixel, self.brightness["current"] * 2.55, delta=1.2)

    def test_smoothing_in_both_directions_is_frame_rate_independent(self):
        self.assertEqual(self.pixel(0, 0), 0)
        self.assertTrue(0 < self.pixel(0.04, 500) < 10)
        for i in range(1, 50):
            self.pixel(i / 10, 500)
        self.assertEqual(self.pixel(5, 500), 242)
        self.states.clear()
        self.pixel(0, 0)
        self.assertEqual(self.pixel(5, 500), 242)
        self.assertEqual(self.pixel(10, 0), 12)
        self.assertEqual(self.pixel(30, 0), 0)

    @patch("led_matrix.modules.display.read_lux", return_value=500)
    def test_fallback_and_immediate_controls(self, read_lux):
        self.pixel(0, 0)
        self.assertTrue(0 < self.pixel(1, None) < 255)
        read_lux.assert_called_once()
        self.settings["lux_smoothing"] = 0
        self.assertEqual(self.pixel(1.1, 500), 255)
        self.settings.update(mode="manual", brightness=50, lux_smoothing=5)
        self.assertEqual(self.pixel(1.2, 0), 127)
        self.settings.update(mode="lux")
        self.assertEqual(self.pixel(1.3, 0), 0)
