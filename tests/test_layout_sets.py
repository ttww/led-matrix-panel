import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.registry import MODULES

try:
    from led_matrix.simulator import Simulator
except ImportError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    Simulator = None


class LayoutSetsTest(unittest.TestCase):
    @unittest.skipIf(Simulator is None, "Tk is required for simulator logic")
    def test_copy_keeps_current_edits_and_selects_independent_saved_set(self):
        with tempfile.TemporaryDirectory() as directory:
            editor = Simulator.__new__(Simulator)
            editor.path = Path(directory) / "layout.json"
            editor.root, editor.set_box, editor.set_name, editor.status = Mock(), Mock(), Mock(), Mock()
            source = Layout([Window("clock", "clock", 2, 4, 100, 25)])
            editor.layout_sets = LayoutSets.single(source)
            editor.saved_layout = deepcopy(source)
            editor.layout = deepcopy(source)
            editor.layout.windows[0].x = 10
            with patch("led_matrix.simulator.simpledialog.askstring", return_value="  Abend \u200b\r"), \
                    patch("led_matrix.simulator.messagebox.askyesnocancel", return_value=False):
                editor.copy_set()

            editor.set_name.set.assert_called_with("Abend")
            saved = LayoutSets.load(editor.path, MODULES)
            self.assertEqual(saved.active, "Abend")
            self.assertEqual(saved.layouts["Default"].windows[0].x, 2)
            self.assertEqual(saved.layouts["Abend"].windows[0].x, 10)
            self.assertEqual(editor.saved_layout, editor.layout)
            editor.layout.windows[0].x = 20
            self.assertEqual(editor.layout_sets, saved)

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
