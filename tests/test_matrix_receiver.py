import io
from concurrent.futures import ThreadPoolExecutor
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import types
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image, ImageChops

from led_matrix.hardware import create_matrix, show_frame
from led_matrix.hardware_control import http_request
from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.settings import settings_for


class RotationTests(unittest.TestCase):
    def test_rotation_affects_only_panel_and_respects_visibility(self):
        image = Image.new("RGB", (2, 2))
        image.putdata([(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)])
        window = Window("display", "display", 0, 0, 2, 2, settings={"rotation": "90"})
        layout = Layout([window])

        class Canvas:
            def SetImage(self, frame):
                self.frame = frame

        canvas = Canvas()
        next_canvas = Canvas()
        matrix = Mock()
        matrix.SwapOnVSync.return_value = next_canvas
        self.assertIs(show_frame(matrix, canvas, image, layout, 2, 2), next_canvas)
        matrix.SwapOnVSync.assert_called_once_with(canvas)
        self.assertEqual(canvas.frame.getpixel((0, 0)), (0, 0, 255))
        self.assertEqual(canvas.frame.getpixel((1, 0)), (255, 0, 0))
        self.assertEqual(canvas.frame.getpixel((0, 1)), (255, 255, 255))
        self.assertEqual(canvas.frame.getpixel((1, 1)), (0, 255, 0))
        self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))
        window.visible = False
        show_frame(matrix, next_canvas, image, layout, 2, 2)
        matrix.SwapOnVSync.assert_called_with(next_canvas)
        self.assertIsNone(ImageChops.difference(next_canvas.frame, image).getbbox())

    def test_rotation_defaults_and_validation(self):
        self.assertEqual(settings_for("display", {})["rotation"], "0")
        for value in ("90", "180", "270"):
            self.assertEqual(settings_for("display", {"rotation": value})["rotation"], value)
        with self.assertRaises(ValueError):
            settings_for("display", {"rotation": "45"})

    def test_root_without_invoking_user_is_rejected(self):
        with patch("os.geteuid", return_value=0), patch.dict(os.environ, {}, clear=True):
            with patch.dict(sys.modules, {"rgbmatrix": types.SimpleNamespace(
                    RGBMatrix=object, RGBMatrixOptions=object)}):
                with self.assertRaisesRegex(RuntimeError, "non-root user"):
                    create_matrix(64, 64, 2, 2, "regular", 100)

    def test_sudo_drops_to_invoking_user_after_matrix_initialization(self):
        user = types.SimpleNamespace(pw_name="pi", pw_uid=1000, pw_gid=1000)
        matrix = Mock()
        module = types.SimpleNamespace(RGBMatrix=Mock(return_value=matrix),
                                       RGBMatrixOptions=types.SimpleNamespace)
        with patch("os.geteuid", return_value=0), \
                patch.dict(os.environ, {"SUDO_UID": "1000", "SUDO_GID": "1000"}), \
                patch.dict(sys.modules, {"rgbmatrix": module}), \
                patch("pwd.getpwuid", return_value=user), \
                patch("os.initgroups") as groups, patch("os.setgid") as setgid, \
                patch("os.setuid") as setuid:
            self.assertIs(create_matrix(64, 64, 2, 2, "regular", 100), matrix)
        self.assertFalse(module.RGBMatrix.call_args.kwargs["options"].drop_privileges)
        groups.assert_called_once_with("pi", 1000)
        setgid.assert_called_once_with(1000)
        setuid.assert_called_once_with(1000)


class MatrixReceiverTests(unittest.TestCase):
    def test_live_layout_reaches_panel_without_rotating_http_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            fake = directory / "rgbmatrix.py"
            fake.write_text(
                "import os, time\n"
                "class RGBMatrixOptions: pass\n"
                "class FrameCanvas:\n"
                "    def SetImage(self, frame): self.frame = frame.copy()\n"
                "class RGBMatrix:\n"
                "    def __init__(self, options):\n"
                "        self.front = FrameCanvas()\n"
                "        with open('driver-started', 'w') as stream: stream.write(str(os.getpid()))\n"
                "        if options.hardware_mapping == 'broken': raise RuntimeError('invalid mapping')\n"
                "        if options.cols == 32: time.sleep(0.5)\n"
                "        with open('driver-ready', 'w') as stream: stream.write(str(os.getpid()))\n"
                "    def CreateFrameCanvas(self): return FrameCanvas()\n"
                "    def SwapOnVSync(self, canvas):\n"
                "        path = os.environ['FAKE_MATRIX_IMAGE']\n"
                "        canvas.frame.save(path + '.tmp', format='PNG')\n"
                "        os.replace(path + '.tmp', path)\n"
                "        old, self.front = self.front, canvas\n"
                "        return old\n"
                "    def Clear(self): pass\n",
                encoding="utf-8",
            )
            window = Window("display", "display", 0, 0, 128, 128,
                            settings={"pattern": "test", "rotation": "90"})
            layout = Layout([window])
            layout.save(directory / "layout.json")
            profile = directory / "hardware.json"
            profile.write_text("{}", encoding="utf-8")
            inputs = directory / "inputs.json"
            inputs.write_text('{"previous":16,"veml7700_bus":1}', encoding="utf-8")
            (directory / "gpiozero.py").write_text(
                "class DigitalInputDevice:\n"
                "    def __init__(self, pin, **kwargs):\n"
                "        if pin == 26: raise RuntimeError('GPIO already in use')\n"
                "        self.pin = pin\n"
                "        with open('gpio-log', 'a') as log: print(f'open {pin}', file=log)\n"
                "    def __enter__(self): return self\n"
                "    def __exit__(self, *args):\n"
                "        with open('gpio-log', 'a') as log: print(f'close {self.pin}', file=log)\n",
                encoding="utf-8",
            )
            (directory / "smbus2.py").write_text("raise ImportError('I2C unavailable in test')\n",
                                                encoding="utf-8")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(
                [str(directory), str(Path(__file__).resolve().parents[1] / "src")]),
                FAKE_MATRIX_IMAGE=str(directory / "matrix.png"))
            process = subprocess.Popen(
                [sys.executable, "-m", "led_matrix", "--output", "matrix",
                 "--port", str(port), "--hardware-config", str(profile),
                 "--input-config", str(inputs),
                 "--cols", "64", "--gpio-slowdown", "3"], cwd=directory, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            try:
                def request(method, path, body=None):
                    conn = HTTPConnection("127.0.0.1", port, timeout=1)
                    try:
                        conn.request(method, path, body)
                        response = conn.getresponse()
                        return response.status, response.read()
                    finally:
                        conn.close()

                def wait_for_frame(rotation, size=(128, 128)):
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        if process.poll() is not None:
                            self.fail(f"Matrix process exited: {process.stderr.read().decode()}")
                        try:
                            status, data = request("GET", "/frame.png")
                            with Image.open(io.BytesIO(data)) as preview:
                                with Image.open(directory / "matrix.png") as panel:
                                    expected = preview.transpose(rotation).resize(size, Image.Resampling.NEAREST)
                                    if status == 200 and ImageChops.difference(
                                            expected, panel).getbbox() is None and panel.size == size:
                                        return
                        except (OSError, ValueError):
                            pass
                        time.sleep(0.05)
                    self.fail("Panel frame did not match the live HTTP preview")

                wait_for_frame(Image.Transpose.ROTATE_270)
                window.settings["rotation"] = "270"
                status, _ = request("PUT", "/layout", json.dumps({
                    "windows": [vars(window)]
                }).encode())
                self.assertEqual(status, 204)
                wait_for_frame(Image.Transpose.ROTATE_90)

                def wait_for_pid_change(filename, previous):
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        pid = (directory / filename).read_text(encoding="utf-8")
                        if pid and pid != previous:
                            return pid
                        time.sleep(0.01)
                    self.fail("Driver did not restart")

                initial = (directory / "driver-ready").read_text(encoding="utf-8")
                target = f"127.0.0.1:{port}"
                with ThreadPoolExecutor(max_workers=1) as pool:
                    applying = pool.submit(http_request, target, {"action": "apply", "profile": {"cols": 32}})
                    restarted = wait_for_pid_change("driver-started", initial)
                    self.assertFalse(applying.done())
                    self.assertEqual(request("GET", "/frame.png")[0], 200)
                    self.assertEqual(request("PUT", "/layout", json.dumps({
                        "windows": [vars(window)]
                    }).encode())[0], 204)
                    self.assertEqual(applying.result()["profile"]["cols"], 32)
                wait_for_frame(Image.Transpose.ROTATE_90, (64, 128))
                self.assertEqual((directory / "driver-ready").read_text(encoding="utf-8"), restarted)

                profile.write_text('{"hardware_mapping":"broken"}', encoding="utf-8")
                process.send_signal(signal.SIGHUP)
                wait_for_pid_change("driver-ready", restarted)
                wait_for_frame(Image.Transpose.ROTATE_90, (64, 128))
                self.assertEqual(request("GET", "/frame.png")[0], 200)

                state = http_request(target, {"action": "read"})
                self.assertEqual(state["profile"]["cols"], 32)
                self.assertEqual(state["cli"], {"cols": 64, "gpio_slowdown": 3})
                self.assertEqual(state["defaults"]["rows"], 64)
                self.assertNotIn("rows", state["cli"])
                self.assertEqual(state["overrides"], {"cols": 32})
                self.assertEqual(state["inputs"], {"previous": 16, "veml7700_bus": 1})
                self.assertTrue(state["editable_gpio"])
                self.assertEqual(request("PUT", "/hardware", b'{"cols":0}')[0], 400)
                with self.assertRaisesRegex(RuntimeError, "did not initialize"):
                    http_request(target, {"action": "apply", "profile": {"hardware_mapping": "broken"}})
                self.assertEqual(json.loads(profile.read_text(encoding="utf-8")),
                                 {"hardware_mapping": "broken"})
                applied = {"brightness": 70}
                state = http_request(target, {"action": "apply", "profile": applied})
                self.assertEqual(state["profile"]["brightness"], 70)
                self.assertEqual(state["profile"]["cols"], 64)
                self.assertEqual(state["profile"]["gpio_slowdown"], 3)
                self.assertEqual(state["overrides"], applied)
                self.assertEqual(json.loads(profile.read_text(encoding="utf-8")), applied)
                wait_for_frame(Image.Transpose.ROTATE_90)

                driver_ready = (directory / "driver-ready").read_text(encoding="utf-8")
                session = json.loads(request("GET", "/inputs")[1])["session"]
                state = http_request(target, {"action": "apply_inputs", "profile": {"next": 21}})
                expected_inputs = {"next": 21, "veml7700_bus": 1}
                self.assertEqual(state["inputs"], expected_inputs)
                self.assertEqual(json.loads(inputs.read_text(encoding="utf-8")), expected_inputs)
                self.assertEqual((directory / "gpio-log").read_text().splitlines(),
                                 ["open 16", "close 16", "open 21"])
                self.assertEqual(request("PUT", "/hardware/inputs", b'{"veml7700_bus":0}')[0], 400)
                self.assertEqual(request("PUT", "/hardware/inputs", b'{"power":4}')[0], 400)
                self.assertEqual(request("PUT", "/hardware/inputs", b'{"power":21,"next":21}')[0], 400)
                with self.assertRaisesRegex(RuntimeError, "GPIO already in use"):
                    http_request(target, {"action": "apply_inputs", "profile": {"power": 26}})
                self.assertEqual((directory / "gpio-log").read_text().splitlines()[-2:],
                                 ["close 21", "open 21"])
                self.assertEqual(json.loads(inputs.read_text(encoding="utf-8")), expected_inputs)
                self.assertEqual((directory / "driver-ready").read_text(encoding="utf-8"), driver_ready)
                self.assertEqual(json.loads(request("GET", "/inputs")[1])["session"], session)

                window.settings["pattern"] = "test red"
                other = Window("display", "display", 0, 0, 128, 128, settings={"pattern": "test green"})
                scenes = LayoutSets("A", {"A": Layout([window]), "B": Layout([other])})
                snapshot = json.dumps(scenes.to_dict()).encode()
                self.assertEqual(request("PUT", "/layout", snapshot)[0], 204)
                self.assertEqual(request("POST", "/inputs/previous")[0], 204)
                self.assertEqual(request("PUT", "/layout", snapshot)[0], 204)
                state = json.loads(request("GET", "/inputs")[1])
                self.assertEqual(state["scene"], "B")
                self.assertEqual(state["events"], [
                    {"id": 1, "button": "previous", "source": "editor", "message": "B"},
                ])
                self.assertEqual(request("POST", "/inputs/next")[0], 204)
                self.assertEqual(json.loads(request("GET", "/inputs")[1])["scene"], "A")

                def wait_for_panel(check):
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        with Image.open(directory / "matrix.png") as panel:
                            if check(panel):
                                return
                        time.sleep(0.025)
                    self.fail("Panel did not reach the expected output")

                self.assertEqual(request("POST", "/inputs/power")[0], 204)
                wait_for_panel(lambda panel: panel.getpixel((0, 0)) == (0, 0, 0) and panel.getbbox())
                wait_for_panel(lambda panel: panel.getbbox() is None)
                self.assertFalse(json.loads(request("GET", "/inputs")[1])["power"])
                self.assertEqual(request("POST", "/inputs/power")[0], 204)
                wait_for_panel(lambda panel: panel.getpixel((0, 0)) == (255, 0, 0))
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                stdout, stderr = process.communicate(timeout=10)
                self.assertEqual(process.returncode, 0, (stdout, stderr))


if __name__ == "__main__":
    unittest.main()
