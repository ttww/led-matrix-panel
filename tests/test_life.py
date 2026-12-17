import random
import unittest

from PIL import Image

from led_matrix.modules.life import Life
from led_matrix.settings import settings_for


class LifeTests(unittest.TestCase):
    def test_bounded_grid_matches_reference(self):
        rng = random.Random(12)
        for width, height in ((1, 1), (2, 9), (21, 17)):
            state = Life((width, height), 0, 40, 10)
            cells = [(x, y) for x in range(width) for y in range(height)]
            alive = {cell for cell in cells if rng.random() < 0.4}
            state.alive = Image.new("L", state.size)
            for cell in alive:
                state.alive.putpixel(cell, 1)
            for step in range(20):
                expected = set()
                for x, y in cells:
                    count = sum((x+dx, y+dy) in alive for dx in (-1, 0, 1)
                                for dy in (-1, 0, 1) if dx or dy)
                    if count == 3 or (count == 2 and (x, y) in alive):
                        expected.add((x, y))
                state.step(step * .04)
                self.assertEqual({cell for cell in cells if state.alive.getpixel(cell)}, expected)
                alive = expected

    def test_trails_fade_then_expire_and_do_not_return(self):
        settings = settings_for("life", {"step_ms": 40, "glow_ms": 100,
                                         "seed_interval": 120, "trail_color": "#ff0000"})
        state = Life((9, 9), 0, 40, 120)
        state.alive = Image.new("L", state.size)
        # A stable block and a lone cell that dies in the first generation.
        for point in ((0, 0), (4, 4), (4, 5), (5, 4), (5, 5)):
            state.alive.putpixel(point, 1)
        for step in range(1, 265):
            elapsed = step * .04 + .001
            state.advance(elapsed, settings)
            frame = Image.new("RGB", state.size)
            state.draw(frame, elapsed, settings)
            self.assertEqual(frame.getpixel((0, 0))[0], round(255 * max(0, 1 - (elapsed-.04)/.1)))
