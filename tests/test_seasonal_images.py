"""Bundled seasonal images must work independently of the layout directory."""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from led_matrix.layout import Layout, Window
from led_matrix.modules.seasonal import artwork, window_glass
from led_matrix.render import render
from led_matrix.settings import settings_for


class SeasonalImagesTest(unittest.TestCase):
    def test_snow_stays_behind_curtains_and_frame(self):
        glass = window_glass()
        room = artwork("Weihnachtszimmer")
        for point in ((49, 18), (62, 18), (49, 45), (62, 45)):
            self.assertTrue(glass.getpixel(point))
        for point in ((67, 15), (71, 24), (72, 38), (70, 60), (40, 15), (55, 39), (46, 32)):
            self.assertFalse(glass.getpixel(point))
        for y in range(room.height):
            for x in range(room.width):
                if glass.getpixel((x, y)):
                    red, _, blue = room.getpixel((x, y))
                    self.assertGreater(blue, red, (x, y))

    def test_christmas_lights_leave_the_wall_unchanged(self):
        layout = Layout([Window("scene", "seasonal", 0, 0, 128, 128,
                                settings={"style": "Weihnachtszimmer"})])
        base = artwork("Weihnachtszimmer")
        now = datetime(2026, 12, 10)
        first = render(layout, now, 0, Path("."))
        later = render(layout, now, 1.4, Path("."))
        for pixel in ((106, 22), (114, 28), (118, 35), (119, 52)):
            self.assertEqual(first.getpixel(pixel), base.getpixel(pixel))
            self.assertEqual(later.getpixel(pixel), base.getpixel(pixel))
        self.assertNotEqual(first.getpixel((82, 68)), later.getpixel((82, 68)))

    def test_bundled_styles_render_without_external_assets(self):
        frames = []
        for style in ("Weihnachtsmannschlitten", "Weihnachtszimmer"):
            with self.subTest(style=style), TemporaryDirectory() as directory:
                settings_for("seasonal", {"style": style})
                layout = Layout([Window("scene", "seasonal", 0, 0, 128, 128,
                                        settings={"style": style})])
                first = render(layout, datetime(2026, 12, 10), 0, Path(directory))
                later = render(layout, datetime(2026, 12, 10), 10, Path(directory))
                self.assertEqual(first.size, (128, 128))
                self.assertGreater(len(first.getcolors(16384)), 100)
                self.assertNotEqual(first.tobytes(), later.tobytes())
                frames.append(first.tobytes())
        self.assertNotEqual(*frames)

    def test_animation_can_be_frozen_and_its_speed_changed(self):
        for style in ("Weihnachtsmannschlitten", "Weihnachtszimmer"):
            with self.subTest(style=style), TemporaryDirectory() as directory:
                def at(elapsed, **settings):
                    layout = Layout([Window("scene", "seasonal", 0, 0, 128, 128,
                                            settings={"style": style, **settings})])
                    return render(layout, datetime(2026, 12, 10), elapsed,
                                  Path(directory)).tobytes()

                self.assertEqual(at(0, animate=False), at(4, animate=False))
                self.assertEqual(at(1, speed=200), at(2, speed=100))
                self.assertNotEqual(at(1, speed=25), at(1, speed=200))
