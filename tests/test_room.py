"""Room display behavior without a browser, speaker or live home automation system."""

import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from led_matrix.alarms import Alarms
from led_matrix.connections import DEFAULTS, configuration
from led_matrix.layout import Layout, Window
from led_matrix.registry import MODULES
from led_matrix.render import render
from led_matrix.sounds import Sounds
from led_matrix.touch import hit, validate_events


def alarm(**changes):
    return dict({"id": "wake", "name": "Morning", "enabled": True, "time": "07:00",
                 "days": [0, 1, 2, 3, 4], "date": "", "snooze": 9, "sound": "alert",
                 "volume": 80, "fade": 10, "sunrise": 20, "light": ""}, **changes)


class RoomTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.sounds = Sounds(self.directory)
        self.addCleanup(self.sounds.close)
        self.sounds.enqueue = Mock()
        self.clock = Alarms(self.directory, self.sounds)
        self.now = datetime(2026, 12, 22, 7, 0).astimezone()

    def test_alarm_sunrise_snooze_and_restart(self):
        ha = Mock()
        self.clock.save([alarm(light="light.desk")])
        self.clock.update(self.now - timedelta(minutes=10), {})
        self.assertAlmostEqual(self.clock.sunrise, .5)
        self.clock.update(self.now, {"ha": ha})
        self.clock.update(self.now + timedelta(seconds=3), {"ha": ha})
        ha.submit.assert_called_once_with({"action": "ha.turn_on", "target": "light.desk"})
        self.sounds.enqueue.assert_called_once()
        action = self.sounds.enqueue.call_args.args[1]
        self.assertFalse(action["respect_quiet"])
        self.assertEqual(action["fade"], 10)
        self.clock.command("snooze", self.now, {})
        restored = Alarms(self.directory, self.sounds)
        restored.update(self.now + timedelta(minutes=8), {})
        self.assertIsNone(restored.ringing)
        self.assertTrue(restored.status()["next"].endswith("07:09"))
        due = self.now + timedelta(minutes=9)
        restored.update(due, {})
        self.assertTrue(restored.ringing)
        self.assertEqual(self.sounds.enqueue.call_count, 2)
        restored.command("stop", due, {})
        restored.update(due + timedelta(seconds=1), {})
        self.assertIsNone(restored.ringing)
        self.assertEqual(restored.upcoming[0], (self.now + timedelta(days=1)).timestamp())

    def test_toggle_only_changes_selected_alarm_and_preserves_last_occurrence(self):
        other = alarm(id="other", time="08:30")
        self.clock.save([alarm(), other])
        self.clock.update(self.now, {})
        self.clock.command("snooze", self.now, {})
        tag = self.clock.etag
        self.clock.toggle("wake")
        self.assertNotEqual(tag, self.clock.etag)
        restored = Alarms(self.directory, self.sounds)
        self.assertEqual(restored.items, [alarm(enabled=False), other])
        restored.toggle("wake")
        restored.update(self.now, {})
        self.assertFalse(restored.ringing)
        self.assertEqual(restored.status()["next"].split()[-1], "08:30")
        with self.assertRaises(ValueError):
            restored.toggle("missing")

    def test_swipes_are_fixed_even_on_empty_scenes(self):
        for gesture, action in [("left", "next"), ("right", "previous"), ("up", "brighter"), ("down", "dimmer")]:
            event = dict(x=0, y=.98, gesture=gesture)
            self.assertEqual(hit(Layout([]), event), {"action": action})
            with self.assertRaises(ValueError):
                validate_events({gesture: {"action": action}})
            with self.assertRaises(ValueError):
                hit(Layout([]), dict(event, y=float("nan")))

    def test_once_skip_and_unavailable_light(self):
        self.clock.save([alarm(date="2026-12-22", days=[], light="light.lamp"),
                         alarm(id="skip", time="07:01", days=[1])])
        self.clock.update(self.now, {})
        self.assertTrue(self.clock.ringing)
        self.assertIn("light", self.clock.error)
        self.clock.command("stop", self.now, {})
        self.clock.command("skip", self.now, {})
        restored = Alarms(self.directory, self.sounds)
        restored.update(self.now + timedelta(minutes=1), {})
        self.assertIsNone(restored.ringing)
        self.assertEqual(restored.upcoming[0], (self.now + timedelta(days=7, minutes=1)).timestamp())

    def test_reject_invalid_alarms_and_events(self):
        for a in [alarm(days=[]), alarm(time="25:00"), alarm(volume=True), alarm(sound="bad"),
                  alarm(light="lock.front"), alarm(snooze=0), alarm(days=[0, 0])]:
            with self.assertRaises(ValueError):
                self.clock.save([a])
        for event in [{"action": "ha.toggle", "target": "lock.front"},
                      {"action": "mqtt.publish", "target": "room/+", "payload": "ON"},
                      {"action": "toggle_alarm"}, {"action": "toggle_alarm", "target": ""},
                      {"action": "snooze", "target": "x"}, {"action": "next", "target": "x"}, {"action": "shell"}]:
            with self.assertRaises(ValueError):
                validate_events({"tap": event})
        with self.assertRaises(ValueError):
            configuration({**DEFAULTS, "mqtt": {"write": ["home/#"]}}, DEFAULTS)

    def test_hit_respects_order_visibility_and_gesture(self):
        lower = Window("time", "clock", 0, 0, 128, 128, events={"tap": {"action": "next"}})
        upper = Window("control", "button", 64, 0, 64, 64, events={"tap": {"action": "brighter"}})
        layout = Layout([lower, upper])
        event = {"x": .5, "y": .25, "gesture": "tap"}
        self.assertEqual(hit(layout, event), upper.events["tap"])
        self.assertIsNone(hit(layout, dict(event, gesture="hold")))
        upper.visible = False
        self.assertEqual(hit(layout, event), lower.events["tap"])
        with self.assertRaises(ValueError):
            hit(layout, dict(event, x=1))

    def test_fractional_edges_and_all_widgets(self):
        layout = Layout([Window(str(i), "date", i, 0, 1, 128,
                                settings={"background": "red", "format": ""}) for i in range(128)])
        frame = render(layout, self.now, 0, self.directory, output_size=(801, 481))
        self.assertEqual(frame.getcolors(), [(801 * 481, (255, 0, 0))])
        for name in MODULES:
            for size in [(800, 480), (480, 800)]:
                with self.subTest(name=name, size=size):
                    layer = Window(name, name, 0, 0, 128, 128)
                    frame = render(Layout([layer]), self.now, 0, self.directory, output_size=size)
                    self.assertEqual(frame.size, size)

    def test_life_reuses_panel_state(self):
        layout = Layout([Window("life", "life", 0, 0, 128, 128)])
        states = {}
        render(layout, self.now, 0, self.directory, layer_states=states)
        original = states["life"]
        render(layout, self.now, 0, self.directory, layer_states=states, output_size=(800, 480))
        self.assertIs(states["life"], original)
