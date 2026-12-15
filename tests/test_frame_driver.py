import mmap
import os
import pwd
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from PIL import Image

from led_matrix.layout import Layout
from led_matrix.matrix_service import frame_channel, start_driver, stop_process
from led_matrix.matrix_worker import FRAME_BYTES, publish_frame


FAKE = """
import os
from pathlib import Path
class RGBMatrixOptions:
    pass

class RGBMatrix:
    def __init__(self, options):
        self.target = Path(os.environ["OUTPUT"])
    def CreateFrameCanvas(self):
        return self
    def SetImage(self, frame):
        self.frame = frame
    def SwapOnVSync(self, canvas):
        temp = self.target.with_suffix(".tmp")
        temp.write_bytes(self.frame.tobytes())
        temp.replace(self.target)
        return self
    def Clear(self):
        pass
"""


class FrameDriverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "rgbmatrix.py").write_text(FAKE)
        self.output = root / "frame"
        src = Path(__file__).resolve().parents[1] / "src"
        env = patch.dict(os.environ, OUTPUT=str(self.output), PYTHONPATH=os.pathsep.join(map(str, (root, src))))
        env.start()
        self.addCleanup(env.stop)
        self.user = "nobody" if os.geteuid() == 0 else None
        if self.user:
            os.chown(root, pwd.getpwnam(self.user).pw_uid, -1)

    def test_stdin(self):
        command = [sys.executable, "-m", "rgb_frame_driver", "--size", "1", "1"]
        if self.user:
            command.extend(["--run-as", self.user])
        subprocess.run(command, input=b"abcxyz", timeout=5, check=True)
        self.assertEqual(self.output.read_bytes(), b"xyz" * 128**2)

    def wait_for_pixels(self, pixels):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if self.output.exists() and self.output.read_bytes() == pixels:
                return
            time.sleep(0.01)
        self.fail("Panel did not display the latest complete frame")

    def test_full_pipe_preserves_latest_frame(self):
        with frame_channel() as (fd, reader, writer), mmap.mmap(fd, FRAME_BYTES) as buffer:
            os.set_blocking(writer.fileno(), False)
            with self.assertRaises(BlockingIOError):
                while True:
                    os.write(writer.fileno(), b"1" * 512)
            image = Image.new("RGB", (128, 128), (12, 34, 56))
            publish_frame(fd, buffer, writer.fileno(), image, Layout([]))
            process = start_driver(fd, reader, {}, self.user)
            try:
                self.wait_for_pixels(image.tobytes())
            finally:
                stop_process(process)

    def test_burst_restart_and_eof(self):
        with frame_channel() as (fd, reader, writer), mmap.mmap(fd, FRAME_BYTES) as buffer:
            os.set_blocking(writer.fileno(), False)
            layout = Layout([])
            process = start_driver(fd, reader, {}, self.user)
            try:
                for i in range(200):
                    image = Image.new("RGB", (128, 128), (i, 42, 91))
                    publish_frame(fd, buffer, writer.fileno(), image, layout)
                self.wait_for_pixels(image.tobytes())
            finally:
                stop_process(process)
            self.output.unlink()
            process = start_driver(fd, reader, {}, self.user)
            try:
                self.wait_for_pixels(image.tobytes())
                writer.close()
                self.assertEqual(process.wait(timeout=3), 0)
            finally:
                stop_process(process)
