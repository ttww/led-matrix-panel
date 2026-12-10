import io
import unittest
from http.client import HTTPConnection
from pathlib import Path

from PIL import Image

from led_matrix.receiver import BrowserPreview
from led_matrix.sync import Publisher


class BrowserPreviewTests(unittest.TestCase):
    def test_local_preview_serves_current_frame_and_leaves_receiver_controls_disabled(self):
        preview = BrowserPreview(Image.new("RGB", (128, 128), "red"))
        self.addCleanup(preview.close)

        def request(method, path, body=None):
            connection = HTTPConnection("127.0.0.1", preview.server_port, timeout=2)
            try:
                connection.request(method, path, body)
                response = connection.getresponse()
                return response.status, response.read()
            finally:
                connection.close()

        self.assertEqual(preview.url, f"http://127.0.0.1:{preview.server_port}/")
        status, page = request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"/frame.png?", page)

        for color in ("red", "blue"):
            preview.frame = Image.new("RGB", (128, 128), color)
            status, data = request("GET", "/frame.png?test=1")
            self.assertEqual(status, 200)
            with Image.open(io.BytesIO(data)) as frame:
                self.assertEqual(frame.tobytes(), preview.frame.tobytes())

        self.assertEqual(request("GET", "/hardware")[0], 404)
        self.assertEqual(request("PUT", "/layout", '{"windows":[]}')[0], 501)

    def test_receiver_browser_follows_the_publisher_endpoint(self):
        direct = Publisher(Path("."), 8877, "ledi.local")
        tunnel = Publisher(Path("."), 8765, "pi@ledi", ssh=True)
        self.addCleanup(direct.close)
        self.addCleanup(tunnel.close)

        self.assertIsNone(direct.preview_url)
        self.assertIsNone(tunnel.preview_url)
        direct.heartbeat = tunnel.heartbeat = 1
        tunnel.local_port = 32123
        self.assertEqual(direct.preview_url, "http://ledi.local:8877/")
        self.assertEqual(tunnel.preview_url, "http://127.0.0.1:32123/")
