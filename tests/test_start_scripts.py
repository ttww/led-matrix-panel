"""Exercise the shell launchers without downloading packages or accessing GPIO."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class LauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "test checkout"
        self.root.mkdir()
        for script in ("start.sh", "setup.sh"):
            shutil.copy(Path(__file__).resolve().parents[1] / script, self.root)
        (self.root / "pyproject.toml").write_text("[project]\n")
        python = self.root / "python3"
        python.write_text("""#!/bin/sh
if [ "$2" = venv ]; then
    mkdir -p .venv/bin
    cp "$0" .venv/bin/python
fi
echo "$@" >> calls
""")
        python.chmod(0o755)
        self.env = dict(os.environ, PYTHON=str(python))

    def launch(self, *args):
        subprocess.run([self.root / "start.sh", *args], env=self.env, cwd=self.root.parent, check=True)
        return (self.root / "calls").read_text().splitlines()

    def test_room_uses_isolated_receiver_directory(self):
        calls = self.launch("room", "--port", "18765")
        self.assertEqual(calls[-1], "-m led_matrix --output receiver --layout deploy/room.json "
                                     "--receiver-dir .receiver/room --port 18765")

    def test_setup_reuse_and_dependency_changes(self):
        calls = self.launch()
        self.assertEqual(calls[0], "-m venv .venv")
        self.assertEqual(calls[-1], "-m led_matrix --output receiver --layout layout.json --receiver-dir .receiver/web")
        calls = self.launch("web", "--port", "9000")
        self.assertEqual(calls[-1], "-m led_matrix --output receiver --layout layout.json --receiver-dir .receiver/web --port 9000")
        self.assertEqual(calls.count("-m pip install -e ."), 1)
        (self.root / "pyproject.toml").write_text("[project]\nversion='1.0'\n")
        calls = self.launch("png", "--png", "preview.png")
        self.assertEqual(calls.count("-m pip install -e ."), 2)
        self.assertEqual(calls.count("-m venv .venv"), 1)
        self.assertEqual(calls[-1], "-m led_matrix --output png --png preview.png")
