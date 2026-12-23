import unittest
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from led_matrix.automations import Engine, matches, validate
from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.render import display_settings, render
from led_matrix.displays import resolved_layout


def local(text):
    return datetime.fromisoformat(text).astimezone()


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.now = local("2026-12-25T10:00")
        self.scenes = LayoutSets("A", {
            "A": Layout([Window("clock", "clock", 0, 0, 128, 40)]),
            "B": Layout([Window("display", "display", 0, 0, 128, 128,
                                settings={"mode": "lux", "pattern": "test white"})]),
            "Top": Layout([Window("clock", "ticker", 0, 0, 128, 10, content="Hello"),
                           Window("display", "display", 0, 0, 128, 128)]),
        })
        self.rule = {"name": "First", "while": {"calendar": {"from": "12-20", "to": "01-03"}},
                     "actions": [{"select_set": "B"}]}

    def engine(self, *rules):
        validate(list(rules), self.scenes)
        return Engine(list(rules))

    def test_calendar_boundaries(self):
        condition = self.rule["while"]
        for day in ("2026-12-20", "2027-01-03"):
            self.assertTrue(matches(condition, local(day), {}))
        self.assertFalse(matches(condition, local("2027-01-04"), {}))
        self.assertFalse(matches(condition, local("2026-12-19"), {}))
        overnight = {"calendar": {"weekdays": ["fri"], "start": "22:00", "end": "06:00"}}
        for moment, expected in [("25T21:59", False), ("25T22:00", True), ("26T05:59", True),
                                 ("26T06:00", False), ("26T23:00", False)]:
            self.assertEqual(matches(overnight, local("2026-12-" + moment), {}), expected)
        leap = {"calendar": {"from": "02-29"}}
        self.assertTrue(matches(leap, local("2028-02-29"), {}))
        self.assertFalse(matches(leap, local("2027-03-01"), {}))

    def test_calendar_event_recovers_remaining_time_then_expires(self):
        rule = {"name": "Once", "when": {"calendar": {"from": "2026-12-25", "at": "23:59:50"}},
                "duration": 30, "actions": [{"select_set": "B"}]}
        e = self.engine(rule)
        now = local("2026-12-26T00:00:02")
        r = e.resolve(self.scenes, now, 1)
        self.assertEqual(r.scene, "B")
        self.assertEqual(r.status["active"][0]["remaining"], 18)
        self.assertEqual(e.resolve(self.scenes, now, 19).scene, "A")
        self.assertEqual(e.resolve(self.scenes, local("2027-12-26T00:00:02"), 100).scene, "A")

    def test_state_transitions_snapshots_and_restart_duration(self):
        e = self.engine({"name": "Lamp", "when": {"state": "ha.light", "value": "on"},
                         "duration": 10, "actions": [{"select_set": "B"}]})
        for tick, value, snapshot, scene in [(0, "on", False, "A"), (1, "off", False, "A"),
                (2, "on", True, "A"), (3, "off", False, "A"), (4, "on", False, "B"),
                (5, "off", False, "B"), (8, "on", False, "B"), (16, "on", False, "B"),
                (18, "on", False, "A")]:
            e.update("ha.light", value, tick, snapshot=snapshot)
            self.assertEqual(e.resolve(self.scenes, self.now, tick).scene, scene)

    def test_missing_and_stale_values_are_not_false(self):
        c = {"all": [self.rule["while"], {"not": {"state": "mqtt.lamp", "value": False}},
                     {"any": [{"state": "lux", "op": "lt", "value": 20},
                              {"state": "away", "value": True}]}]}
        e = self.engine({**self.rule, "while": c})
        e.update("lux", 15.5, 0)
        self.assertEqual(e.resolve(self.scenes, self.now, 0).scene, "A")
        e.update("mqtt.lamp", True, 0, ttl=20, snapshot=True)
        self.assertEqual(e.resolve(self.scenes, self.now, 1).scene, "B")
        self.assertEqual(e.resolve(self.scenes, self.now, 20).scene, "A")

    def test_priority_per_property_and_overlay_isolation(self):
        before = deepcopy(self.scenes)
        a = {**self.rule, "priority": 60, "actions": [
            {"set": "A", "layer": "clock", "settings": {"format": "%H"}},
            {"brightness": 20}, {"overlay": "Top"}]}
        b = {**self.rule, "name": "Second", "priority": 20, "actions": [
            {"set": "A", "layer": "clock", "visible": False, "settings": {"format": "%M"}},
            {"brightness": 10}]}
        e = self.engine(a, b)
        result = e.resolve(self.scenes, self.now, 0)
        layout = result.layout
        self.assertFalse(layout.windows[0].visible)
        self.assertEqual(layout.windows[0].settings["format"], "%H")
        self.assertEqual(result.brightness, 20)
        self.assertEqual(len(layout.windows), 2)
        self.assertEqual(layout.windows[-1].content, "Hello")
        self.assertEqual(len({w.id for w in layout.windows}), 2)
        self.assertEqual(self.scenes, before)
        self.assertIs(e.resolve(self.scenes, local("2027-01-04"), 1).layout, self.scenes.layouts["A"])

    def test_manual_selection_only_masks_set(self):
        e = self.engine(self.rule, {**self.rule, "name": "Cinema", "actions": [{"brightness": 10}]})
        result = e.resolve(self.scenes, self.now, 0, "A")
        self.assertEqual(result.status["automatic_set"], "B")
        self.assertEqual(result.scene, "A")
        self.assertEqual(result.brightness, 10)
        result = e.resolve(self.scenes, self.now, 1)
        layout = resolved_layout(result.layout, display_settings(result.layout), result.brightness)
        self.assertEqual(render(layout, self.now, 0, Path(".")).getpixel((0, 0)), (25, 25, 25))
        self.assertEqual(display_settings(self.scenes.layouts["B"])["mode"], "lux")

    def test_reject_invalid_settings_and_triggers(self):
        for patch in [{"actions": [{"brightness": True}]}, {"actions": [{"overlay": "missing"}]},
                      {"actions": [{"set": "B", "layer": "display", "settings": {"lux_file": "bad"}}]},
                      {"actions": [{"set": "A", "layer": "clock", "settings": {"size": -1}}]},
                      {"while": {"calendar": {"from": "02-30"}}}, {"while": {"calendar": {"start": "23:00"}}},
                      {"while": {"state": "lux", "op": "gt", "value": "20"}}, {"duration": 0}]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.engine({**self.rule, **patch})

    def test_equal_priority_uses_last_action_and_reports_owner(self):
        other = {**self.rule, "name": "Later", "actions": [{"select_set": "A"}, {"brightness": 12}]}
        result = self.engine(self.rule, other).resolve(self.scenes, self.now, 0)
        self.assertEqual(result.status["sources"], {"Set": "Later", "Brightness": "Later"})
        self.assertEqual(result.scene, "A")

    def test_independent_edits_preserve_pending_event(self):
        event = {"name": "Door", "when": {"state": "open", "value": True}, "duration": 30,
                 "actions": [{"select_set": "B"}]}
        e = self.engine(event)
        e.update("open", False, 0)
        e.resolve(self.scenes, self.now, 0)
        e.update("open", True, 1)
        self.assertEqual(e.resolve(self.scenes, self.now, 1).scene, "B")
        e = e.reconfigure([event, dict(self.rule, enabled=False)])
        self.assertEqual(e.resolve(self.scenes, self.now, 2).scene, "B")
        self.assertEqual(e.resolve(self.scenes, self.now, 31).scene, "A")

    def test_ticker_binding_changes_and_falls_back_without_modifying_layout(self):
        e = self.engine({**self.rule, "actions": [{"select_set": "Top"},
                         {"set": "Top", "layer": "clock", "content_source": "mqtt.solar"}]})
        for value, expected in [(0, "0"), ("a\nb", "a b"), (320, "320"), (None, "Hello")]:
            e.update("mqtt.solar", value, 0)
            layout = e.resolve(self.scenes, self.now, 0).layout
            self.assertEqual(layout.windows[0].content, expected)
        self.assertEqual(self.scenes.layouts["Top"].windows[0].content, "Hello")

    def test_only_live_matching_mqtt_messages_restart_message_timer(self):
        e = self.engine({"name": "Bell", "when": {"state": "mqtt.bell", "message": True, "value": "ring"},
                         "duration": 10, "actions": [{"select_set": "B"}]})
        e.update("mqtt.bell", "ring", 0, message=True, snapshot=True)
        self.assertEqual(e.resolve(self.scenes, self.now, 0).scene, "A")
        for tick in (1, 8):
            e.update("mqtt.bell", "ring", tick, message=True)
            self.assertEqual(e.resolve(self.scenes, self.now, tick).scene, "B")
        self.assertEqual(e.resolve(self.scenes, self.now, 16).scene, "B")
        self.assertEqual(e.resolve(self.scenes, self.now, 18).scene, "A")

    def test_live_overlay_changes_on_any_scene_and_disappears_when_unavailable(self):
        key = "mqtt.psmqtt/servi64/sensors_temperatures/cpu_thermal"
        rule = {"name": "CPU", "while": {"state": key, "op": "available"},
                "actions": [{"overlay_source": key, "prefix": "CPU ", "suffix": " °C", "decimals": 1}]}
        engine = self.engine(rule)
        engine.update("power", True, 0)
        for value, expected in [(49.66, "CPU 49.7 °C"), (0, "CPU 0.0 °C")]:
            engine.update(key, value, 0)
            for scene in ("A", "Top"):
                result = engine.resolve(self.scenes, self.now, 0, scene)
                self.assertEqual(result.layout.windows[-1].content, expected)
                self.assertEqual(result.layout.windows[-1].y, 111)
                frame = render(result.layout, self.now, 0, Path("."))
                self.assertTrue(frame.crop((0, 111, 128, 128)).getbbox())
        engine.update(key, None, 1)
        self.assertEqual(engine.resolve(self.scenes, self.now, 1).layout, self.scenes.layouts["A"])

    def test_changed_fires_in_both_directions_only_for_live_values(self):
        for key in ("ha.light.hall", "mqtt.sensor::level"):
            rule = {"name": "Change", "when": {"state": key, "op": "changed"},
                    "duration": 5, "actions": [{"select_set": "B"}]}
            e = self.engine(rule)

            def read(tick, value, **options):
                e.update(key, value, tick, **options)
                return e.resolve(self.scenes, self.now, tick).scene

            self.assertEqual(read(0, "off"), "A")
            self.assertEqual(read(1, "on"), "B")
            self.assertEqual(read(4, "off"), "B")
            self.assertEqual(read(8, "off", message=True), "B")
            self.assertEqual(e.resolve(self.scenes, self.now, 9).scene, "A")
            self.assertEqual(read(10, "on", snapshot=True), "A")
            self.assertEqual(read(11, None), "A")
            self.assertEqual(read(12, 0, ttl=1), "A")
            self.assertEqual(read(14, 1), "A")
            self.assertEqual(read(15, 1.0), "A")
            e.prime(self.now, 15)
            self.assertEqual(read(16, True), "B")

    def test_changed_requires_an_event_without_value_or_message(self):
        condition = {"state": "mqtt.light", "op": "changed"}
        with self.assertRaises(ValueError):
            self.engine({**self.rule, "while": condition})
        for extra in ({"message": True}, {"value": "on"}, {"state": "power"}):
            with self.assertRaises(ValueError):
                self.engine({"name": "Bad", "when": {**condition, **extra}, "duration": 1,
                             "actions": [{"brightness": 10}]})

    def test_custom_overlay_boxes_priority_timeout_and_fallback(self):
        low = {"name": "Label", "while": {"state": "power", "value": True}, "actions": [
            {"overlay_text": "Left", "box": [0, 20, 64, 18]},
            {"overlay_text": "Right", "box": [64, 20, 64, 18]}]}
        high = {**low, "name": "Sensor", "priority": 70, "actions": [
            {"overlay_source": "mqtt.temp", "max_age": 10, "box": [0, 20, 64, 18],
             "appearance": {"color": "#aaffaa", "opacity": 60}}]}
        e = self.engine(high, low)
        e.update("power", True, 0)
        e.update("mqtt.temp", 15, 0)
        windows = e.resolve(self.scenes, self.now, 9).layout.windows
        self.assertEqual([w.content for w in windows[-2:]], ["Right", "15"])
        self.assertEqual(windows[-1].settings["opacity"], 60)
        self.assertEqual(windows[-1].x, 0)
        windows = e.resolve(self.scenes, self.now, 10).layout.windows
        self.assertEqual([w.content for w in windows[-2:]], ["Left", "Right"])

    def test_overlay_input_validation(self):
        for fields in [{"box": [0, 0, 0, 5]}, {"box": [120, 0, 9, 20]},
                       {"appearance": {"font": "/tmp/file"}}, {"appearance": {"opacity": 101}},
                       {"appearance": {"size": True}}, {"appearance": {"color": "oops"}}]:
            with self.assertRaises(ValueError):
                self.engine({**self.rule, "actions": [{"overlay_text": "test", **fields}]})

    def test_sunrise_event_offset_night_and_polar_day(self):
        from datetime import date, timedelta
        from led_matrix.solar import crossings
        day = date(2026, 3, 21)
        times = dict(crossings(day, "0,0"))
        self.assertIn("sunrise", times)
        self.assertIn("sunset", times)
        rise = datetime.fromtimestamp(times["sunrise"]).astimezone()
        at = rise - timedelta(minutes=30)
        sun = {"phase": "sunrise", "offset": -30, "location": "0,0"}
        event = {"name": "Dawn", "when": {"sun": sun}, "duration": 10, "actions": [{"select_set": "B"}]}
        e = self.engine(event)
        self.assertEqual(e.resolve(self.scenes, at - timedelta(seconds=1), 0).scene, "A")
        self.assertEqual(e.resolve(self.scenes, at, 1).scene, "B")
        self.assertEqual(e.resolve(self.scenes, at + timedelta(seconds=10), 11).scene, "A")
        night = {"sun": {**sun, "phase": "night"}}
        self.assertTrue(matches(night, at - timedelta(minutes=2), {}))
        self.assertFalse(matches(night, at + timedelta(minutes=2), {}))
        self.assertFalse(crossings(date(2026, 6, 21), "89,0"))
        with self.assertRaises(ValueError):
            self.engine({**event, "when": {"sun": {**sun, "offset": 721}}})

    def test_formula_template_and_static_text(self):
        action = {"overlay_source": "power", "formula": "(value - 32) * 5 / 9", "decimals": 1,
                  "template": "{raw} F = {value} °C at {time}"}
        e = self.engine({**self.rule, "actions": [action, {"overlay_text": "Tür ist offen", "position": "top"}]})
        e.update("power", 68, 0)
        windows = e.resolve(self.scenes, self.now, 0).layout.windows
        self.assertEqual(windows[-2].content, "68 F = 20.0 °C at 10:00")
        self.assertEqual(windows[-1].content, "Tür ist offen")
        e.update("power", "bad", 1)
        self.assertEqual(len(e.resolve(self.scenes, self.now, 1).layout.windows), 2)
        for formula in ("open('x')", "value.__class__", "value ** 8", "value[0]", "a+b"):
            with self.assertRaises(ValueError):
                self.engine({**self.rule, "actions": [{**action, "formula": formula}]})
        bad = self.engine({**self.rule, "actions": [{**action, "formula": "value / 0"}]})
        bad.update("power", 1, 0)
        self.assertEqual(bad.resolve(self.scenes, self.now, 0).layout, self.scenes.layouts["A"])

    def test_overlay_effects_on_native_frames(self):
        from datetime import timedelta
        for effect in ("Fade", "Slide"):
            a = {"overlay_text": "Door", "icon": "Door", "transition": effect, "animation": "Pulse"}
            e = self.engine({**self.rule, "actions": [a]})
            layout = e.resolve(self.scenes, self.now, 0).layout
            def pixels(sec):
                return render(layout, self.now + timedelta(seconds=sec), sec, Path(".")).crop((0,111,128,128))
            self.assertIsNone(pixels(0).getbbox())
            self.assertIsNotNone(pixels(.4).crop((0, 0, 14, 17)).getbbox())
            self.assertNotEqual(pixels(.4).tobytes(), pixels(.8).tobytes())

    def test_view_metadata_does_not_change_runtime_order_or_interrupt_events(self):
        first = dict(self.rule, order=1, group="Bedroom")
        second = dict(first, order=0, name="Second", actions=[{"select_set": "A"}])
        self.assertEqual(self.engine(first, second).resolve(self.scenes, self.now, 0).scene, "A")
        for bad in [{"group": " "}, {"order": -1}, {"group": 1}, {"order": True}, {"queue": True}]:
            with self.assertRaises(ValueError):
                self.engine({**first, **bad})

    def test_queued_overlays_keep_full_duration_and_survive_regrouping(self):
        a = {"name": "A", "when": {"state": "mqtt.door", "op": "changed"}, "queue": True,
             "actions": [{"overlay_text": "Door"}], "duration": 3}
        b = dict(a, name="B", priority=90, actions=[{"overlay_text": "Bell"}])
        engine = self.engine(a, b)
        engine.update("mqtt.door", "off", 0)
        engine.update("mqtt.door", "on", 1)
        result = engine.resolve(self.scenes, self.now, 1)
        self.assertEqual(result.status["queued"], ["A"])
        self.assertEqual(result.layout.windows[-1].content, "Bell")
        engine = engine.reconfigure([dict(a, order=1, group="Test"), dict(b, order=0)])
        self.assertEqual(engine.resolve(self.scenes, self.now, 2).status["active"][0]["remaining"], 2)
        result = engine.resolve(self.scenes, self.now, 4)
        self.assertEqual(result.layout.windows[-1].content, "Door")
        self.assertEqual(result.status["active"][0]["remaining"], 3)
        self.assertFalse(engine.resolve(self.scenes, self.now, 7).status["active"])
        with self.assertRaises(ValueError):
            self.engine(dict(a, actions=[{"select_set": "B"}]))

    def test_state_exit_releases_overlay_after_transition(self):
        from datetime import timedelta
        e = self.engine({
            "name": "Door", "while": {"state": "door", "value": "on"},
            "actions": [{"overlay_text": "Open", "transition": "Fade"}]})
        e.update("door", "on", 0)
        e.resolve(self.scenes, self.now, 0)
        e.update("door", "off", 1)
        result = e.resolve(self.scenes, self.now + timedelta(seconds=1), 1)
        self.assertFalse(result.status["active"])
        self.assertEqual(result.layout.windows[-1].content, "Open")
        self.assertEqual(e.resolve(self.scenes, self.now + timedelta(seconds=2), 2).layout,
                         self.scenes.layouts["A"])

    def test_sources_formats_and_expiry(self):
        action = {"overlay_source": "mqtt.room", "sources": ["ha.sensor.outside"], "max_age": 10,
                  "template": "Room {value}\nOutside {value2}", "formula": "value / 1000", "decimals": 1,
                  "formats": [{"op": ">=", "value": "24", "color": "#ffaa00"},
                              {"op": ">=", "value": "26", "color": "#ff0000", "text": "Hot"}]}
        e = self.engine(dict(self.rule, actions=[action]))
        e.update("ha.sensor.outside", 12, 0)
        e.update("mqtt.room", 24500, 2)
        w = e.resolve(self.scenes, self.now, 3).layout.windows[-1]
        self.assertEqual(w.content, "Room 24.5\nOutside 12.0")
        self.assertEqual(w.settings["color"], "#ffaa00")
        e.update("mqtt.room", 27000, 4)
        w = e.resolve(self.scenes, self.now, 10).layout.windows[-1]
        self.assertEqual(w.content, "Room Hot\nOutside –")
        self.assertEqual(w.settings["color"], "#ff0000")
        self.assertEqual(e.resolve(self.scenes, self.now, 14).layout, self.scenes.layouts["A"])
        self.assertNotIn("appearance", action)

    def test_meter_pixels_and_trend_limit(self):
        for kind in ("Bar", "Battery", "Trend"):
            a = {"overlay_source": "mqtt.level", "box": [0, 80, 128, 48], "design": "Battery",
                 "meter": {"kind": kind, "min": 0, "max": 100}, "fit": True,
                 "template": "Battery\n{value} %", "formats": [{"op": "=", "value": "50", "text": "Half"}]}
            e = self.engine(dict(self.rule, actions=[a]))
            for i in range(51):
                e.update("mqtt.level", i, i)
            result = e.resolve(self.scenes, self.now, 51)
            w = result.layout.windows[-1]
            self.assertEqual(w.content, "Battery\nHalf %")
            self.assertEqual(w.effects["level"], .5)
            if kind == "Trend":
                self.assertEqual(len(w.effects["trend"]), 32)
            frame = render(result.layout, self.now, 0, Path("."), native=True)
            self.assertTrue(frame.crop((0, 120, 128, 128)).getbbox())
            self.assertTrue(frame.crop((0, 80, 128, 96)).getbbox())
            self.assertTrue(frame.crop((0, 102, 128, 116)).getbbox())

    def test_custom_sprite_and_blink(self):
        from datetime import timedelta
        a = {"overlay_text": "Door", "animation": "Blink", "pixels": "ff0000ff"*256 + "00ff00ff"*256}
        e = self.engine(dict(self.rule, actions=[a]))
        layout = e.resolve(self.scenes, self.now, 0).layout
        def pixel(t):
            return render(layout, self.now + timedelta(seconds=t), t, Path("."), native=True).getpixel((5, 120))
        self.assertEqual(pixel(0), (255, 0, 0))
        self.assertEqual(pixel(.3), (0, 255, 0))
        self.assertEqual(pixel(.7), (0, 0, 0))

    def test_format_validation(self):
        for fields in [{"pixels": "abcd"}, {"formats": [{"op": ">=", "value": "on"}]},
                       {"meter": {"kind": "Bar", "min": 1, "max": 1}}, {"template": "{value2}"},
                       {"sources": ["a"]*4, "template": "{value}"}, {"fit": 1}, {"design": " "}]:
            with self.assertRaises(ValueError):
                self.engine(dict(self.rule, actions=[{"overlay_source": "power", **fields}]))
