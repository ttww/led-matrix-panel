import unittest

from PIL import Image

from led_matrix.modules.digital_styles import flip_face


class FlipClockTests(unittest.TestCase):
    def face(self, height, samples, seam, method=Image.Resampling.BOX):
        return flip_face("8", (255, 255, 255, 255), (height, height),
                         (50, 60, 70, 255), (20, 30, 40, 255), seam,
                         samples, True, None, method, True)

    def test_seam_crosses_digit_without_an_open_gap(self):
        for height, samples in ((39, 2), (78, 1), (156, 1)):
            with self.subTest(height=height):
                visible = self.face(height, samples, (0, 0, 0, 255))
                hidden = self.face(height, samples, (0, 0, 0, 0))
                x = height // 2
                changed = [y for y in range(height)
                           if visible.getpixel((x, y)) != hidden.getpixel((x, y))]
                self.assertIn(height // 2, changed)
                self.assertLessEqual(len(changed), max(1, round(height / 80)))
                self.assertTrue(all(visible.getpixel((x, y))[3] == 255 for y in changed))
                self.assertGreater(hidden.getpixel((x, height // 2))[0], 150)

    def test_nearest_keeps_one_hinge_row(self):
        seam = (20, 2, 8, 255)
        image = self.face(39, 2, seam, Image.Resampling.NEAREST)
        self.assertEqual([y for y in range(39) if image.getpixel((19, y)) == seam], [19])
