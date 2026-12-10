import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.registry import MODULES


class LayoutSetsTest(unittest.TestCase):
    def test_legacy_layout_and_active_set_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layout.json"
            original = Layout([Window("clock", "clock", 2, 4, 100, 25)])
            original.save(path)
            saved = LayoutSets.load(path, MODULES)
            self.assertEqual(saved, LayoutSets("Default", {"Default": original}))

            holiday = deepcopy(original)
            holiday.windows[0].visible = False
            holiday.windows.append(Window("festive", "seasonal", 0, 0, 128, 128,
                                          settings={"style": "Weihnachten"}))
            sets = LayoutSets("Weihnachten", {**saved.layouts, "Weihnachten": holiday})
            sets.save(path)
            self.assertEqual(Layout.load(path, MODULES), holiday)
            self.assertEqual(LayoutSets.load(path, MODULES), sets)

            LayoutSets("Default", sets.layouts).save(path)
            self.assertEqual(Layout.load(path, MODULES), original)
            self.assertEqual(LayoutSets.load(path, MODULES).layouts["Weihnachten"], holiday)

    def test_duplicate_active_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "layout.json"
            path.write_text(json.dumps({
                "windows": [], "active_set": "Default", "sets": {"Default": {"windows": []}},
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid layout sets"):
                LayoutSets.load(path, MODULES)
