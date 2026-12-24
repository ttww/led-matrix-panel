"""Exercise real HTTP handlers without binding a network port."""

import base64
import io
import json
import os
import tempfile
import unittest
from datetime import datetime
from http.client import HTTPResponse
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.receiver import Handler, Receiver
from led_matrix.registry import MODULES
from led_matrix.render import render
from led_matrix.sync import LayoutConflict, Publisher


class WebEditorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.server = self.receiver()

    def receiver(self, **options):
        with patch.object(Receiver, "server_bind"), patch.object(Receiver, "server_activate"):
            server = Receiver(self.root / "receiver", 8765, **options)
        self.addCleanup(server.server_close)
        return server

    def request(self, method, path, body=b"", headers=None, status=200):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        host = "127.0.0.1:8765"
        fields = {"Host": host, "Origin": "http://" + host,
                  "Content-Length": len(body), **(headers or {})}
        head = "".join(f"{key}: {value}\r\n" for key, value in fields.items())
        data = f"{method} {path} HTTP/1.1\r\n{head}\r\n".encode() + body
        sock = Mock()
        sock.makefile.return_value = io.BytesIO(data)
        stream = io.BytesIO()
        sock.sendall.side_effect = stream.write
        Handler(sock, ("127.0.0.1", 1), self.server)
        stream.seek(0)
        sock.makefile.return_value = stream
        response = HTTPResponse(sock, method=method)
        response.begin()
        self.kiosk_hit = response.getheader("X-Kiosk-Hit")
        content = response.read()
        self.assertEqual(response.status, status, content[:200])
        if response.getheader("Content-Type") == "application/json":
            content = json.loads(content)
        return response.getheader("ETag"), content

    def room(self):
        matrix = self.server
        with patch.dict(os.environ, LEDI_ROOM_ID="wecki", LEDI_DISPLAYS_FILE=str(matrix.displays.path)), \
                patch.object(Receiver, "server_bind"), patch.object(Receiver, "server_activate"):
            room = Receiver(self.root / "room", 8766)
        self.addCleanup(room.server_close)
        return room

    def test_shared_library_has_independent_live_and_startup_scenes(self):
        matrix = self.server
        room = self.room()
        _, library = self.request("GET", "/layout")
        library["sets"] = {"Bedside": {"windows": []}, "Night": {"windows": []}}
        self.request("PUT", "/layout", library, status=204)
        self.server = room
        tag, shared = self.request("GET", "/layout")
        self.assertEqual(shared, library)
        shared["active_set"] = "Bedside"
        shared["sets"]["Default"] = shared["sets"].pop("Bedside")
        tag, _ = self.request("PUT", "/layout", shared, {"If-Match": tag, "X-Save-Layout": "1"}, 204)
        before = room.path.read_bytes()
        for name, result in (("Unknown", 400), ("Night", 204)):
            self.request("POST", "/inputs/scene", headers={"If-Match": tag, "X-Manual-Set": name}, status=result)
        self.assertEqual(room.path.read_bytes(), before)
        self.assertEqual(self.request("GET", "/inputs")[1]["scene"], "Night")
        self.assertEqual(self.request("GET", "/inputs")[1]["start_scene"], "Bedside")
        self.server = matrix
        self.assertEqual(self.request("GET", "/inputs")[1]["scene"], "Default")
        self.assertEqual(self.room().scene, "Bedside")
        self.assertEqual(self.receiver().scene, "Default")
        matrix.press("scene:Bedside", "editor")
        self.assertEqual(room.scene, "Night")
        self.assertEqual(matrix.scene, "Bedside")

    def test_shared_editor_rejects_stale_writes_and_shares_uploaded_assets(self):
        matrix = self.server
        self.server = other = self.room()
        old, stale = self.request("GET", "/layout")
        self.server = matrix
        buf = io.BytesIO()
        Image.new("RGB", (4, 4), "red").save(buf, "PNG")
        asset = self.request("POST", "/assets/photo", buf.getvalue())[1]["path"]
        layout = LayoutSets("Default", {"Default": Layout([]),
                            "Photo": Layout([Window("img", "photo", 0, 0, 128, 128, content=asset)])})
        self.request("PUT", "/layout", layout.to_dict(), status=204)
        self.server = other
        self.request("PUT", "/layout", stale, {"If-Match": old}, 412)
        self.request("POST", "/inputs/scene", headers={"If-Match": old, "X-Manual-Set": "Photo"}, status=412)
        tag, shared = self.request("GET", "/layout")
        self.assertEqual(shared, matrix.snapshot())
        self.assertIn(asset, shared["sets"]["Photo"]["windows"][0]["settings"]["photos"])
        self.request("HEAD", "/" + asset, status=204)
        self.request("POST", "/inputs/scene", headers={"If-Match": tag, "X-Manual-Set": "Photo"}, status=204)
        shared["sets"]["Photo"]["windows"][0]["opacity"] = 65
        self.request("PUT", "/layout", shared, {"If-Match": tag}, 204)
        self.server = matrix
        self.assertEqual(self.request("GET", "/layout")[1], shared)
        self.assertEqual(matrix.scene, "Default")
        self.assertEqual(other.scene, "Photo")

    def test_drag_preview_is_temporary_and_revision_guarded(self):
        self.server = self.receiver(initial_path=Path("deploy/room.json"))
        tag, original = self.request("GET", "/layout")
        headers = {"If-Match": tag}
        widget = dict(id="time", x=1, y=2, width=64, height=48)
        body = dict(scene="Bedside", widget=widget)
        path = "/layout/preview"
        self.request("PUT", path, body, status=412)
        self.request("PUT", path, body, dict(headers, Origin="http://other"), 403)
        self.request("PUT", path, dict(body, scene="Night"), headers, 400)
        for invalid in (dict(id="missing"), dict(x=True), dict(width=128), dict(content="edit")):
            self.request("PUT", path, dict(body, widget={**widget, **invalid}), headers, 400)
        self.request("PUT", path, body, headers, 204)
        self.assertEqual(self.server.layout.windows[0].x, 1)
        self.assertEqual(self.request("GET", "/layout"), (tag, original))
        self.assertFalse(self.server.path.exists())
        with patch("led_matrix.receiver.time.monotonic", return_value=self.server.drag[0] + .1):
            self.assertEqual(self.server.layout.windows[0].x, 8)
        self.request("PUT", path, body, headers, 204)
        headers["If-Match"], _ = self.request("PUT", "/layout", original, headers, 204)
        self.assertIsNone(self.server.drag)
        self.request("PUT", path, body, headers, 204)
        original["windows"][0]["x"] = 4
        self.request("PUT", "/layout", original, headers, 204)
        self.request("PUT", path, body, headers, 412)
        self.assertEqual(self.server.layout.windows[0].x, 4)

    def test_display_preview_and_status_use_selected_pi(self):
        self.server.system_monitor.snapshot["temperature_c"] = 49
        self.server.displays.update("wecki", size=(128, 128))
        self.server.displays.report("wecki", "Mirror", "Default", 60, None, 8765,
                                    system={"temperature_c": 37.5})
        self.server.custom_preview = Mock(return_value=Image.new("RGB", (128, 128)))
        self.request("GET", "/display.png?id=wecki")
        _, displays = self.request("GET", "/displays")
        stats = displays["devices"]["wecki"]["status"]["system"]
        self.assertEqual(stats["temperature_c"], 37.5)
        self.assertEqual(self.server.custom_preview.call_args.kwargs["system_stats"], stats)
        self.assertEqual(self.request("GET", "/inputs")[1]["system"]["temperature_c"], 49)

    def test_editor_targets_panel_power_and_feedback_but_keeps_the_shared_scene(self):
        displays = self.server.displays
        displays.update("@matrix", ws_port=9006, http_port=9001)
        displays.update("wecki", size=(800, 480), ws_port=9007, http_port=9002, connected="Mirror")
        _, state = self.request("GET", "/inputs?editor")
        self.assertNotIn("devices", self.request("GET", "/inputs")[1])
        self.assertEqual(state["display"], "@matrix")
        self.assertEqual(state["devices"]["@matrix"]["http_port"], 9001)
        self.assertEqual(state["devices"]["wecki"]["http_port"], 9002)
        self.assertEqual(state["devices"]["wecki"]["source"], "Mirror")
        self.request("POST", "/inputs/power", headers={"X-Display": "unknown"}, status=404)
        self.request("POST", "/inputs/power", headers={"X-Display": "wecki"}, status=204)
        _, after = self.request("GET", "/inputs?editor")
        self.assertTrue(after["power"])
        self.assertFalse(after["devices"]["wecki"]["power"])
        self.assertEqual(state["scene"], after["scene"])
        self.assertIsNone(self.server.feedback_for("@matrix"))
        self.assertEqual(self.server.feedback_for("wecki"), "Display off")

    def test_mirror_preview_uses_selected_profile_for_layers_and_png(self):
        self.server = self.receiver(initial_path=Path("deploy/room.json"))
        displays = self.server.displays
        displays.update("wecki", size=(800, 480), initial={"brightness": 43, "contrast": 70})
        query = "?width=800&height=480&display=wecki"
        _, body = self.request("GET", "/layers" + query)
        meta = json.loads(body.partition(b"\n")[0])
        self.assertEqual(meta["filters"], [100, 70, 43])
        self.assertEqual((meta["width"], meta["height"]), (800, 480))
        self.assertTrue(meta["layers"])
        displays.update("wecki", toggle=True)
        _, body = self.request("GET", "/layers" + query)
        self.assertFalse(json.loads(body.partition(b"\n")[0])["layers"])
        self.assertTrue(json.loads(self.request("GET", "/layers")[1].partition(b"\n")[0])["layers"])
        _, image = self.request("GET", "/frame.png" + query)
        self.assertIsNone(Image.open(io.BytesIO(image)).getbbox())
        for path in ("/layers", "/frame.png"):
            self.request("GET", path + "?display=missing", status=404)
            self.request("GET", path + query, headers={"Origin": "http://other"}, status=403)

    def test_per_request_dimensions(self):
        for path in ("/", "/kiosk", "/editor", "/frame.png"):
            self.request("GET", path + "?width=800&height=480")
            for query in ("width=800", "width=-1&height=480", "width=800&height=9999",
                          "height=abc&width=800", "width=800&width=900&height=480"):
                self.request("GET", path + "?" + query, status=400)
        for size in [(800, 480), (480, 800), (801, 477)]:
            url = "/frame.png?live&width=%d&height=%d" % size
            tag, raw = self.request("GET", url)
            self.assertEqual(Image.open(io.BytesIO(raw)).size, size)
            self.request("GET", url, headers={"If-None-Match": tag}, status=304)
            self.assertEqual(Image.open(io.BytesIO(self.request("GET", "/frame.png")[1])).size, (128, 128))

    def test_touch_requires_current_scene_and_configured_actions(self):
        self.server = self.receiver(initial_path=Path("deploy/room.json"))
        _, state = self.request("GET", "/kiosk/status")
        event = {"x": .5, "y": .4, "gesture": "tap"}
        request = dict(scene=state["scene"], etag=state["etag"], event=event)
        self.assertIn([8/128, 21/128, 120/128, 78/128], state["taps"])
        self.assertNotIn("light.bedroom", json.dumps(state))
        self.request("POST", "/kiosk/touch", dict(request, event=dict(event, y=.1)), status=204)
        self.assertEqual(self.kiosk_hit, "0")
        self.request("POST", "/kiosk/touch", dict(request, event=dict(event, gesture="hold")), status=204)
        self.assertEqual(self.kiosk_hit, "0")
        self.request("POST", "/kiosk/touch", request, {"Origin": "http://other"}, 403)
        self.request("POST", "/kiosk/touch", dict(request, event=dict(event, action="next")), status=400)
        self.request("POST", "/kiosk/touch", dict(request, event=dict(event, x=.8, y=.8)), status=400)
        self.assertIsNone(self.kiosk_hit)
        self.request("POST", "/kiosk/touch", request, status=204)
        self.assertEqual(self.kiosk_hit, "1")
        self.server.manual_until = 0
        self.assertEqual(self.server.scene, "Night")
        self.request("POST", "/kiosk/touch", request, status=400)
        self.assertEqual(self.server.scenes.active, "Bedside")

    def test_kiosk_swipes_in_empty_space_and_target_display(self):
        self.server = self.receiver(initial_path=Path("deploy/room.json"))
        self.server.displays.update("wecki", size=(800, 480))

        def swipe(direction, display="@matrix", status=204):
            data = dict(scene=self.server.scene, etag=self.server.etag, event=dict(x=0, y=0, gesture=direction))
            self.request("POST", "/kiosk/touch", data, {"X-Display": display}, status)

        swipe("left")
        self.assertEqual(self.server.scene, "Night")
        swipe("right")
        self.assertEqual(self.server.scene, "Bedside")
        swipe("down", "missing", 404)
        swipe("down", "wecki")
        self.assertEqual(self.server.displays.read()["wecki"]["settings"]["brightness"], 95)
        self.assertIsNone(self.server.brightness_override)
        swipe("up", "wecki")
        self.assertEqual(self.server.displays.read()["wecki"]["settings"]["brightness"], 100)

    def test_alarm_actions_are_local_and_match_the_current_ring(self):
        from test_room import alarm

        self.server.displays.update("wecki", size=(800, 480))
        self.server.sounds.enqueue = Mock()
        clock = self.server.alarms
        clock.save([alarm(enabled=False, days=list(range(7)))])
        events = {"tap": dict(action="toggle_alarm", target="wake"),
                  "hold": dict(action="stop"), "double": dict(action="snooze")}
        self.request("PUT", "/layout", dict(windows=[dict(id="alarm", module="alarm", x=0, y=0,
                     width=128, height=128, events=events)]), status=204)

        def gesture(name, status=204, headers=None, **extra):
            data = dict(scene=self.server.scene, etag=self.server.etag, event=dict(x=.5, y=.5, gesture=name), **extra)
            self.request("POST", "/kiosk/touch", data, headers, status)

        with patch("led_matrix.receiver.datetime") as time:
            time.now.return_value = datetime(2026, 12, 22, 6, 50).astimezone()
            gesture("tap", 400, {"X-Display": "wecki"})
            self.assertFalse(clock.items[0]["enabled"])
            gesture("tap")
            self.assertTrue(clock.items[0]["enabled"])
            self.assertTrue(clock.upcoming)
            gesture("hold", 400)
            time.now.return_value = datetime(2026, 12, 22, 7, 0).astimezone()
            ring = self.request("GET", "/kiosk/status")[1]["ring"]["id"]
            self.assertIsNone(self.request("GET", "/kiosk/status", headers={"X-Display": "wecki"})[1]["ring"])
            gesture("down")
            self.assertEqual(self.kiosk_hit, "0")
            gesture("hold", 400, id="stale")
            self.request("POST", "/kiosk/stop", {"id": ring}, {"X-Display": "wecki"}, 400)
            gesture("double", id=ring)
            self.assertIn("snooze", clock.state["wake"])
            time.now.return_value = datetime(2026, 12, 22, 7, 9).astimezone()
            gesture("hold", id=self.request("GET", "/kiosk/status")[1]["ring"]["id"])
            self.assertFalse(clock.ringing)
            self.assertNotIn("snooze", clock.state["wake"])

    def test_kiosk_feedback_on_wake_and_test_pattern(self):
        display = self.request("GET", "/displays")[1]["devices"]["@matrix"]
        display["settings"]["pattern"] = "test"
        self.request("PUT", "/displays", dict(display, id="@matrix"), status=204)
        self.request("POST", "/inputs/power", status=204)
        _, state = self.request("GET", "/kiosk/status")
        self.assertEqual(state["taps"], [[0, 0, 1, 1]])
        data = dict(scene=state["scene"], etag=state["etag"], event=dict(x=.4, y=.2, gesture="tap"))
        self.request("POST", "/kiosk/touch", data, status=204)
        self.assertEqual(self.kiosk_hit, "1")
        self.assertFalse(self.request("GET", "/kiosk/status")[1].get("taps"))
        self.request("POST", "/kiosk/touch", data, status=204)
        self.assertEqual(self.kiosk_hit, "0")

    def test_alarm_api_conflicts(self):
        state = self.request("GET", "/alarms")[1]
        self.assertEqual(state["alarms"], [])
        headers = {"If-Match": state["revision"]}
        self.request("PUT", "/alarms", [], headers, 204)
        self.request("PUT", "/alarms", [], headers, 412)
        self.request("POST", "/kiosk/stop", {"id": "missing"}, status=400)

    def test_image_cache_controls(self):
        self.assertEqual(self.request("GET", "/image-cache")[1]["ram"]["entries"], 0)
        self.request("GET", "/image-cache", headers={"Sec-Fetch-Site": "cross-site"}, status=403)
        self.request("POST", "/image-cache/clear", headers={"Origin": "http://other"}, status=403)
        self.request("POST", "/image-cache/unknown", status=404)
        with patch("led_matrix.receiver.BUNDLED", {"All Artwork": []}):
            self.assertFalse(self.request("POST", "/image-cache/warm")[1]["warming"])
        self.assertFalse(self.request("POST", "/image-cache/cancel")[1]["warming"])
        self.assertEqual(self.request("POST", "/image-cache/clear")[1]["disk"]["entries"], 0)

    def test_reference_matches_unfiltered_calibration_output(self):
        schema = self.request("GET", "/modules")[1]
        colors = schema["calibration_colors"]
        self.assertIn("color calibration", schema["display"]["pattern"]["choices"])
        self.assertEqual(len(set(colors)), 36)
        self.assertEqual(colors[:6], ["000000", "333333", "666666", "999999", "cccccc", "ffffff"])
        display = self.request("GET", "/displays")[1]["devices"]["@matrix"]
        display["settings"].update(pattern="color calibration", mode="manual", brightness=100,
                                   contrast=160, saturation=0)
        self.request("PUT", "/displays", dict(display, id="@matrix"), status=204)
        for size in [(128, 128), (801, 479)]:
            frame = render(self.server.layout, datetime.now(), 0, self.root, output_size=size)
            self.assertEqual(len(frame.getcolors()), 36)
            samples = [bytes(frame.getpixel(((2*x+1)*size[0]//12, (2*y+1)*size[1]//12))).hex()
                       for y in range(6) for x in range(6)]
            self.assertEqual(samples, colors)

    def test_calibration_chart_is_neutral_in_previews_but_corrected_on_outputs(self):
        displays = self.server.displays
        settings = dict(pattern="color calibration", red=50, blue=0, gamma=2, brightness=50)
        displays.update("@matrix", change=dict(displays.read()["@matrix"], settings=settings))
        displays.update("wecki", size=(800, 480), initial=settings)
        self.server = self.receiver()
        for name in ("@matrix", "wecki"):
            self.server.displays.report(name, "Local", "Default", 50, None, 8765)
            for url in ("/display.png?id=" + name, "/frame.png?display=" + name + "&width=800&height=480"):
                image = Image.open(io.BytesIO(self.request("GET", url)[1]))
                self.assertEqual(image.getpixel((image.width//4, 10)), (51, 51, 51))
            _, data = self.request("GET", "/frame.png?display=" + name, headers={"X-Layer-Stream": "kiosk"})
            self.assertEqual(Image.open(io.BytesIO(data)).getpixel((32, 10)), (28, 57, 0))
        _, data = self.request("GET", "/frame.png?live")
        self.assertEqual(Image.open(io.BytesIO(data)).getpixel((32, 10)), (51, 51, 51))
        self.assertEqual(self.server.frame.getpixel((32, 10)), (28, 57, 0))

    def test_display_dialog_keeps_scene_as_rgb_reference(self):
        self.server = self.receiver(initial_path=Path("deploy/room.json"))
        displays = self.server.displays
        displays.update("wecki", size=(800, 480), initial={"brightness": 70})
        displays.report("wecki", "Mirror", "Bedside", 70, None, 8765)
        url = "/display.png?id=wecki"
        _, before = self.request("GET", url)
        displays.update("wecki", change=dict(displays.read()["wecki"],
                        settings=dict(brightness=70, red=0, green=0, blue=0, gamma=1.4)))
        self.assertEqual(self.request("GET", url)[1], before)
        self.assertIsNotNone(Image.open(io.BytesIO(before)).getbbox())
        _, live = self.request("GET", "/frame.png?display=wecki")
        self.assertIsNone(Image.open(io.BytesIO(live)).getbbox())

    def test_color_profile_is_local_and_reset_preserves_brightness(self):
        self.server.displays.update("wecki", size=(800, 480))
        devices = self.request("GET", "/displays")[1]["devices"]
        original = devices["@matrix"]
        self.server.brightness_override = 45
        for key, value in (("red", 201), ("blue", -1), ("green", True), ("gamma", 0), ("gamma", 3.01),
                           ("gamma", False), ("gamma", "1.5")):
            change = dict(original, id="@matrix", settings={key: value})
            self.request("PUT", "/displays", change, status=400)
            with self.assertRaises(ValueError):
                Layout.from_dict({"windows": [], "output": {key: 1}}, MODULES)
        for settings in (dict(red=120, blue=50, green=0, gamma=1.3), dict(gamma=1), {}):
            change = dict(original, id="@matrix", settings=dict(original["settings"], **settings))
            current = self.request("GET", "/displays")[1]["devices"]
            change["revision"] = current["@matrix"]["revision"]
            self.request("PUT", "/displays", change, status=204)
            self.assertEqual(self.server.displays.settings(), change["settings"])
            self.assertEqual(self.server.brightness_override, 45)
            self.assertEqual(self.server.displays.read()["wecki"]["settings"], devices["wecki"]["settings"])

    def test_pages_and_modules(self):
        self.assertIn(b"frame.png", self.request("GET", "/")[1])
        self.assertIn(b"editor.js", self.request("GET", "/editor")[1])
        for page in ["/editor.js", "/gallery.js", "/lux.js", "/editor.css"]:
            self.assertTrue(self.request("GET", page)[1])
        self.request("GET", "/editor/../layout.json", status=404)
        schema = self.request("GET", "/modules")[1]
        self.assertEqual(schema["modules"].keys(), MODULES.keys())
        self.assertEqual(schema["hardware"], [])
        self.assertNotIn("display", schema["modules"])
        self.assertNotIn("lux_file", schema["display"])
        self.assertEqual(schema["display"]["lux_curve"]["default"], [])
        self.assertIn("dim", schema["modules"]["clock"]["styles"]["Segment"])
        self.assertIn("Amber", schema["modules"]["analog"]["palettes"])
        self.server.hardware = Mock()
        self.assertTrue(self.request("GET", "/modules")[1]["hardware"])
        self.server.hardware.request.return_value = (200, {"overrides": {"brightness": 67}})
        self.request("PUT", "/hardware", {"brightness": 67})
        self.server.hardware.request.assert_called_once_with("apply", {"brightness": 67})

    def test_source_switch_requires_a_registered_room_and_preserves_settings(self):
        displays = self.server.displays
        displays.update("@matrix", ws_port=8767)
        displays.update("wecki", ws_port=8768, size=(800, 480), initial={"brightness": 43, "rotation": "90"})
        displays.update("other", size=(400, 400), connected="Mirror")
        before = self.request("GET", "/displays")[1]["devices"]
        for name in ("@matrix", "other"):
            self.assertNotIn("source", before[name])
            self.request("PUT", "/displays", dict(id=name, revision=before[name]["revision"], source="Room"), status=400)
        self.assertNotIn("ws_port", before["wecki"])
        self.assertEqual(before["wecki"]["source"], "Mirror")
        change = dict(id="wecki", revision=before["wecki"]["revision"], source="Room")
        for invalid in ("Local", "ws://localhost", 8768, None, []):
            self.request("PUT", "/displays", dict(change, source=invalid), status=400)
        tag, _ = self.request("PUT", "/displays", change, status=204)
        self.request("PUT", "/displays", dict(change, source="Mirror"), status=412)
        displays.update("wecki", connected="Mirror")
        after = self.request("GET", "/displays")[1]["devices"]
        self.assertEqual(after["wecki"], dict(before["wecki"], source="Room", revision=json.loads(tag)))
        self.assertEqual(after["@matrix"], before["@matrix"])
        self.assertEqual(after["other"], before["other"])

    def test_curve_round_trip_and_rejection_of_duplicate_lux(self):
        display = self.request("GET", "/displays")[1]["devices"]["@matrix"]
        display.update(id="@matrix", settings={"mode": "lux", "lux_curve": [[0, 2], [4.3, 34]]})
        tag, _ = self.request("PUT", "/displays", display, status=204)
        self.assertEqual(json.loads(tag), self.server.displays.read()["@matrix"]["revision"])
        self.assertEqual(self.receiver().displays.settings(), display["settings"])
        self.request("PUT", "/displays", display, status=412)
        display = self.request("GET", "/displays")[1]["devices"]["@matrix"]
        display["settings"]["lux_curve"].append([4.3, 90])
        self.request("PUT", "/displays", dict(display, id="@matrix"), status=400)
        self.assertEqual(self.server.displays.settings()["lux_curve"], [[0, 2], [4.3, 34]])

    def test_explicit_save_persists_all_sets_and_checks_revision(self):
        self.assertIn(b'id="save"', self.request("GET", "/editor")[1])
        tag, snapshot = self.request("GET", "/layout")
        snapshot["sets"]["Other"] = {"windows": []}
        new, _ = self.request("PUT", "/layout", snapshot, {"If-Match": tag}, 204)
        self.assertFalse(self.server.path.exists())
        headers = {"If-Match": new, "X-Save-Layout": "1"}
        self.request("PUT", "/layout", snapshot, headers, 204)
        self.assertEqual(self.receiver().snapshot(), snapshot)
        snapshot["sets"]["Third"] = {"windows": []}
        self.request("PUT", "/layout", snapshot, headers, 204)
        self.request("PUT", "/layout", {"windows": []}, headers, 412)
        self.assertEqual(self.receiver().snapshot(), snapshot)

    def test_save_failure_keeps_previous_revision(self):
        tag, snapshot = self.request("GET", "/layout")
        headers = {"If-Match": tag, "X-Save-Layout": "1"}
        with patch.object(LayoutSets, "save", side_effect=OSError("Disk full")):
            self.request("PUT", "/layout", {"windows": [], "active_set": "New", "sets": {}}, headers, 500)
        self.assertEqual(self.request("GET", "/layout"), (tag, snapshot))

    def test_gallery_caption_is_available_without_frame_requests(self):
        start = self.root / "gallery.json"
        Layout([Window("Gallery", "gallery", 0, 0, 128, 128,
                       settings={"playback": "Single Image", "image": "Orthanc"})]).save(start)
        self.server = self.receiver(initial_path=start)
        self.assertEqual(self.request("GET", "/inputs")[1]["gallery"],
                         {"title": "Orthanc", "style": None, "theme": "Fantasy"})
        self.request("POST", "/inputs/power", status=204)
        self.assertIsNone(self.request("GET", "/inputs")[1]["gallery"])

    def test_layer_revalidation(self):
        self.server = self.receiver(initial_path=Path("deploy/room.json"))
        url = "/layers?width=800&height=480"
        tag, body = self.request("GET", url)
        line, _, data = body.partition(b"\n")
        meta = json.loads(line)
        self.assertEqual((meta["width"], meta["height"]), (800, 480))
        self.assertEqual(meta["revision"], self.server.etag)
        self.assertEqual(len(meta["layers"]), 4)
        self.assertEqual(len(data), sum(layer["length"] for layer in meta["layers"]))
        headers = {"X-Layer-Cache": ",".join(layer["token"] for layer in meta["layers"])}
        self.assertEqual(self.request("GET", url, headers=headers)[1].partition(b"\n")[2], b"")
        headers["If-None-Match"] = tag
        self.assertEqual(self.request("GET", url, headers=headers, status=304), (tag, b""))
        self.request("GET", "/layers?width=800", status=400)
        self.request("GET", "/layers", headers={"Origin": "http://example.org"}, status=403)

    def test_layer_stream_protocol(self):
        self.server = self.receiver(initial_path=Path("deploy/room.json"))
        for mode in ("kiosk", "preview"):
            with patch.object(self.server.closing, "is_set", side_effect=[False, False, True]), \
                    patch.object(self.server.closing, "wait"):
                _, wire = self.request("GET", "/layers", headers={"X-Layer-Stream": mode})
            self.assertEqual(int.from_bytes(wire[:4], "big"), len(wire) - 4)
            line, _, pngs = wire[4:].partition(b"\n")
            meta = json.loads(line)
            self.assertEqual("kiosk" in meta, mode == "kiosk")
            self.assertEqual(meta["drop"], [])
            self.assertTrue(pngs)
            self.assertEqual(len(pngs), sum(x["length"] for x in meta["layers"]))

    def test_preview_revalidation(self):
        self.request("GET", "/preview.js")
        tag, data = self.request("GET", "/frame.png?live")
        self.assertTrue(tag and data)
        headers = {"If-None-Match": tag}
        self.assertEqual(self.request("GET", "/frame.png?live", headers=headers, status=304), (tag, b""))
        self.server.frame = Image.new("RGB", (128, 128), "red")
        self.assertNotEqual(self.request("GET", "/frame.png?live", headers=headers)[0], tag)

    def test_origin_and_host(self):
        for method, path in [("GET", "/layout"), ("PUT", "/layout"), ("POST", "/inputs/next"),
                             ("POST", "/assets/font"), ("GET", "/modules")]:
            for origin in ("null", "http://127.0.0.1:80", "https://127.0.0.1:8765", "http://other"):
                self.request(method, path, headers={"Origin": origin}, status=403)
        self.request("GET", "/layout", headers={"Host": "other", "Origin": "http://other"}, status=403)
        self.request("POST", "/inputs/power", status=204)
        self.assertFalse(self.server.power)

    def test_layout_revision_and_scene(self):
        tag, snapshot = self.request("GET", "/layout")
        self.assertTrue(tag)
        snapshot["sets"]["Test"] = {"windows": []}
        new, _ = self.request("PUT", "/layout", snapshot, {"If-Match": tag}, 204)
        self.assertNotEqual(tag, new)
        self.request("PUT", "/layout", {"windows": []}, {"If-Match": tag}, 412)
        self.request("POST", "/inputs/next", status=204)
        self.assertEqual(self.server.scene, "Test")
        same, _ = self.request("PUT", "/layout", snapshot, {"If-Match": new}, 204)
        self.assertEqual(same, new)
        self.assertEqual(self.server.scene, "Test")
        self.request("PUT", "/layout", snapshot, {"If-Match": new, "X-Select-Set": "1"}, 204)
        self.assertEqual(self.server.scene, "Default")
        self.assertEqual(self.request("GET", "/inputs")[1]["etag"], new)
        self.assertEqual(self.request("GET", "/layout")[1], snapshot)

    def test_manual_selection_survives_priority_timeout_without_changing_saved_default(self):
        _, snapshot = self.request("GET", "/layout")
        snapshot["sets"] = {"Art": {"windows": []}, "Küche": {"windows": []}}
        with patch("led_matrix.receiver.time.monotonic", return_value=100) as clock:
            self.request("PUT", "/layout", snapshot, {"X-Manual-Set": "K%C3%BCche"}, 204)
            self.assertEqual(self.server.scene, "Küche")
            clock.return_value = 390
            self.request("POST", "/inputs/next", status=204)
            self.assertEqual(self.server.scene, "Art")
            self.request("POST", "/inputs/power", status=204)
            clock.return_value = 689
            self.request("PUT", "/layout", snapshot, status=204)
            self.assertEqual(self.request("GET", "/inputs")[1]["manual_seconds"], 1)
            self.assertEqual(self.server.scene, "Art")
            clock.return_value = 690
            state = self.request("GET", "/inputs")[1]
            self.assertEqual(state["manual_seconds"], 0)
            self.assertEqual(state["scene"], "Art")
            self.assertEqual(state["automations"]["automatic_set"], "Art")
            self.assertFalse(self.server.power)
            self.assertEqual(self.request("GET", "/layout")[1], snapshot)
            self.request("PUT", "/layout", snapshot, {"X-Manual-Set": "missing"}, 400)

    def test_ir_selection_yields_to_set_rules_then_resumes(self):
        _, snapshot = self.request("GET", "/layout")
        snapshot["sets"] = {"Art": {"windows": []}, "Night": {"windows": []}}
        self.request("PUT", "/layout", snapshot, status=204)
        rule = {"name": "Evening", "while": {"state": "lux", "op": "lt", "value": 10},
                "actions": [{"select_set": "Night"}]}
        self.request("PUT", "/automations", [rule], status=204)
        with patch("led_matrix.receiver.time.monotonic", return_value=100) as clock:
            self.server.press("slot:1", "ir")
            self.server.set_lux(5)
            clock.return_value = 399
            self.assertEqual(self.server.scene, "Art")
            clock.return_value = 400
            self.assertEqual(self.server.scene, "Night")
            self.server.set_lux(20)
            self.assertEqual(self.server.scene, "Art")
            del snapshot["sets"]["Art"]
            self.request("PUT", "/layout", snapshot, status=204)
            self.assertEqual(self.server.scene, "Default")

    def test_upload_and_import_startup_assets(self):
        photo = self.root / "photo.png"
        Image.new("RGB", (4, 4), "red").save(photo)
        path = self.request("POST", "/assets/photo", photo.read_bytes())[1]["path"]
        self.request("HEAD", "/" + path, status=204)
        self.request("POST", "/assets/photo", b"bad", status=400)
        self.request("POST", "/assets/font", b"bad", status=400)
        font = next((Path(__file__).parents[1] / "src/led_matrix/fonts").glob("*/*.ttf"))
        font_path = self.request("POST", "/assets/font", font.read_bytes())[1]["path"]
        start = self.root / "layout.json"
        Layout([Window("img", "photo", 0, 0, 4, 4, content=photo.name),
                Window("time", "clock", 0, 0, 24, 16, settings={"font": str(font)}),
                Window("display", "display", 0, 0, 128, 128, settings={"lux_file": "local.txt"})]).save(start)
        self.server = self.receiver(initial_path=start)
        tag, snapshot = self.request("GET", "/layout")
        img, clock = snapshot["windows"]
        self.assertEqual(img["module"], "gallery")
        self.assertEqual(img["settings"]["photos"], [path])
        self.assertEqual(clock["settings"]["font"], font_path)
        self.assertNotIn("lux_file", json.dumps(self.request("GET", "/displays")[1]))
        self.request("PUT", "/layout", snapshot, {"If-Match": tag}, 204)
        self.assertEqual(self.server.frame_directory, self.server.directory)
        self.assertIn("photo.png", start.read_text())

    def test_gallery_thumbnails_and_untrusted_paths(self):
        meta = self.request("GET", "/modules")[1]["modules"]["gallery"]
        self.assertIn("Dali", meta["groups"]["Art Styles"])
        self.assertIn("Orthanc", meta["catalog"]["Fantasy"])
        self.assertIn("Orthanc", meta["catalog"]["All Artwork"])
        buf = io.BytesIO()
        Image.new("RGB", (400, 200), "blue").save(buf, "PNG")
        photo = self.request("POST", "/assets/photo", buf.getvalue())[1]["path"]
        for key in ("0", photo):
            path = "/thumbnail/" + key
            with Image.open(io.BytesIO(self.request("GET", path)[1])) as preview:
                self.assertEqual(max(preview.size), 112)
            self.request("GET", path, headers={"Origin": "http://other"}, status=403)
        for key in ("../layout.json", "assets/abc", "-1", "999999"):
            self.request("GET", "/thumbnail/" + key, status=404)
        w = meta["window"]
        w["settings"].update(photos=[photo], collections=["My Photos"], playback="Single Image", image="photo:0")
        self.request("PUT", "/layout", {"windows": [w]}, status=204)
        w["settings"]["photos"].append("../not-allowed.png")
        self.request("PUT", "/layout", {"windows": [w]}, status=400)

    def test_client_sync_pauses_after_web_edit_and_on_resume(self):
        publisher = Publisher(self.root, 8765)
        self.addCleanup(publisher.close)
        payload = LayoutSets.single(Layout.demo()).to_dict()
        with patch("led_matrix.sync.HTTPConnection") as connection:
            client = connection.return_value
            response = client.getresponse.return_value
            response.status = 204
            response.getheader.return_value = self.server.etag
            publisher.publish(payload)
            publisher.heartbeat = 0
            response.status = 412
            with self.assertRaises(LayoutConflict):
                publisher.publish(payload)
            self.assertEqual(client.request.call_args.args[3]["If-Match"], self.server.etag)
        self.request("PUT", "/layout", payload, status=204)
        self.request("PUT", "/layout", payload, {"X-Resume-Sync": "1"}, 204)
        self.request("PUT", "/layout", {"windows": []}, {"X-Resume-Sync": "1"}, 412)

    def test_rules_are_independent_persistent_and_simulation_is_isolated(self):
        self.request("GET", "/automations.js")
        layout = {"windows": [], "active_set": "Home", "sets": {"Art": {"windows": []}}}
        tag, _ = self.request("PUT", "/layout", layout, {"X-Save-Layout": "1"}, 204)
        revision, rules = self.request("GET", "/automations")
        self.assertEqual(rules, [])
        rule = {"name": "Evening", "while": {"state": "lux", "op": "lt", "value": 10},
                "actions": [{"select_set": "Art"}, {"brightness": 15}]}
        result = self.request("POST", "/automations/simulate", {
            "time": "2026-12-25T20:00", "states": {"lux": 5}, "rules": [rule]})[1]
        self.assertEqual(result["scene"], "Art")
        self.assertEqual(result["brightness"], 15)
        self.assertEqual(result["windows"], [])
        self.assertEqual(self.server.scene, "Home")
        new, _ = self.request("PUT", "/automations", [rule], {"If-Match": revision}, 204)
        self.request("PUT", "/automations", [], {"If-Match": revision}, 412)
        self.request("PUT", "/automations", [{}], status=400)
        self.assertEqual(self.request("GET", "/automations"), (new, [rule]))
        self.server.set_lux(5)
        self.assertEqual(self.request("GET", "/automations/status")[1]["automatic_set"], "Art")
        self.assertEqual(self.request("GET", "/layout"), (tag, layout))
        self.request("PUT", "/layout", {"windows": []}, status=400)
        self.server = self.receiver()
        self.assertEqual(self.server.scene, "Home")
        self.server.set_lux(1)
        self.assertEqual(self.server.scene, "Art")
        self.assertEqual(self.request("GET", "/layout")[1], layout)

    def test_manual_timer_returns_to_current_automation(self):
        self.request("PUT", "/layout", {"windows": [], "active_set": "A",
                     "sets": {"B": {"windows": []}, "C": {"windows": []}}}, status=204)
        self.request("PUT", "/automations", [{"name": "Cinema",
                     "while": {"state": "mqtt.beamer", "value": "ON"},
                     "actions": [{"select_set": "C"}]}], status=204)
        with patch("led_matrix.receiver.time.monotonic", return_value=100) as tick:
            self.server.press("next", "esp32")
            self.server.update_state("mqtt.beamer", "ON", snapshot=True)
            self.assertEqual(self.server.scene, "B")
            tick.return_value = 400
            self.assertEqual(self.server.scene, "C")
            self.server.update_state("mqtt.beamer", None)
            self.assertEqual(self.server.scene, "B")
            self.assertEqual(self.server.scenes.active, "A")

    def test_rules_reject_other_origins(self):
        for method, path in [("GET", "/automations"), ("PUT", "/automations"),
                             ("POST", "/automations/simulate"), ("GET", "/automations/status")]:
            self.request(method, path, headers={"Origin": "http://other"}, status=403)

    def test_simulation_snapshot_shows_door_without_changing_live_frame(self):
        key = "ha.binary_sensor.door"
        rule = {"name": "Door", "while": {"state": key, "value": "on"},
                "actions": [{"overlay_text": "Tür ist offen", "box": [0, 49, 128, 29],
                             "transition": "Fade"}]}
        before = self.request("GET", "/frame.png")
        def snapshot(value):
            result = self.request("POST", "/automations/simulate", {
                "states": {key: value}, "rules": [rule], "preview": True})[1]
            prefix, data = result["preview"].split(",", 1)
            self.assertEqual(prefix, "data:image/png;base64")
            image = Image.open(io.BytesIO(base64.b64decode(data)))
            self.assertEqual(image.size, (128, 128))
            return image
        visible = snapshot("on")
        self.assertIsNotNone(visible.crop((0, 49, 128, 78)).getbbox())
        self.assertIsNone(visible.crop((0, 0, 128, 49)).getbbox())
        self.assertIsNone(snapshot("off").getbbox())
        self.assertEqual(before, self.request("GET", "/frame.png"))
        self.assertNotIn("preview", self.request("POST", "/automations/simulate", {})[1])
        self.assertNotIn(key, self.server.engine.readings)

    def test_simulation_uses_live_inputs_and_sample_conditions_on_first_schedule(self):
        rule = {"name": "Conditional", "when": {"calendar": {"at": "08:00"}}, "duration": 60,
                "if": {"all": [{"state": "power", "value": True}, {"state": "light", "value": "on"}]},
                "actions": [{"brightness": 5}]}
        result = self.request("POST", "/automations/simulate", {
            "time": "2026-03-01T08:00:15", "states": {"light": "on"}, "rules": [rule]})[1]
        self.assertEqual(result["active"], [{"name": "Conditional", "remaining": 45}])
        self.assertEqual(self.server.input_status()["automations"]["active"], [])

    def test_invalid_startup_rules_leave_receiver_available(self):
        self.server.rules_path.write_text("[{}]", encoding="utf-8")
        self.server = self.receiver()
        self.assertIn("Rule 1", self.request("GET", "/automations/status")[1]["error"])
        self.request("PUT", "/automations", [], status=204)
        self.assertIsNone(self.request("GET", "/automations/status")[1]["error"])

    def test_connections_write_only_secrets_and_revision(self):
        self.request("GET", "/connections.js")
        tag, config = self.request("GET", "/connections")
        config["mqtt"].update(host="test", password="fixture", username="panel")
        config["ha"].update(token="other-fixture", url="https://test")
        new, _ = self.request("PUT", "/connections", config, {"If-Match": tag}, 204)
        self.request("PUT", "/connections", config, {"If-Match": tag}, 412)
        public = self.request("GET", "/connections")[1]
        self.assertNotIn("fixture", json.dumps(public))
        self.assertNotIn("fixture", json.dumps(self.request("GET", "/connections/status")[1]))
        self.request("PUT", "/connections", public, {"If-Match": new}, 204)
        public["ha"]["url"] = "https://another"
        self.request("PUT", "/connections", public, status=400)
        self.server = self.receiver()
        self.assertEqual(self.server.connections.config["ha"]["token"], "other-fixture")
        self.assertEqual(self.server.connections.path.stat().st_mode & 0o077, 0)
        for method, path in [("GET", "/connections"), ("PUT", "/connections"), ("GET", "/connections/status")]:
            self.request(method, path, headers={"Origin": "http://other"}, status=403)

    def test_browser_requires_enabled_mqtt_and_same_origin(self):
        self.request("GET", "/topics.js")
        self.request("POST", "/mqtt/browser", {"action": "open"}, status=400)
        self.request("POST", "/mqtt/browser", {"action": "open"}, {"Origin": "http://other"}, 403)
        self.request("POST", "/mqtt/browser", {"action": "poll", "session": "bad"}, status=400)

    def test_overlay_preview_does_not_change_live_frame(self):
        self.request("GET", "/overlays.js")
        original = self.server.frame.copy()
        action = {"overlay_source": "mqtt.test", "box": [5, 6, 70, 20],
                  "appearance": {"background": "#ff0000ff", "size": 12}}
        body = {"action": action, "sample": "OK"}
        _, data = self.request("POST", "/automations/overlay.png", body)
        with Image.open(io.BytesIO(data)) as preview:
            self.assertEqual(preview.getpixel((5, 6)), (255, 0, 0))
            self.assertEqual(preview.getpixel((4, 6)), original.getpixel((4, 6)))
        self.assertEqual(self.server.frame.tobytes(), original.tobytes())
        action["box"][0] = 100
        self.request("POST", "/automations/overlay.png", body, status=400)

    def test_panel_test_and_history(self):
        rules = [{"name": "Hello", "while": {"state": "power", "value": False},
                  "actions": [{"overlay_text": "Hello"}]}]
        tag, _ = self.request("PUT", "/automations", rules, status=204)
        self.request("POST", "/automations/test", {"name": "Hello"}, {"If-Match": "old"}, 412)
        with patch("led_matrix.receiver.time.monotonic", return_value=200) as tick:
            self.request("POST", "/automations/test", {"name": "Hello"}, {"If-Match": tag}, 204)
            self.assertEqual(self.server.layout.windows[-1].content, "Hello")
            tick.return_value = 205
            self.assertFalse(self.server.layout.windows)
        history = self.request("GET", "/automations/history")[1]
        self.assertEqual([entry["event"] for entry in history], ["Ended", "Panel test"])
        self.assertEqual(self.request("GET", "/automations"), (tag, rules))

    def test_new_endpoints_reject_cross_origin(self):
        for method, path in [("GET", "/ha/entities"), ("GET", "/automations/history"),
                             ("POST", "/automations/test"), ("POST", "/automations/overlay.png")]:
            self.request(method, path, headers={"Origin": "http://other"}, status=403)

    def test_draft_test_ignores_trigger_and_preserves_saved_rule(self):
        saved = {"name": "Door", "while": {"state": "power", "value": True},
                 "actions": [{"overlay_text": "Saved"}]}
        tag, _ = self.request("PUT", "/automations", [saved], status=204)
        draft = {"name": "Door", "while": {"state": "power", "value": False},
                 "actions": [{"overlay_text": "Draft", "icon": "Door"}]}
        with patch("led_matrix.receiver.time.monotonic", return_value=200) as tick:
            self.request("POST", "/automations/test", {"rule": draft}, {"If-Match": tag}, 204)
            self.assertEqual(self.server.layout.windows[-1].content, "Draft")
            tick.return_value = 205
            self.assertEqual(self.server.layout.windows[-1].content, "Saved")
        self.assertEqual(self.request("GET", "/automations"), (tag, [saved]))

    def test_sound_action_only_plays_on_real_activation(self):
        self.request("GET", "/sounds.js")
        rule = {"name": "Door", "while": {"state": "door", "value": "on"},
                "actions": [{"sound": "chime"}, {"overlay_text": "Open"}]}
        with patch.object(self.server.sounds, "enqueue") as enqueue:
            self.request("PUT", "/automations", [rule], status=204)
            result = self.request("POST", "/automations/simulate", {"states": {"door": "on"}})[1]
            self.assertEqual(result["sounds"], ["chime"])
            self.assertEqual(result["overlays"], ["Open"])
            self.request("POST", "/automations/test", {"rule": dict(rule, name="Draft")}, status=204)
            enqueue.assert_not_called()
            self.server.update_state("door", "on")
            self.server.update_state("door", "on")
            self.server.effective()
            self.assertEqual(enqueue.call_count, 1)
            self.server.update_state("door", "off")
            self.server.update_state("door", "on")
            self.assertEqual(enqueue.call_count, 2)

    def test_sound_http_library_and_controls(self):
        import wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as stream:
            stream.setparams((1, 2, 44100, 0, "NONE", ""))
            stream.writeframes(bytes(4410))
        key = self.request("POST", "/sounds/upload", buf.getvalue(), {"X-Sound-Name": "T%C3%BCr"}, 201)[1]["id"]
        state = self.request("GET", "/sounds")[1]
        self.assertEqual(state["library"][key], "Tür")
        self.request("POST", "/sounds/rename", {"id": key, "name": None}, status=400)
        self.request("POST", "/sounds/rename", {"id": key, "name": "Bell"}, status=204)
        self.request("POST", "/sounds/settings", dict(state["config"], mute=True), status=204)
        self.request("POST", "/sounds/play", {"sound": key}, status=400)
        self.request("POST", "/sounds/stop", {}, status=204)
        self.request("POST", "/sounds/delete", {"id": key}, status=204)
        self.request("PUT", "/automations", [{"name": "A", "while": {"state": "power", "value": True},
                                              "actions": [{"sound": key}]}], status=400)
        self.request("POST", "/sounds/play", {"sound": "test"}, {"Origin": "http://other"}, 403)
        self.request("GET", "/sounds", headers={"Origin": "http://other"}, status=403)
