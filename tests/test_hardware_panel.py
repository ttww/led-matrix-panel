import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

try:
    from led_matrix.hardware_panel import FIELDS, HardwarePanel, load_panel_preferences
except ImportError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    HardwarePanel = None

from led_matrix.matrix_service import DEFAULT_OPTIONS


@unittest.skipIf(HardwarePanel is None, "Tk is required for hardware panel logic")
class HardwarePanelPreferencesTests(unittest.TestCase):
    def make_panel(self, path, host):
        panel = HardwarePanel.__new__(HardwarePanel)
        panel.preferences_path = path
        panel.preferences = load_panel_preferences(path)
        panel.display_host = panel.preferences["host"] or host
        panel.host = Mock()
        panel.host.get.return_value = panel.display_host
        panel.values = {}
        for key, *_ in FIELDS:
            variable = Mock()
            variable.set.side_effect = lambda value, var=variable: setattr(var.get, "return_value", value)
            panel.values[key] = variable
        panel.restore_target()
        return panel

    def test_reopening_keeps_draft_and_rebases_it_on_the_latest_pi_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".hardware-ui.json"
            first = self.make_panel(path, "pi@192.168.0.108")
            state = {"profile": {**DEFAULT_OPTIONS, "brightness": 70, "gpio_slowdown": 2},
                     "defaults": DEFAULT_OPTIONS, "cli": {"gpio_slowdown": 3},
                     "overrides": {"brightness": 70, "gpio_slowdown": 2},
                     "inputs": {"esp32_port": "/dev/ttyACM0"}}
            first.show_profile(state, {})
            first.values["brightness"].set("60")
            first.reset_field("gpio_slowdown")
            self.assertTrue(first.remember())

            second = self.make_panel(path, "pi@ledi")
            self.assertEqual(second.display_host, "192.168.0.108:8765")
            self.assertEqual(second.values["brightness"].get(), "60")
            self.assertEqual(second.values["gpio_slowdown"].get(), "3")
            self.assertEqual(second.draft(), {"brightness": "60", "gpio_slowdown": None})

            updated = {**state, "cli": {"gpio_slowdown": 4},
                       "profile": {**state["profile"], "cols": 32},
                       "overrides": {**state["overrides"], "cols": 32}}
            second.show_profile(updated, second.draft())
            self.assertEqual(second.values["gpio_slowdown"].get(), "4")
            self.assertEqual(second.options(), {"brightness": 60, "cols": 32})
