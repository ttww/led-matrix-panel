"""Native protocol and offline display behavior without physical display or audio devices."""

from concurrent.futures import Future
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from led_matrix.layout import DragLayout, Layout, Window
from led_matrix.modules.display import output_frame
from led_matrix.modules.ticker import CUSTOM, WISE
from led_matrix.native import AssetStore, NativeServer, export_window
from led_matrix.registry import MODULES
from led_matrix.render import render
from ledi_client.composite import Composite, Tile, compose_region
from ledi_client.display import Gestures, double_target, draw_touch_result, present, touch, touch_marker
from ledi_client.link import Link, fetch_asset, prepare
from ledi_client.scene import Scene


class NativeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.size = 800, 480
        self.scene = Scene(self.root, self.size)
        self.addCleanup(self.scene.audio.close)
        self.scene.audio.enqueue = Mock()
        self.link = Link("ws://localhost:8767", "wecki", self.size, self.root)
        self.server = NativeServer(SimpleNamespace(server_port=8765), None)
        self.now = datetime(2026, 12, 21, 7, 0).astimezone()
        self.layout = Layout.load(Path("deploy/room.json"), MODULES)

    def packet(self):
        p = (48.52, 9.06)
        self.server.frame = (self.layout, "Bedside", '"one"', self.root, self.now, 1, {p: (7, 3)},
                             {p: [(date(2026, 12, 21), 1, 8, 3)]}, 100)
        record = {"settings": {}, "follow": True, "power": True}
        return json.loads(json.dumps(self.server.messages(self.size, record, True), default=str))

    def apply(self, config, state):
        layout = prepare(config, self.root, self.link.host)
        self.link.publish(config, layout, state)
        self.scene.apply(self.link.scene)

    def test_live_color_adjustment_and_reset_on_static_chart(self):
        config, state, _ = self.packet()
        config.update(device={"pattern": "color calibration"}, follow=False)
        self.apply(config, state)
        original = self.scene.draw(self.now, 1)
        self.assertEqual(original.getpixel((160, 50)), (51, 51, 51))
        adjusted = dict(config, device=dict(config["device"], red=50, green=100, blue=120, gamma=2))
        self.apply(adjusted, state)
        frame = self.scene.draw(self.now, 2)
        self.assertEqual(frame.getpixel((160, 50)), (57, 114, 137))
        self.assertEqual(frame.getpixel((750, 50)), (128, 255, 255))
        self.apply(config, state)
        self.assertEqual(self.scene.draw(self.now, 3).tobytes(), original.tobytes())

    def test_pi_status_uses_current_client_readings_even_with_cached_receiver_stats(self):
        self.layout = Layout([Window("pi", "system", 0, 0, 128, 128)])
        config, state, _ = self.packet()
        self.assertNotIn("stats", state)
        state["stats"] = {"temperature_c": 80}
        self.apply(config, state)
        for temperature in (38, 42):
            local = {"temperature_c": temperature, "throttle_flags": 0}
            image = self.scene.draw(self.now, 1, system_stats=local)
            expected = render(self.layout, self.now, 1, self.root, output_size=self.size, system_stats=local)
            self.assertEqual(image.tobytes(), expected.tobytes())
            self.assertEqual(self.scene.telemetry["system"], local)
            self.assertIsNone(self.scene.draw(self.now, 1, system_stats=local))

    def test_display_calibration_chart_ignores_scene_filters(self):
        config, state, _ = self.packet()
        config.update(output={"factor": 25, "contrast": 130, "saturation": 0}, follow=False,
                      device={"pattern": "color calibration", "brightness": 100})
        self.apply(config, state)
        frame = self.scene.draw(self.now, 1)
        self.assertEqual(len(frame.getcolors()), 36)
        self.assertEqual(frame.getpixel((799, 0)), (255, 255, 255))
        self.assertEqual(frame.getpixel((0, 100)), (255, 0, 0))
        self.assertEqual(self.scene.telemetry["target"], 100)

    def test_mirror_draws_original_layout_locally_and_sends_only_coordinates(self):
        config, state, heartbeat = self.packet()
        self.assertNotIn("light.bedroom", json.dumps(config))
        self.assertEqual(heartbeat["elapsed"], 1)
        self.apply(config, state)
        image = self.scene.draw(self.now, 1)
        expected = render(self.layout, self.now, 1, self.root, output_size=self.size)
        self.assertEqual(image.tobytes(), expected.tobytes())
        self.assertIsNone(self.scene.draw(self.now, 1.1))
        self.link.connected = True
        touch(self.scene, self.link, "tap", (400, 120))
        _, event, point = self.link.outgoing.get_nowait()
        self.assertEqual(point, (400, 120))
        self.assertEqual(event["data"], {"scene": "Bedside", "etag": '"one"',
                                        "event": {"gesture": "tap", "x": .5, "y": .25}})
        self.assertNotIn("alarms", config)

    def test_drag_uses_cached_pixels_and_keeps_offline_scene(self):
        original = self.layout
        config, state, _ = self.packet()
        self.apply(config, state)
        before = self.scene.draw(self.now, 1).copy()
        tile = self.scene.tiles["time"].image
        move = dict(id="time", x=20, y=10, width=80, height=40)
        self.layout = DragLayout(original, move)
        preview, live, _ = self.packet()
        self.assertEqual(preview, config)
        self.assertEqual(live["drag"], move)
        self.link.saved = None
        with patch("ledi_client.link.write_layout") as save:
            self.apply(preview, live)
            save.assert_not_called()
        self.assertNotEqual(before, self.scene.draw(self.now, 1))
        self.assertIs(tile, self.scene.tiles["time"].image)
        self.assertEqual(self.scene.tiles["time"].box, (125, 38, 625, 188))
        self.apply(config, state)
        self.assertEqual(before, self.scene.draw(self.now, 1))
        original.windows[0].visible = False
        self.assertNotIn("drag", self.packet()[1])

    def test_cached_scene_runs_offline_without_repeated_sd_writes(self):
        self.layout.windows.append(Window("wx", "forecast", 0, 0, 128, 32))
        config, state, _ = self.packet()
        self.apply(config, state)
        with patch("ledi_client.link.write_layout") as save:
            self.link.publish(config, self.link.scene[1], dict(state, brightness=30))
            save.assert_not_called()
        offline = Link(self.link.url, "wecki", self.size, self.root)
        with patch("ledi_client.link.Thread.start"):
            offline.start()
        self.scene.apply(offline.scene)
        self.assertEqual(self.scene.forecast[(48.52, 9.06)][0][0], self.now.date())
        self.assertIsNotNone(self.scene.draw(self.now, 3))
        self.assertFalse(offline.send("touch", {}, (10, 20)))

    def test_partial_color_updates_match_full_frame_with_transparent_overlaps(self):
        size = (64, 32)
        composite = Composite(size)
        settings = dict(mode="manual", pattern="layout", saturation=135, contrast=167, brightness=13.8)
        background = Image.frombytes("RGB", size, bytes(range(256))*24)
        tiles = {
            "art": Tile("a", background, composite.full, 100),
            "ticker": Tile(None, None, (0, 8, 64, 16), 87),
            "clock": Tile("c", Image.new("RGBA", (20, 20), (75, 120, 255, 180)), (32, 6, 52, 26), 95),
        }

        def check(*changed):
            actual = composite.render(tiles, changed, settings)
            expected = Image.new("RGB", size)
            for tile in tiles.values():
                if tile.image is not None:
                    rgb = tile.image.convert("RGBA")
                    alpha = rgb.getchannel("A").point(lambda n: round(n*tile.opacity/100))
                    expected.paste(rgb, tile.box[:2], alpha)
            expected = output_frame(expected, self.now, self.root, settings)
            self.assertEqual(actual.tobytes(), expected.tobytes())
            actual.paste("red", composite.full)  # Touch overlays must never enter the cache.

        check()
        with patch("ledi_client.composite.compose_region", wraps=compose_region) as paint:
            tiles["ticker"] = tiles["ticker"]._replace(image=Image.new("RGBA", (64, 8), "white"))
            check(tiles["ticker"].box)
            paint.assert_called_once_with(tiles["ticker"].box, tiles)
            paint.reset_mock()
            for level in (0, 12.5, 100):
                settings.update(brightness=level)
                check()
            settings.update(red=115, green=90, blue=75, gamma=1.15)
            check()
            self.assertIsNone(composite.regions)
            paint.assert_not_called()
        tiles["ticker"] = tiles["ticker"]._replace(image=None)
        check(tiles["ticker"].box, tiles["clock"].box)
        settings.update(contrast=100, saturation=100)
        check()
        tiles["clock"] = tiles["clock"]._replace(box=(0, 0, 20, 20), opacity=45)
        check()
        settings.update(contrast=160)
        check()
        tiles["art"] = tiles.pop("art")
        check()
        del tiles["art"]
        check()

    def test_scene_keeps_background_across_brightness_and_touch_changes(self):
        config, state, _ = self.packet()
        self.apply(config, state)
        first = self.scene.draw(self.now, 1)
        with patch("ledi_client.composite.compose_region", wraps=compose_region) as paint:
            self.scene.apply((config, self.link.scene[1], dict(state, brightness=0), {}, {}))
            self.assertIsNone(self.scene.draw(self.now, 1).getbbox())
            self.scene.apply(self.link.scene)
            restored = self.scene.draw(self.now, 1)
            self.assertEqual(first.tobytes(), restored.tobytes())
            restored.paste("green", (0, 0, 40, 40))
            self.assertEqual(first.tobytes(), self.scene.draw(self.now, 1, force=True).tobytes())
            paint.assert_not_called()

    def test_touch_results_follow_their_own_points_across_delayed_replies(self):
        config, state, _ = self.packet()
        self.apply(config, state)
        self.link.connected = True
        touch(self.scene, self.link, "tap", (400, 120))
        touch(self.scene, self.link, "tap", (799, 479))
        ws = Mock()
        replies = iter([TimeoutError(), True, False])
        results = []

        def receive(timeout):
            if self.link.result:
                results.append(self.link.result)
            reply = next(replies, None)
            if reply is None:
                self.link.closed.set()
                raise TimeoutError
            if isinstance(reply, TimeoutError):
                raise reply
            return json.dumps(dict(type="RESULT", accepted=reply))

        ws.recv.side_effect = receive
        self.link.session(ws)
        self.assertEqual(len(results), 2)
        for result, point, color in zip(results, [(400, 120), (799, 479)], [(73, 237, 148), (255, 103, 103)]):
            image = Image.new("RGB", self.size)
            draw_touch_result(image, result)
            self.assertEqual(image.getpixel((point[0]-9, point[1])), color)
            self.assertEqual(image.getpixel((20, 20)), (0, 0, 0))

    @patch("led_matrix.modules.ticker.draw_ticker")
    def test_local_scroll_interpolates_panel_ticks_and_ignores_receiver_time_jumps(self, draw):
        for style in (CUSTOM, WISE):
            self.layout = Layout([Window("strip", "ticker", 0, 76, 128, 16, content="Scrolling text",
                                         settings={"style": style, "font_preset": "Barlow Condensed"})])
            self.apply(*self.packet()[:2])
            positions = []
            for i in range(31):
                self.scene.draw(self.now, 123 if i < 15 else 2, scroll_seconds=i / 30)
                positions.append(draw.call_args.args[1])
                self.assertTrue(self.scene.scrolling)
            steps = [x-y for x, y in zip(positions, positions[1:])]
            self.assertGreater(min(steps), 0)
            self.assertLessEqual(max(steps)-min(steps), 1)
            self.assertEqual(self.scene.regions, [(0, 285, 800, 345)])

    @patch("led_matrix.modules.ticker.saying_position")
    def test_saying_pause_clears_strip_once_then_skips_unchanged_frames(self, position):
        self.layout = Layout([Window("strip", "ticker", 0, 76, 128, 16, settings={"style": WISE})])
        self.apply(*self.packet()[:2])
        position.return_value = ("Moving text", 20, 1)
        self.assertIsNotNone(self.scene.draw(self.now, 0).getbbox())
        self.assertTrue(self.scene.scrolling)
        position.return_value = (None, 0, 0)
        self.assertIsNone(self.scene.draw(self.now, 1).getbbox())
        self.assertFalse(self.scene.scrolling)
        self.assertIsNone(self.scene.draw(self.now, 2))

    def test_partial_upload_and_scaled_full_frame(self):
        pg, screen = Mock(), Mock()
        screen.get_size.return_value = self.size
        image = Image.new("RGB", self.size)
        present(pg, screen, image, [(0, 285, 800, 345)])
        self.assertEqual(pg.image.frombuffer.call_args.args[1], (800, 60))
        self.assertEqual(screen.blit.call_args.args[1], (0, 285))
        pg.display.update.assert_called_once_with([screen.blit.return_value])
        screen.get_size.return_value = (640, 480)
        present(pg, screen, image, [(0, 285, 800, 345)])
        pg.transform.scale.assert_called_once()
        pg.display.flip.assert_called_once()

    @patch("ledi_client.scene._slides.submit")
    def test_previous_slide_stays_visible_until_replacement_is_ready(self, submit):
        self.layout = Layout([Window("art", "gallery", 0, 0, 128, 128,
                                     settings={"collections": ["My Photos"], "photos": ["slide.png"]})])
        def slide(color):
            Image.new("RGB", (10, 10), color).save(self.root / "slide.png")
            config, state, _ = self.packet()
            token = config["windows"][0]["settings"]["photos"][0].split("/")[1]
            asset = self.root / "assets" / token
            asset.parent.mkdir(exist_ok=True)
            asset.write_bytes(self.server.assets.read(token))
            self.apply(config, state)

        slide("blue")
        previous = self.scene.draw(self.now, 0)
        slide("red")
        submit.return_value = Future()
        self.assertEqual(self.scene.draw(self.now, 1).tobytes(), previous.tobytes())
        self.assertIsNone(self.scene.draw(self.now, 2))
        submit.assert_called_once()
        submit.return_value.set_result(submit.call_args.args[0]())
        self.assertEqual(self.scene.draw(self.now, 3).getpixel((400, 240)), (255, 0, 0))

    def test_white_contact_precedes_result_even_with_a_fast_reply(self):
        point = (300, 240)
        press = (1, point)
        earlier = (1.01, {"accepted": False}, point, .9)
        reply = (1.03, {"accepted": True}, point, 1.02)
        for marker in (touch_marker(press, None, 1, True),
                       touch_marker(press, earlier, 1.02, False),
                       touch_marker(press, reply, 1, False),
                       touch_marker(press, None, 4, True)):
            image = Image.new("RGB", self.size)
            draw_touch_result(image, marker)
            self.assertEqual(image.getpixel(point), (255, 255, 255))
        self.assertEqual(touch_marker(press, reply, 1.1, False), reply[:3])
        self.assertIsNone(touch_marker(press, reply, 1.7, False))
        self.assertIsNone(touch_marker(press, None, 4, False))

    def test_touch_arrow_follows_finger_and_hold_ring_fills(self):
        image = Image.new("RGB", self.size)
        origin = (250, 150)
        marker = 0, {"accepted": True}, origin
        for end in [(100, 150), (400, 150), (250, 50), (250, 300)]:
            draw_touch_result(image, marker, end)
            self.assertEqual(image.getpixel(end), (73, 237, 148))
        image = Image.new("RGB", self.size)
        draw_touch_result(image, marker, origin, .5)
        self.assertEqual(image.getpixel((274, 150)), (73, 237, 148))
        self.assertEqual(image.getpixel((226, 150)), (24, 41, 50))
        draw_touch_result(image, marker, origin, 1)
        self.assertEqual(image.getpixel((226, 150)), (73, 237, 148))

    def test_double_tap_areas_use_visible_layers_in_hit_order_without_actions(self):
        events = {"double": {"action": "ha.toggle", "target": "light.private"}}
        self.layout = Layout([
            Window("back", "clock", 0, 0, 64, 128, events=events),
            Window("front", "date", 32, 0, 64, 128, events=events),
            Window("hidden", "date", 0, 0, 128, 128, events=events, visible=False),
            Window("clear", "date", 0, 0, 128, 128, events=events, opacity=0),
        ])
        config, state, _ = self.packet()
        self.assertNotIn("light.private", json.dumps(config))
        self.apply(config, state)
        self.assertEqual(double_target(self.scene, (199, 100)), 1)
        self.assertEqual(double_target(self.scene, (200, 100)), 0)
        self.assertIsNone(double_target(self.scene, (600, 100)))
        del config["double_taps"]
        self.assertEqual(double_target(self.scene, (600, 100)), -1)

    def test_unbound_double_taps_dispatch_on_release_and_do_not_swallow_previous_tap(self):
        g = Gestures()
        g.down((399, 120), 0, 0)
        self.assertIsNone(g.up((399, 120), .05))
        self.assertEqual(g.down((400, 120), .1, None), ("tap", (399, 120)))
        self.assertEqual(g.up((400, 120), .15), ("tap", (400, 120)))
        self.assertIsNone(g.poll(.5))
        g.down((400, 120), 1, None)
        self.assertEqual(g.up((400, 120), 2), ("hold", (400, 120)))
        g.down((400, 120), 3, None)
        self.assertEqual(g.up((500, 120), 3.1), ("right", (400, 120)))

    def test_double_tap_second_contact_can_span_the_deadline(self):
        g = Gestures()
        g.down((100, 100), 0, 0)
        self.assertIsNone(g.up((100, 100), .1))
        self.assertIsNone(g.down((101, 100), .35, 0))
        self.assertIsNone(g.poll(.39))
        self.assertEqual(g.up((101, 100), .43), ("double", (101, 100)))
        self.assertIsNone(g.poll(.9))

    def test_alarm_sounds_and_snoozes_without_network(self):
        config, state, _ = self.packet()
        alarm = dict(id="wake", enabled=True, name="Morning", time="07:00", days=[0],
                     date="", sound="chime", volume=75, snooze=9, fade=0, sunrise=5, light="")
        config.update(room=True, alarms=[alarm], sounds={}, audio=self.scene.audio.config)
        state["alarm_state"] = {}
        self.apply(config, state)
        self.scene.draw(self.now, 1)
        self.scene.audio.enqueue.assert_called_once()
        self.assertEqual(self.scene.ring["name"], "Morning")
        with patch("ledi_client.display.datetime") as clock:
            clock.now.return_value = self.now
            touch(self.scene, self.link, "left", (100, 430))
            self.assertTrue(self.scene.ring)
            touch(self.scene, self.link, "tap", (600, 20))
            self.assertFalse(self.scene.ring)
            clock.now.return_value = self.now + timedelta(minutes=9)
            self.scene.draw(clock.now.return_value, 541)
            self.assertEqual(self.scene.audio.enqueue.call_count, 2)
            touch(self.scene, self.link, "hold", (100, 430))
            self.assertFalse(self.scene.ring)
            self.assertNotIn("snooze", self.scene.alarms.state["wake"])

    def test_gallery_matches_each_screen_and_crops_only_the_extra_sides(self):
        from led_matrix.modules.art import IMAGES_BY_TITLE

        master = IMAGES_BY_TITLE["Rose Arch"]
        wide = master.parent / "wide" / master.name
        window = Window("g", "gallery", 0, 0, 128, 128,
                        settings={"playback": "Single Image", "image": "Rose Arch"})
        store = AssetStore()
        for size, source, fit in (((128, 128), master, "fit"), ((800, 480), wide, "fill"),
                                  ((1280, 720), wide, "fit"), ((1024, 400), wide, "fit")):
            config = export_window(window, self.root, store, size, self.now)["settings"]
            token = config["photos"][0].split("/")[1]
            self.assertEqual(store.paths[token], source)
            self.assertEqual(config["mode"], fit)
        window.settings["mode"] = "fit"
        config = export_window(window, self.root, store, self.size, self.now)["settings"]
        self.assertEqual(store.paths[config["photos"][0].split("/")[1]], master)

    def test_server_exports_one_gallery_slide_and_client_verifies_it(self):
        original = self.root / "source.png"
        Image.new("RGB", (10, 10), "red").save(original)
        w = Window("gallery", "gallery", 0, 0, 128, 128,
                   settings={"collections": ["My Photos"], "photos": ["source.png"]})
        store = AssetStore()
        exported = export_window(w, self.root, store, self.size, self.now)
        token = sha256(original.read_bytes()).hexdigest()
        self.assertEqual(exported["settings"]["photos"], ["assets/" + token])
        target = self.root / "assets" / token
        with patch("ledi_client.link.urlopen", return_value=BytesIO(store.read(token))) as download:
            fetch_asset("http://receiver", token, target)
            fetch_asset("http://receiver", token, target)
        download.assert_called_once()
        self.assertEqual(target.read_bytes(), original.read_bytes())
        with self.assertRaises(FileNotFoundError):
            store.read("../source.png")
        with patch("ledi_client.link.urlopen", return_value=BytesIO(b"corrupt")):
            with self.assertRaises(ValueError):
                fetch_asset("http://receiver", token, target.with_suffix(".other"))
        self.assertFalse(target.with_suffix(".other").exists())

    def test_gestures(self):
        g = Gestures()
        g.down((100, 100), 0)
        self.assertIsNone(g.up((101, 100), .1))
        self.assertEqual(g.poll(.4), ("tap", (100, 100)))
        for start in (1, 1.2):
            g.down((100, 100), start)
            result = g.up((100, 100), start+.05)
        self.assertEqual(result[0], "double")
        g.down((90, 90), 3)
        self.assertEqual(g.up((89, 90), 4)[0], "hold")
        g.down((90, 90), 5)
        self.assertEqual(g.up((90, 5), 5.2)[0], "up")
