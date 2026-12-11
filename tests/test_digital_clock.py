"""Verify that blinking segment separators retain their inactive dots."""

import unittest

from PIL import Image

from led_matrix.modules.digital_styles import segment_face


class DigitalClockTests(unittest.TestCase):
    def test_both_segment_separators_use_the_inactive_color_when_off(self):
        active = (255, 255, 255, 255)
        inactive = (24, 16, 12, 180)
        settings = ("12:34:56", active, (127, 28), inactive, 1, Image.Resampling.BOX)
        on = segment_face(*settings, show_separators=True)
        off = segment_face(*settings, show_separators=False)

        for x in (41, 87):
            for y in (9, 18):
                with self.subTest(x=x, y=y):
                    self.assertEqual(on.getpixel((x, y)), active)
                    self.assertEqual(off.getpixel((x, y)), inactive)
