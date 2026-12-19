import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from led_matrix.layout import Layout, Window
from led_matrix.render import render
from led_matrix.settings import settings_for

try:
    import tkinter as tk
    from led_matrix.lux_panel import LuxEditor, LuxPanel
except ImportError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    LuxPanel = None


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

    def test_curve_uses_absolute_percentages_and_linear_lux(self):
        self.settings.update(lux_curve=[[2.5, 0], [12.5, 100], [100, 30]],
                             minimum=15, brightness=60, full_lux=10, lux_smoothing=0)
        for lux, target in [(0, 0), (2.5, 0), (5, 25), (12.5, 100), (56.25, 65),
                            (100, 30), (1000, 30)]:
            with self.subTest(lux=lux):
                pixel = self.pixel(0, lux)
                self.assertEqual(self.brightness, dict(lux=lux, source="lux", target=target, current=target))
                self.assertAlmostEqual(pixel, target * 2.55, delta=1)

    def test_curve_edits_apply_immediately_and_measurements_are_smoothed(self):
        self.pixel(0, 0)
        self.settings.update(lux_curve=[[5, 20]])
        self.assertEqual(self.pixel(1, 0), 51)
        self.assertEqual(self.pixel(2, 500), 51)
        self.settings.update(lux_curve=[[5, 20], [50, 80]])
        self.assertEqual(self.pixel(3, 50), 204)
        self.assertTrue(51 < self.pixel(4, 5) < 204)
        self.assertEqual(self.brightness["target"], 20)
        self.settings.update(lux_curve=[])
        self.assertEqual(self.pixel(5, 500), 255)

    @patch("led_matrix.modules.display.sunlight", return_value=0.5)
    @patch("led_matrix.modules.display.read_lux", side_effect=[0, None])
    def test_curve_applies_to_file_but_not_solar_or_manual(self, read_lux, sunlight):
        self.settings.update(lux_curve=[[0, 8]], brightness=80, minimum=20, lux_smoothing=0)
        self.pixel(0, None)
        self.assertEqual(self.brightness, dict(lux=0, source="file", target=8, current=8))
        self.pixel(1, None)
        self.assertEqual(self.brightness, dict(lux=None, source="solar", target=50, current=50))
        for mode, level in [("solar", 50), ("manual", 80)]:
            self.settings.update(mode=mode)
            self.pixel(2, 0)
            self.assertEqual(self.brightness["current"], level)

    def test_curve_validation(self):
        for points in ["", [1], [[0]], [[0, 1, 2]], [[True, 1]], [[0, False]], [[0, 0.1]],
                       [[-1, 20]], [[float("nan"), 1]], [[float("inf"), 1]], [[1_000_001, 50]],
                       [[1, -1]], [[1, 101]], [[5, 10], [5.0, 20]], [[2, 10], [1, 30]]]:
            with self.subTest(points=points), self.assertRaises(ValueError):
                settings_for("display", {"lux_curve": points})

    def desktop_panel(self, points, reading):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        self.addCleanup(root.destroy)
        self.settings["lux_curve"] = points
        panel = LuxPanel(root, self.layout.windows[0], reading, lambda: panel.refresh())
        panel.refresh()
        return panel

    @unittest.skipIf(LuxPanel is None, "Tk is required for the desktop curve")
    def test_moving_a_point_keeps_its_row_selected_and_protects_neighbors(self):
        points = [[3.23, 52], [25.27, 70], [25.8, 61], [26.34, 59]]
        panel = self.desktop_panel(points, lambda: 25.27)
        dialog = panel.dialog = LuxEditor(panel)
        x, y = dialog.centers[2]
        dialog.select_point(SimpleNamespace(x=x, y=y))
        dialog.drag_point(SimpleNamespace(x=x + 2, y=y + 1))
        self.assertTrue(25.8 < panel.points[2][0] < 26.33)
        self.assertEqual(panel.points[2][1], 61)
        dialog.drag_point(SimpleNamespace(x=x - 100, y=y + 15))
        self.assertEqual(panel.points[2], [25.28, 51])
        dialog.release(SimpleNamespace(x=x + 100, y=y - 15))
        self.assertEqual(panel.points, points[:2] + [[26.33, 71], points[3]])
        panel.refresh()
        self.assertEqual(dialog.table.selection(), ("2",))
        self.assertEqual(dialog.lux_input.get(), "26.33")
        dialog.undo.invoke()
        self.assertEqual(panel.points, points)
        dialog.delete_point()
        self.assertEqual(panel.points, points[:2] + points[3:])

    @unittest.skipIf(LuxPanel is None, "Tk is required for the desktop slider")
    def test_slider_pins_one_reading_per_drag_and_undo_restores_the_curve(self):
        lux = 0
        panel = self.desktop_panel([[10, 40]], lambda: lux)
        self.assertEqual(panel.level.get(), 40)
        self.assertEqual(panel.points, [[10, 40]])

        panel.begin()
        panel.level.set(15)
        lux = 5
        panel.refresh()
        panel.level.set(20)
        panel.finish()
        self.assertEqual(panel.points, [[0, 20], [10, 40]])
        self.assertEqual(panel.level.get(), 30)
        panel.undo.invoke()
        self.assertEqual(panel.points, [[10, 40]])

        lux = 10
        panel.refresh()
        panel.level.set(55)
        self.assertEqual(panel.points, [[10, 55]])
        lux = None
        panel.refresh()
        self.assertEqual(panel.slider.cget("state"), "disabled")
        self.assertEqual(panel.points, [[10, 55]])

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
