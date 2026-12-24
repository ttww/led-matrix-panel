"""Rendering and wire invariants shared by the kiosk, editor and panel."""

from base64 import b64decode
from datetime import datetime, timedelta
from io import BytesIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image

from led_matrix.layout import DragLayout, Layout, Window
from led_matrix.receiver import render_tick
from led_matrix.registry import MODULES
from led_matrix.render import PanelCache, paste_layer, render
from led_matrix.web_layers import SceneTooLarge, StreamCache, WebLayers


class LayerTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 21, 12, 0)
        self.panel_cache = PanelCache()
        self.web_layers = WebLayers()
        self.etag = '"layout"'
        self.states = {}
        self.layers = [Window(str(i), "button", i*16, i*16, 48, 48, settings={"label": str(i)})
                       for i in range(4)]
        self.layers.append(Window("clock", "clock", 0, 0, 128, 64,
                                  settings={"background": "transparent", "blink_separators": "on"}))
        self.layout = Layout(self.layers)

    def tick(self, dt=0, power=True, feedback=None):
        return render_tick(self.layout, self.now + timedelta(seconds=dt), dt, Path("."),
                           {}, {}, self.states, None, power, feedback, receiver=self)[0]

    def packet(self, known=(), size=(128, 128)):
        body, tag = self.web_source(size, set(known), None)
        line, _, data = body.partition(b"\n")
        meta = json.loads(line)
        self.assertEqual(len(data), sum(layer["length"] for layer in meta["layers"]))
        return meta, data, tag

    def test_four_cached_layers_then_changing_clock(self):
        first = self.tick()
        expected = first.copy()
        first.paste("red", (0, 0, 128, 128))
        with patch("led_matrix.render.paste_layer", wraps=paste_layer) as draw:
            self.assertEqual(expected, self.tick(.1))
            self.assertEqual(draw.call_count, 0)
            updated = self.tick(.6)
            self.assertEqual(draw.call_count, 1)
            self.assertNotEqual(updated, expected)
            self.assertEqual(updated, render(self.layout, self.now + timedelta(seconds=.6),
                                             .6, Path("."), native=True))
            draw.reset_mock()
            self.layers[2].x += 1
            self.tick(.7)
            self.assertEqual(draw.call_count, 3)

    def test_brightness_feedback_reordering_and_power_do_not_pollute_cache(self):
        self.layers.append(Window("display", "display", 0, 0, 128, 128, settings={"brightness": 50}))
        first = self.tick()
        self.assertNotEqual(first, self.tick(feedback="Press"))
        self.assertEqual(self.packet()[0]["layers"][-1]["role"], "feedback")
        self.assertIsNone(self.tick(power=False).getbbox())
        self.assertFalse(self.packet()[0]["layers"])
        self.assertEqual(first, self.tick())
        self.layers[-1].settings["brightness"] = 80
        self.layers[2].opacity = 25
        self.layers[1], self.layers[2] = self.layers[2], self.layers[1]
        self.layers[0].visible = False
        self.assertEqual(self.tick(), render(self.layout, self.now, 0, Path("."), native=True))
        self.assertEqual(self.packet()[0]["filters"], [100, 100, 80])

    def test_drag_reuses_tiles_and_restores_panel(self):
        original = self.layout
        first = self.tick()
        meta, _, tag = self.packet()
        known = [layer["token"] for layer in meta["layers"]]
        for width in (48, 30):
            geometry = dict(id="3", x=67, y=75, width=width, height=48)
            self.layout = DragLayout(original, geometry)
            self.assertNotEqual(first, self.tick())
            preview, pixels, updated = self.packet(known)
            self.assertNotEqual(tag, updated)
            self.assertEqual(pixels, b"")
            self.assertEqual({k: preview["layers"][3][k] for k in geometry}, geometry)
        self.layout = original
        self.assertEqual(first, self.tick())

    def test_browser_delta_and_independent_clients(self):
        self.tick()
        meta, data, tag = self.packet()
        known = [layer["token"] for layer in meta["layers"]]
        self.assertEqual(self.web_source(None, set(known), tag), (None, tag))
        self.assertEqual(Image.open(BytesIO(data)).convert("RGBA").getpixel((0, 0))[3], 0)
        self.layers[0].x += 5
        self.layers[0].opacity = 37
        self.layers[0], self.layers[1] = self.layers[1], self.layers[0]
        self.tick()
        changed, pixels, tag2 = self.packet(known)
        self.assertNotEqual(tag, tag2)
        self.assertEqual(changed["layers"][1]["opacity"], 37)
        self.assertEqual(pixels, b"")
        self.assertEqual(len(self.packet()[1]), len(data))
        self.tick(.6)
        delta, pixels, _ = self.packet(known)
        self.assertEqual([x["id"] for x in delta["layers"] if x["length"]], ["clock"])
        self.assertLess(len(pixels), len(data))

    def test_stream_keeps_both_clock_phases_until_the_minute_changes(self):
        cache = StreamCache()
        status = {"ring": None}
        def fetch(dt, stream=cache):
            self.tick(dt)
            data, _ = self.web_source(None, None, None, stream=stream, status=status.copy())
            line, _, pixels = data.partition(b"\n")
            return json.loads(line), pixels

        first, full = fetch(0)
        self.assertIn("kiosk", first)
        other, pixels = fetch(.6)
        self.assertNotIn("kiosk", other)
        self.assertGreater(len(pixels), 0)
        self.assertLess(len(pixels), len(full))
        self.tick(1)
        with patch("led_matrix.render.Layer.draw", side_effect=AssertionError("Unnecessary redraw")):
            packet, _ = self.web_source(None, None, None, stream=cache, status=status)
            self.assertFalse(packet.partition(b"\n")[2])
        self.assertEqual(fetch(1.6)[1], b"")
        status["ring"] = {"name": "Wake up"}
        notice, pixels = fetch(2)
        self.assertEqual(notice["kiosk"], status)
        self.assertFalse(pixels)
        self.assertEqual(fetch(2, StreamCache())[1], full)
        self.assertTrue(fetch(60)[1])

    def test_stream_eviction_keeps_active_images(self):
        cache = StreamCache()
        def tile(token, side=2048):
            return {"token": token, "width": side, "height": side}
        cache.update([tile("active"), tile("old")])
        self.assertFalse(cache.update([tile("active"), tile("second")]))
        self.assertEqual(cache.update([tile("active"), tile("third")]), ["old"])
        for i in range(50):
            cache.update([tile("active"), tile(str(i), 16)])
        self.assertEqual(len(cache.tokens), 34)
        self.assertIn("active", cache.tokens)

    def test_eyes_are_cached_only_while_stationary(self):
        eyes = Window("eyes", "eyes", 0, 0, 128, 128, settings={"style": "Schneckenaugen", "blink": False})
        self.layout = Layout([eyes])
        self.tick(.4)
        with patch("led_matrix.render.paste_layer", wraps=paste_layer) as draw:
            self.tick(.5)
            self.assertEqual(draw.call_count, 0)
            self.tick(3)
            self.assertEqual(draw.call_count, 1)
            eyes.settings["style"] = "Mordor"
            self.tick(4)
            self.tick(4.1)
            self.assertEqual(draw.call_count, 3)

    def test_color_curve_reuses_cached_tiles_and_applies_once_in_kiosk(self):
        self.tick()
        meta, _, tag = self.packet()
        self.assertNotIn("calibration", meta)
        known = {layer["token"] for layer in meta["layers"]}
        device = dict(gamma=2, red=50, green=100, blue=120)
        body, updated = self.web_source((128, 128), known, tag, device=device)
        self.assertNotEqual(tag, updated)
        header, _, pixels = body.partition(b"\n")
        self.assertEqual(pixels, b"")
        table = b64decode(json.loads(header)["calibration"])
        self.assertEqual(list(table[51::256]), [57, 114, 137])
        device.update(pattern="color calibration", brightness=50)
        body, _ = self.web_source((128, 128), set(), None, device=device, status={"scene": "Default"})
        header, _, pixels = body.partition(b"\n")
        self.assertNotIn("calibration", json.loads(header))
        self.assertEqual(Image.open(BytesIO(pixels)).getpixel((32, 10)), (28, 57, 68))

    def test_calibration_preview_stays_at_reference_colors(self):
        self.layout.output["factor"] = 25
        self.tick()
        device = dict(pattern="color calibration", brightness=80, contrast=0, saturation=0)
        body, tag = self.web_source((800, 480), set(), None, device=device)
        device.update(red=25, blue=0, gamma=1.4, brightness=40)
        self.assertEqual(self.web_source((800, 480), set(), tag, device=device), (None, tag))
        header, _, pixels = body.partition(b"\n")
        self.assertEqual(json.loads(header)["filters"], [100, 100, 100])
        frame = Image.open(BytesIO(pixels))
        self.assertEqual(frame.getpixel((799, 0)), (255, 255, 255))
        self.assertEqual(frame.getpixel((0, 100)), (255, 0, 0))

    def test_layer_budget_and_display_pattern(self):
        for w in self.layers:
            w.x = w.y = 0
            w.width = w.height = 128
        self.tick()
        with self.assertRaises(SceneTooLarge):
            self.packet(size=(2048, 2048))
        self.layers.append(Window("display", "display", 0, 0, 128, 128,
                                  settings={"pattern": "test", "brightness": 70}))
        expected = self.tick()
        meta, pixels, _ = self.packet()
        self.assertEqual(meta["layers"][0]["role"], "pattern")
        self.assertEqual(Image.open(BytesIO(pixels)).tobytes(), expected.tobytes())

    def test_all_modules_as_independent_tiles(self):
        for kind, module in MODULES.items():
            if kind == "display":
                continue
            with self.subTest(kind=kind):
                settings = {"background": "transparent"} if "background" in module.fields else {}
                self.layout = Layout([Window(kind, kind, 0, 0, 128, 128, settings=settings)])
                before = self.tick()
                meta, pixels, _ = self.packet(size=(320, 192))
                if meta["layers"]:
                    self.assertEqual(Image.open(BytesIO(pixels)).size, (320, 192))
                self.assertEqual(before, self.tick())
