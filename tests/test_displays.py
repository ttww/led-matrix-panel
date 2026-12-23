"""Device settings belong to a physical panel across scenes, sessions and servers."""

from datetime import datetime
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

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
from ledi_client.link import Link, prepare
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

    def test_native_client_uses_own_lux_and_inverse_touch_on_rectangular_panel(self):
        layout = resolved_layout(Layout([], {"factor": 50}), {"pattern": "test red", "rotation": "270"})
        server = NativeServer(SimpleNamespace(server_port=8765), None)
        server.frame = layout, "A", "1", self.root, self.now, 0, {}, {}, True, 7, {}, None
        record = {"settings": {"rotation": "90", "mode": "lux", "lux_curve": [[1, 40]]}, "follow": False}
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
        self.assertEqual(scene.telemetry, {"brightness": 20, "lux": 1})
        record["follow"] = True
        config, state, _ = server.messages(self.size, record, True)
        scene.apply((config, prepare(config, directory, "localhost"), state, {}, {}))
        scene.draw(self.now, 1)
        self.assertEqual(scene.telemetry["brightness"], 7)
        for degrees in (0, 90, 180, 270):
            point = (33, 75)
            size = self.size[::-1] if degrees % 180 else self.size
            image = Image.new("L", size)
            image.putpixel(point, 255)
            actual = image.rotate(-degrees, expand=True).getbbox()[:2]
            self.assertEqual(logical_point(actual, self.size, degrees), point)

    def test_offline_profile_is_shared_but_layout_is_per_endpoint(self):
        def client(name):
            path = self.root / name
            path.mkdir(exist_ok=True)
            return Link("ws://localhost", "wecki", self.size, path, self.root / "device.json")

        for mode, angle in [("room", "90"), ("mirror", "180")]:
            config = dict(device={"rotation": angle}, windows=[], scene=mode, room=mode == "room")
            client(mode).publish(config, Layout([]), {"weather": []})
        with patch("ledi_client.link.Thread.start"):
            offline = client("room")
            offline.start()
        self.assertEqual(offline.scene[0]["device"]["rotation"], "180")
        self.assertEqual(offline.scene[0]["scene"], "room")
