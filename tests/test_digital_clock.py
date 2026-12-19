"""Exercise segment rendering and digital clock padding."""

import unittest
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageChops

from led_matrix.layout import Layout, Window
from led_matrix.modules.digital_styles import segment_face
from led_matrix.render import render


class DigitalClockTests(unittest.TestCase):
    def test_segment_clock_reaches_the_bottom_of_a_tall_window(self):
        display = Window("display", "display", 0, 0, 128, 128,
                         settings={"preview_resolution": "256"})
        now = datetime(2026, 12, 18, 8, 8)
        for native, scale in ((True, 1), (False, 2)):
            for size, padding in ((0, 0), (68, 0), (0, 2)):
                with self.subTest(scale=scale, size=size, padding=padding):
                    clock = Window("time", "clock", 65, 97, 63, 31, settings={
                        "style": "Segment", "padding": padding, "size": size,
                    })
                    image = render(Layout([display, clock]), now, 0, Path("."), native=native)
                    self.assertEqual(image.getbbox(),
                                     ((65 + padding) * scale, (97 + padding) * scale,
                                      (128 - padding) * scale, (128 - padding) * scale))

    def test_explicit_smaller_segment_height_stays_centered(self):
        clock = Window("time", "clock", 65, 97, 63, 31, settings={
            "style": "Segment", "padding": 0, "size": 17,
        })
        image = render(Layout([clock]), datetime(2026, 12, 18, 8, 8), 0, Path("."))
        self.assertEqual(image.getbbox(), (65, 104, 128, 121))

    def test_padding_scales_with_preview_resolution(self):
        display = Window("display", "display", 0, 0, 128, 128,
                         settings={"preview_resolution": "256"})
        now = datetime(2026, 12, 18, 8, 8)
        for style in ("Segment", "Flip"):
            for native, scale in ((True, 1), (False, 2)):
                for padding in (None, 0, 3):
                    with self.subTest(style=style, scale=scale, padding=padding):
                        settings = {"style": style, "background": "#123456", "antialias": "Pixel",
                                    "color": "#ffffff", "format": "8"}
                        if padding is not None:
                            settings["padding"] = padding
                        clock = Window("time", "clock", 0, 0, 25, 25, settings=settings)
                        image = render(Layout([display, clock]), now, 0, Path("."), native=native)
                        tile = image.crop((0, 0, 25 * scale, 25 * scale))
                        background = Image.new("RGB", tile.size, "#123456")
                        inset = (2 if padding is None else padding) * scale
                        self.assertEqual(ImageChops.difference(tile, background).getbbox(),
                                         (inset, inset, tile.width - inset, tile.height - inset))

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
