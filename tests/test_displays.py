"""Device settings belong to a physical panel across scenes, sessions and servers."""

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from led_matrix.displays import Displays, LOCAL, migrate, resolved_layout
from led_matrix.hardware import panel_rotation
from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.native import NativeServer
from led_matrix.receiver import Receiver
from led_matrix.registry import MODULES
from led_matrix.render import render
from ledi_client.display import logical_point
from ledi_client.link import Link, cache_directory, prepare
from ledi_client.scene import Scene


class DisplayTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, LEDI_ROOM_ID="", LEDI_DISPLAYS_FILE=str(self.root / "displays.json"))
        env.start()
        self.addCleanup(env.stop)
        self.now = datetime.now().astimezone()
        self.size = (800, 480)

    def test_existing_receiver_keeps_rotation_and_discards_per_set_curves(self):
        def legacy(**settings):
            return Layout([Window("display", "display", 0, 0, 128, 128, settings=settings)])
        scenes = LayoutSets("A", {
            "A": legacy(mode="lux", rotation="270", lux_curve=[[1, 12]], saturation=135),
            "B": legacy(mode="lux", rotation="270", lux_curve=[[1, 23]], contrast=80),
        })
        scenes.save(self.root / "layout.json")
        with Receiver(self.root, 0) as server:
            self.assertEqual(server.snapshot()["windows"], [])
            self.assertEqual(server.snapshot()["output"], {"saturation": 135})
            self.assertEqual(server.snapshot()["sets"]["B"]["output"], {"contrast": 80})
            self.assertEqual(LayoutSets.load(self.root / "layout.before-displays.json", MODULES), scenes)
            self.assertEqual(server.displays.settings(), {"rotation": "270"})
            for name in ("A", "B"):
                server.select_manual(name)
                self.assertEqual(panel_rotation(server.layout), "270")
                frame = render(server.layout, self.now, 0, self.root, ambient_lux=1)
                self.assertEqual(frame.info["brightness"]["current"], 100)
            profile = server.displays.read()[LOCAL]
            server.displays.update(LOCAL, change=dict(profile, settings={"rotation": "90", "brightness": 52}))
        with Receiver(self.root, 0) as server:
            self.assertEqual(panel_rotation(server.layout), "90")
            self.assertEqual(server.displays.settings()["brightness"], 52)
            self.assertEqual(server.snapshot()["windows"], [])

    def test_room_and_mirror_share_one_profile_and_conflicting_updates_are_rejected(self):
        matrix = Displays(self.root)
        scenes = LayoutSets.load(Path("deploy/room.json"), MODULES)
        matrix.initialize(scenes)
        matrix.update("wecki", size=self.size)
        stale = matrix.read()["wecki"]
        with patch.dict(os.environ, LEDI_ROOM_ID="wecki"):
            room = Displays(self.root)
            room.initialize(scenes)
            change = dict(stale, settings=dict(rotation="90", brightness=60))
            self.assertTrue(room.update("wecki", change=change))
        self.assertFalse(matrix.update("wecki", change=stale))
        self.assertEqual(matrix.read(True)["wecki"]["settings"], room.settings())
        self.assertEqual(matrix.settings(), {})
        night = resolved_layout(scenes.layouts["Night"], room.settings())
        self.assertEqual(render(night, self.now, 0, self.root).info["brightness"]["current"], 15)
        self.assertEqual(panel_rotation(night), "90")
        with self.assertRaises(ValueError):
            matrix.update("wecki", change=dict(matrix.read()["wecki"], settings={"lux_file": "/etc/hosts"}))

    def test_legacy_night_and_device_separation(self):
        legacy = LayoutSets("Day", {"Day": Layout([]), "Night": Layout([
            Window("display", "display", 0, 0, 128, 128, settings={"brightness": 25})])})
        clean, device = migrate(legacy)
        self.assertEqual((clean.layouts["Night"].output, device), ({}, {}))
        with self.assertRaises(ValueError):
            Layout.from_dict({"windows": [], "output": {"rotation": "90"}}, MODULES)

    def test_power_and_feedback_stay_on_the_originating_display(self):
        window = Window("time", "clock", 0, 0, 128, 128, events={
            "tap": {"action": "power"}, "down": {"action": "dimmer"}})
        Layout([window]).save(self.root / "layout.json")
        with Receiver(self.root, 0, input_options={"brightness_step": 17}) as server:
            displays = server.displays
            displays.update("wecki", size=self.size)
            displays.update("other", size=self.size)
            server.press("power", "esp32")
            self.assertFalse(server.power)
            self.assertEqual(server.feedback_for(LOCAL), "Display off")
            self.assertIsNone(server.feedback_for("wecki"))

            def touch(gesture):
                data = dict(scene=server.scene, etag=server.etag, event=dict(gesture=gesture, x=.5, y=.5))
                self.assertTrue(server.interact("touch", data, device="wecki"))

            touch("down")
            self.assertFalse(server.power)
            self.assertEqual(server.feedback_for("wecki"), "Brightness 95%")
            self.assertEqual(server.feedback_for(LOCAL), "Display off")
            self.assertEqual(len(server.events), 1)
            self.assertIsNone(server.brightness_override)
            touch("tap")
            self.assertFalse(displays.read()["wecki"]["power"])
            self.assertTrue(displays.read()["other"]["power"])
            self.assertIsNone(server.feedback_for("other"))
            touch("down")  # First touch only wakes the target.
            self.assertTrue(displays.read()["wecki"]["power"])
            self.assertEqual(displays.read()["wecki"]["settings"]["brightness"], 95)
            self.assertFalse(server.power)
            with patch("led_matrix.receiver.time.monotonic", return_value=float("inf")):
                self.assertIsNone(server.feedback_for("wecki"))

        with Receiver(self.root, 0) as server:
            self.assertFalse(server.power)
            self.assertIsNone(server.feedback_for(LOCAL))
            self.assertTrue(server.displays.read()["wecki"]["power"])

    def test_room_power_and_hardware_are_isolated(self):
        with Receiver(self.root, 0) as matrix, patch.dict(os.environ, LEDI_ROOM_ID="wecki"):
            with Receiver(self.root / "room", 0, hardware=object(), input_options={"esp32_port": "auto"}) as room:
                self.assertIsNone(room.hardware)
                self.assertEqual(room.input_options, {})
                room.set_lux(800)
                room.press("power", "ir")
                room.press("dimmer", "esp32")
                self.assertTrue(room.power)
                self.assertIsNone(room.lux)
                self.assertIsNone(room.brightness_override)
                room.press("power", "editor")
                self.assertFalse(room.power)
                self.assertFalse(matrix.displays.read(True)["wecki"]["power"])
                self.assertTrue(matrix.input_status()["power"])
                matrix.displays.update("wecki", toggle=True)
                room.displays.read(True)
                self.assertTrue(room.input_status()["power"])
                self.assertTrue(room.engine.values(0)["power"])

    def test_room_reads_only_its_client_and_expires_stale_samples(self):
        with Receiver(self.root, 0) as matrix, patch.dict(os.environ, LEDI_ROOM_ID="wecki"):
            matrix.set_lux(800)
            matrix.system_monitor.snapshot["temperature_c"] = 49
            room_path = self.root / "room"
            room_path.mkdir()
            (room_path / "ambient-lux.txt").write_text("999")
            with Receiver(room_path, 0) as room:
                native = NativeServer(matrix, None)
                profile = room.displays.read()["wecki"]
                room.displays.update("wecki", change=dict(profile, settings={"mode": "lux"}))
                room.save_rules([{"name": "Dark", "while": {"state": "lux", "op": "lt", "value": 10},
                                  "actions": [{"brightness": 12}]}])
                self.assertIsNone(room.input_status()["brightness"]["current"])
                self.assertIsNone(room.effective().brightness)
                self.assertIsNone(render(room.layout, self.now, 0, room_path).info["brightness"]["lux"])
                matrix.displays.update("other", size=self.size)
                native.report("other", "Mirror", "A", dict(brightness=99, lux=700))
                self.assertIsNone(room.system_monitor)
                sample = dict(brightness=22.5, target=30, brightness_source="lux", lux=0,
                              system={"temperature_c": 37.5, "disk_free_gb": 22.47})
                for source in ("Mirror", "Room"):
                    native.report("wecki", source, "A", sample)
                    room.next_sample = 0
                    state = room.input_status()
                    self.assertEqual(state["display"], "wecki")
                    self.assertEqual(state["system"]["temperature_c"], 37.5)
                    self.assertEqual(matrix.input_status()["system"]["temperature_c"], 49)
                    self.assertEqual(state["lux"], 0)
                    self.assertEqual(state["brightness"], dict(current=22.5, target=30, source="lux", lux=0))
                    self.assertEqual(room.engine.values(0)["brightness"], 22.5)
                    self.assertEqual(room.effective().brightness, 12)
                    self.assertEqual(matrix.input_status()["lux"], 800)
                    self.assertEqual(matrix.engine.values(0)["lux"], 800)
                for invalid in (dict(lux=True), dict(lux=-1), dict(target=120), dict(brightness=float("nan"))):
                    native.report("wecki", "Mirror", "A", {**sample, **invalid})
                live = room.displays.status("wecki")
                self.assertEqual(live["source"], "Room")
                self.assertNotIn("lux", room.displays.read()["wecki"])
                with patch("led_matrix.displays.time.time", return_value=live["updated"] + 7):
                    room.next_sample = 0
                    state = room.input_status()
                    self.assertIsNone(state["lux"])
                    self.assertEqual(state["brightness"]["source"], "offline")
                    self.assertTrue(all(v is None for v in state["system"].values()))
                    self.assertIsNone(room.engine.values(0)["brightness"])
                    self.assertIsNone(room.effective().brightness)
                    self.assertIsNone(room.displays.status("wecki"))

    def test_matrix_lux_file_is_available_in_manual_mode_and_esp32_wins(self):
        (self.root / "ambient-lux.txt").write_text("4.5")
        with Receiver(self.root, 0, initial_path=Path("deploy/room.json")) as server:
            self.assertEqual(server.input_status()["lux"], 4.5)
            server.press("auto_brightness", "ir")
            image = render(server.layout, self.now, 0, server.frame_directory)
            self.assertEqual(image.info["brightness"]["lux"], 4.5)
            server.set_lux(0)
            self.assertEqual(server.input_status()["lux"], 0)
            server.set_lux(None)
            self.assertEqual(server.engine.values(0)["lux"], 4.5)

    def test_native_power_is_independent_even_when_following_brightness(self):
        layout = resolved_layout(Layout([]), {"brightness": 80}, override=12)
        server = NativeServer(SimpleNamespace(server_port=8765), None)
        server.frame = layout, "A", "1", self.root, self.now, 0, {}, {}, 12
        for modern in (False, True):
            record = {"settings": {}, "follow": True, "power": False}
            config, state, _ = server.messages(self.size, record, modern, "Display off")
            self.assertEqual(config["windows"], [])
            self.assertFalse(state["power"])
            self.assertEqual(state["brightness"], 12)
            self.assertEqual(state["feedback"], "Display off")
            record.update(follow=False, power=True)
            _, state, _ = server.messages(self.size, record, modern)
            self.assertTrue(state["power"])
            self.assertIsNone(state["feedback"])
            self.assertNotIn("override", state)
            self.assertEqual(state["brightness"], 100)

    def test_native_client_uses_own_lux_and_inverse_touch_on_rectangular_panel(self):
        layout = resolved_layout(Layout([], {"factor": 50}), {"pattern": "test red", "rotation": "270"})
        server = NativeServer(SimpleNamespace(server_port=8765), None)
        server.frame = layout, "A", "1", self.root, self.now, 0, {}, {}, 7
        record = {"settings": {"rotation": "90", "mode": "lux", "lux_curve": [[1, 40]]}, "follow": False, "power": True}
        config, state, _ = server.messages(self.size, record, True)
        self.assertEqual(config["windows"], [])
        self.assertNotIn("test red", json.dumps(config))
        directory = self.root / "mirror"
        directory.mkdir()
        (self.root / "ambient-lux.txt").write_text("1")
        scene = Scene(directory, self.size)
        self.addCleanup(scene.audio.close)
        scene.apply((config, prepare(config, directory, "localhost"), state, {}, {}))
        self.assertEqual(scene.draw(self.now, 0).size, (480, 800))
        self.assertEqual(scene.telemetry, {"brightness": 20, "target": 20, "brightness_source": "lux", "lux": 1, "system": None})
        record["follow"] = True
        config, state, _ = server.messages(self.size, record, True)
        scene.apply((config, prepare(config, directory, "localhost"), state, {}, {}))
        scene.draw(self.now, 1)
        self.assertEqual(scene.telemetry["brightness"], 7)
        self.assertEqual(scene.telemetry["brightness_source"], "matrix")
        self.assertEqual(scene.telemetry["lux"], 1)
        (self.root / "ambient-lux.txt").write_text("0")
        self.assertIsNone(scene.draw(self.now + timedelta(seconds=2), 2))
        self.assertEqual(scene.telemetry["lux"], 0)
        self.assertEqual(scene.telemetry["brightness"], 7)
        (self.root / "ambient-lux.txt").write_text("nan")
        scene.draw(self.now + timedelta(seconds=3), 3)
        self.assertIsNone(scene.telemetry["lux"])
        for degrees in (0, 90, 180, 270):
            point = (33, 75)
            size = self.size[::-1] if degrees % 180 else self.size
            image = Image.new("L", size)
            image.putpixel(point, 255)
            actual = image.rotate(-degrees, expand=True).getbbox()[:2]
            self.assertEqual(logical_point(actual, self.size, degrees), point)

    def test_source_redirect_and_offline_restart_keep_separate_scene_caches(self):
        entry = "ws://localhost:8767"
        directory = cache_directory(self.root, entry, "wecki")
        directory.mkdir()

        def client():
            return Link(entry, "wecki", self.size, directory, self.root / "device.json")

        link = client()
        config = dict(device={"rotation": "90"}, follow=True, windows=[], scene="A", room=False)
        state = dict(weather=[], power=False)
        link.publish(config, Layout([]), state)
        for port in (0, -1, 65536, True, "ws://other:8768"):
            with self.assertRaises(ValueError):
                link.select_port(port)
        ws = Mock()
        ws.recv.return_value = json.dumps(dict(type="SOURCE", port=8768))
        link.select_port(link.session(ws))
        self.assertEqual(link.url, "ws://localhost:8768")
        self.assertEqual(link.output[0], directory)
        self.assertFalse(link.scene[0]["room"])
        link.publish(dict(config, scene="B", room=True), Layout([]), state)
        self.assertNotEqual(link.output[0], directory)
        self.assertEqual(json.loads((directory / "last.json").read_text())["config"]["scene"], "A")
        with patch("ledi_client.link.Thread.start"):
            offline = client()
            offline.start()
        self.assertEqual(offline.url, link.url)
        self.assertEqual(offline.scene[0]["scene"], "B")
        self.assertEqual(offline.scene[0]["device"], config["device"])
        self.assertFalse(offline.scene[2]["power"])
        offline.select_port(8767)
        self.assertEqual(offline.directory, directory)

    def test_room_and_mirror_redirect_only_the_matching_client(self):
        with Receiver(self.root, 0) as matrix, patch.dict(os.environ, LEDI_ROOM_ID="wecki"):
            with Receiver(self.root / "room", 0) as room:
                matrix.displays.update(LOCAL, ws_port=18937)
                room.displays.update("wecki", ws_port=18938, connected="Room")
                profile = matrix.displays.public()["devices"]["wecki"]
                self.assertEqual(profile["source"], "Room")
                for receiver, target in ((matrix, 18938), (room, 18937)):
                    server = NativeServer(receiver, receiver.displays.room)
                    server.frame = Mock()
                    ws = Mock()
                    ws.recv.return_value = json.dumps(dict(type="HELLO", version=1, id="wecki", switch=True,
                                                           width=800, height=480))
                    server.handle(ws)
                    self.assertEqual(json.loads(ws.send.call_args.args[0]), dict(type="SOURCE", port=target))
                    if receiver is matrix:
                        room.displays.update("wecki", change=dict(revision=profile["revision"], source="Mirror"))
                ws = Mock()
                ws.recv.return_value = json.dumps(dict(type="HELLO", version=1, id="other", switch=True,
                                                       width=800, height=480))
                server.handle(ws)
                ws.close.assert_called_once()
                ws.send.assert_not_called()

    def test_offline_profile_is_shared_but_layout_is_per_endpoint(self):
        def client(name):
            path = self.root / name
            path.mkdir(exist_ok=True)
            return Link("ws://localhost", "wecki", self.size, path, self.root / "device.json")

        for mode, angle in [("room", "90"), ("mirror", "180")]:
            config = dict(device={"rotation": angle}, windows=[], scene=mode, room=mode == "room")
            client(mode).publish(config, Layout([]), {"weather": [], "power": mode == "room", "feedback": "On"})
        with patch("ledi_client.link.Thread.start"):
            offline = client("room")
            offline.start()
        self.assertEqual(offline.scene[0]["device"]["rotation"], "180")
        self.assertEqual(offline.scene[0]["scene"], "room")
        self.assertFalse(offline.scene[2]["power"])
        self.assertIsNone(offline.scene[2]["feedback"])
