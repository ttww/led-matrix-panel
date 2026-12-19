"""Exercise real HTTP handlers without binding a network port."""

import io
import json
import tempfile
import unittest
from http.client import HTTPResponse
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.receiver import Handler, Receiver
from led_matrix.registry import MODULES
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
        content = response.read()
        self.assertEqual(response.status, status, content[:200])
        if response.getheader("Content-Type") == "application/json":
            content = json.loads(content)
        return response.getheader("ETag"), content

    def test_pages_and_modules(self):
        self.assertIn(b"frame.png", self.request("GET", "/")[1])
        self.assertIn(b"editor.js", self.request("GET", "/editor")[1])
        for page in ["/editor.js", "/gallery.js", "/lux.js", "/editor.css"]:
            self.assertTrue(self.request("GET", page)[1])
        self.request("GET", "/editor/../layout.json", status=404)
        schema = self.request("GET", "/modules")[1]
        self.assertEqual(schema["modules"].keys(), MODULES.keys())
        self.assertEqual(schema["hardware"], [])
        self.assertNotIn("lux_file", schema["modules"]["display"]["fields"])
        self.assertEqual(schema["modules"]["display"]["fields"]["lux_curve"]["default"], [])
        self.assertIn("dim", schema["modules"]["clock"]["styles"]["Segment"])
        self.assertIn("Amber", schema["modules"]["analog"]["palettes"])
        self.server.hardware = Mock()
        self.assertTrue(self.request("GET", "/modules")[1]["hardware"])
        self.server.hardware.request.return_value = (200, {"overrides": {"brightness": 67}})
        self.request("PUT", "/hardware", {"brightness": 67})
        self.server.hardware.request.assert_called_once_with("apply", {"brightness": 67})

    def test_curve_round_trip_and_rejection_of_duplicate_lux(self):
        display = self.request("GET", "/modules")[1]["modules"]["display"]["window"]
        display.update(visible=True, settings={"mode": "lux", "lux_curve": [[0, 2], [4.3, 34]]})
        layout = {"windows": [display]}
        self.request("PUT", "/layout", layout, {"X-Save-Layout": "1"}, 204)
        self.assertEqual(self.receiver().snapshot()["windows"], [display])
        display["settings"]["lux_curve"].append([4.3, 90])
        self.request("PUT", "/layout", layout, status=400)
        self.assertEqual(self.server.layout.windows[0].settings["lux_curve"], [[0, 2], [4.3, 34]])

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
        img, clock, display = snapshot["windows"]
        self.assertEqual(img["module"], "gallery")
        self.assertEqual(img["settings"]["photos"], [path])
        self.assertEqual(clock["settings"]["font"], font_path)
        self.assertNotIn("lux_file", display["settings"])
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

    def test_desktop_sync_pauses_after_web_edit_and_on_resume(self):
        publisher = Publisher(self.root, 8765)
        self.addCleanup(publisher.close)
        desktop = LayoutSets.single(Layout.demo()).to_dict()
        with patch("led_matrix.sync.HTTPConnection") as connection:
            client = connection.return_value
            response = client.getresponse.return_value
            response.status = 204
            response.getheader.return_value = self.server.etag
            publisher.publish(desktop)
            publisher.heartbeat = 0
            response.status = 412
            with self.assertRaises(LayoutConflict):
                publisher.publish(desktop)
            self.assertEqual(client.request.call_args.args[3]["If-Match"], self.server.etag)
        self.request("PUT", "/layout", desktop, status=204)
        self.request("PUT", "/layout", desktop, {"X-Resume-Sync": "1"}, 204)
        self.request("PUT", "/layout", {"windows": []}, {"X-Resume-Sync": "1"}, 412)
