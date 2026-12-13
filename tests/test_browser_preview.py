import io
import unittest
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from PIL import Image

from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.receiver import BrowserPreview, Receiver
from led_matrix.sync import Publisher

try:
    from led_matrix.hardware_panel import InputPanel
    from led_matrix.simulator import Simulator
except ImportError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    Simulator = None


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

    @unittest.skipIf(Simulator is None, "Tk is required for simulator logic")
    def test_local_preview_follows_receiver_scene_power_and_new_button_feedback(self):
        red = Layout([Window("display", "display", 0, 0, 128, 128, settings={"pattern": "test red"})])
        green = Layout([Window("display", "display", 0, 0, 128, 128, settings={"pattern": "test green"})])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "layout.json"
            scenes = LayoutSets("A", {"A": red, "B": green})
            scenes.save(path)
            simulator = Simulator.__new__(Simulator)
            simulator.layout_sets, simulator.layout = scenes, red
            simulator.path, simulator.started = path, 0
            simulator.edit, simulator.preview_scene = False, "A"
            simulator.layer_states = {}
            simulator.weather = simulator.forecast = Mock()
            controls = InputPanel.__new__(InputPanel)
            controls.state = Mock()
            controls.events = Mock()
            controls.snapshot = controls.feedback = None
            simulator.display_controls = controls
            with Receiver(Path(tmp), 0) as receiver, \
                    patch("led_matrix.hardware_panel.monotonic", return_value=10) as clock:
                controls.show_status("pi", receiver.input_status())
                self.assertEqual(simulator.render_preview(10).getpixel((0, 0)), (255, 0, 0))
                receiver.press("next", "esp32")
                controls.show_status("pi", receiver.input_status())
                self.assertEqual(simulator.render_preview(10).getpixel((0, 0)), (0, 255, 0))
                self.assertEqual(controls.feedback[0], "B")
                receiver.press("power", "editor")
                controls.show_status("pi", receiver.input_status())
                self.assertIsNotNone(simulator.render_preview(10).getbbox())
                clock.return_value = 11
                controls.show_status("pi", receiver.input_status())
                self.assertIsNone(simulator.render_preview(12).getbbox())
                simulator.edit = True
                self.assertEqual(simulator.render_preview(12).getpixel((0, 0)), (255, 0, 0))
                self.assertEqual(simulator.layout_sets.active, "A")
