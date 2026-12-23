import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


from PIL import Image

from led_matrix.art_catalog import metadata

ROOT = Path(__file__).resolve().parents[1]


class DeploymentScriptsTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        self.local = base / "local"
        self.remote = base / "home" / "led-matrix-panel"
        self.bin = base / "bin"
        self.local.mkdir()
        self.remote.mkdir(parents=True)
        self.bin.mkdir()
        for name in ("copy_to_ledi.sh", "reset_ledi_to_git.sh"):
            shutil.copyfile(ROOT / name, self.local / name)
        subprocess.run(["git", "init", "-q", str(self.remote)], check=True)
        (self.remote / "tracked.txt").write_text("original", encoding="utf-8")
        self.git("add", "tracked.txt")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "Initial")
        self.write_executable(
            "ssh", '#!/bin/sh\n'
            'if [ "$1" = -S ]; then echo "$2" >> "$FAKE_REMOTE_HOME/sockets"; fi\n'
            'while [ "$1" = -S ] || [ "$1" = -o ]; do shift 2; done\n'
            '[ "$1" = pi@ledi.local ] || exit 1\nshift\nHOME="$FAKE_REMOTE_HOME" exec sh -c "$1"\n'
        )
        self.write_executable(
            "rsync",
            "#!/usr/bin/env python3\n"
            "import os, sys\n"
            "prefix = 'pi@ledi.local:led-matrix-panel/'\n"
            "if '-e' in sys.argv:\n"
            "    transport = sys.argv[sys.argv.index('-e') + 1].split()\n"
            "    with open(os.path.join(os.environ['FAKE_REMOTE_HOME'], 'sockets'), 'a') as log:\n"
            "        print(transport[transport.index('-S') + 1], file=log)\n"
            "args = [os.path.join(os.environ['FAKE_REMOTE_HOME'], 'led-matrix-panel', "
            "arg[len(prefix):]) if arg.startswith(prefix) else arg for arg in sys.argv[1:]]\n"
            "os.execv(os.environ['REAL_RSYNC'], [os.environ['REAL_RSYNC'], *args])\n",
        )
        self.env = os.environ.copy()
        self.env.update(
            PATH=str(self.bin) + os.pathsep + self.env["PATH"],
            FAKE_REMOTE_HOME=str(self.remote.parent),
            REAL_RSYNC=shutil.which("rsync"),
        )

    def write_executable(self, name, content):
        path = self.bin / name
        path.write_text(content, encoding="utf-8")
        path.chmod(0o755)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.remote), *args], check=True,
                       capture_output=True, text=True)

    def run_script(self, name, input=None):
        return subprocess.run(
            ["sh", str(self.local / name)], input=input, text=True,
            capture_output=True, env=self.env
        )

    def prepare_copy(self):
        for name in ("start.sh", "setup.sh"):
            shutil.copy(ROOT / name, self.local / name)
        for name in ("README.md", "LICENSE"):
            shutil.copyfile(ROOT / name, self.local / name)
        shutil.copytree(ROOT / "deploy", self.local / "deploy")
        shutil.copytree(ROOT / "src/rgb_frame_driver", self.local / "src/rgb_frame_driver")
        source = self.local / "src" / "led_matrix"
        source.mkdir(parents=True)
        (source / "new.py").write_text("value = 1\n", encoding="utf-8")
        (source / "ignored.txt").write_text("not Python", encoding="utf-8")
        shutil.copytree(ROOT / "src/led_matrix/web", source / "web")
        shutil.copytree(ROOT / "src/led_matrix/sayings", source / "sayings")
        (source / "modules").mkdir()
        shutil.copyfile(ROOT / "src/led_matrix/modules/sayings.py", source / "modules/sayings.py")
        shutil.copyfile(ROOT / "src/led_matrix/art_catalog.py", source / "art_catalog.py")
        artwork = self.local / "images"
        (artwork / "seasonal").mkdir(parents=True)
        (artwork / "seasonal/santa-sleigh.png").write_bytes(b"bundled scene image")
        (artwork / "fantasy").mkdir()
        master = artwork / "fantasy/sample.png"
        Image.new("RGB", (2048, 2048), "blue").save(master)
        item = dict(id="fantasy/sample", file="fantasy/sample.png", title="Sample",
                    category="Fantasy", description="Blue sky", **metadata(master))
        (artwork / "catalog.json").write_text(json.dumps(dict(version=1, images=[item])))
        (artwork / "unfinished.part").touch()
        (self.local / "archive").mkdir()
        (self.local / "archive/original.png").touch()
        cache = source / "__pycache__"
        cache.mkdir()
        (cache / "cached.py").write_text("not source", encoding="utf-8")
        (self.local / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (self.local / ".gitignore").write_text(".ledi-assets/\n", encoding="utf-8")
        firmware = self.local / "esp32-inputs"
        (firmware / "src").mkdir(parents=True)
        (firmware / "src/main.cpp").write_text("void setup() {}")
        (firmware / "platformio.ini").write_text("[env:esp32dev]")
        (firmware / ".pio").mkdir()
        (firmware / ".pio/cache").write_text("local cache")
        photo = self.local.parent / "photo.jpg"
        photo.write_bytes(b"photo bytes")
        font = self.local.parent / "font.ttf"
        font.write_bytes(b"font bytes")
        layout = {"windows": [
            {"module": "photo", "content": "../photo.jpg", "visible": False},
            {"module": "clock", "settings": {"font": str(font)}},
        ]}
        (self.local / "layout.json").write_text(json.dumps(layout), encoding="utf-8")
        return layout

    def test_copy_rewrites_referenced_assets_without_changing_local_layout(self):
        layout = self.prepare_copy()
        result = self.run_script("copy_to_ledi.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Destination: pi@ledi.local:~/led-matrix-panel", result.stdout)
        self.assertIn("Prepared 2 referenced image(s) and font(s).", result.stdout)
        self.assertIn("[5/5] Synchronizing the adjusted layout", result.stdout)
        copied = json.loads((self.remote / "layout.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads((self.local / "layout.json").read_text()), layout)
        self.assertEqual((self.remote / copied["windows"][0]["content"]).read_bytes(),
                         b"photo bytes")
        self.assertEqual((self.remote / copied["windows"][1]["settings"]["font"]).read_bytes(),
                         b"font bytes")
        for name in ("start.sh", "setup.sh"):
            self.assertTrue(os.access(self.remote / name, os.X_OK), name)
        for name in ("README.md", "LICENSE", "deploy/systemd/led-matrix.service", "deploy/systemd/HOWTO.md",
                     "deploy/kiosk.sh", "deploy/room.json"):
            self.assertTrue((self.remote / name).is_file(), name)
        for name in ("__main__.py", "__init__.py", "README.md", "COPYING"):
            self.assertTrue((self.remote / "src/rgb_frame_driver" / name).is_file(), name)
        self.assertTrue((self.remote / "src/led_matrix/new.py").exists())
        for path in (ROOT / "src/led_matrix/sayings").glob("*.txt"):
            self.assertEqual((self.remote / path.relative_to(ROOT)).read_bytes(), path.read_bytes())
        for name in ("index.html", "editor.css", "editor.js", "gallery.js", "preview.html", "controls.js", "kiosk.js"):
            self.assertTrue((self.remote / "src/led_matrix/web" / name).is_file())
        self.assertTrue((self.remote / "esp32-inputs/platformio.ini").exists())
        self.assertTrue((self.remote / "esp32-inputs/src/main.cpp").exists())
        self.assertFalse((self.remote / "esp32-inputs/.pio").exists())
        self.assertEqual((self.remote / "images/seasonal/santa-sleigh.png").read_bytes(),
                         b"bundled scene image")
        self.assertFalse((self.remote / "src/led_matrix/ignored.txt").exists())
        self.assertFalse((self.remote / "src/led_matrix/__pycache__").exists())

        for name in ("images/catalog.json", "images/fantasy/sample.png"):
            self.assertEqual((self.remote / name).read_bytes(), (self.local / name).read_bytes())
        self.assertFalse((self.remote / "archive").exists())
        self.assertFalse((self.remote / "images/unfinished.part").exists())

    def test_copy_rejects_unknown_master_before_transfer(self):
        self.prepare_copy()
        (self.local / "images/fantasy/orphan.png").touch()
        result = self.run_script("copy_to_ledi.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("orphan.png", result.stderr)
        self.assertFalse((self.remote / "images").exists())

    def test_copy_rejects_bad_sayings_before_transferring(self):
        self.prepare_copy()
        (self.local / "src/led_matrix/sayings/fr.txt").write_text("Français\nNo credit\n", encoding="utf-8")
        result = self.run_script("copy_to_ledi.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("fr.txt:2", result.stderr)
        self.assertFalse((self.remote / "src/led_matrix/new.py").exists())

    def test_copy_reuses_socket_and_checks_contents_without_overwriting_settings(self):
        self.prepare_copy()
        settings = self.remote / ".hardware-inputs.json"
        settings.write_text("{}")
        extra = self.local / "src/example.egg-info"
        extra.mkdir()
        (extra / "ignored.py").write_text("skip")
        source = self.local / "src/led_matrix/new.py"
        deployed = self.remote / "src/led_matrix/new.py"
        deployed.parent.mkdir(parents=True)
        deployed.write_text("value = 2\n")
        shutil.copystat(source, deployed)
        result = self.run_script("copy_to_ledi.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        sockets = (self.remote.parent / "sockets").read_text().splitlines()
        self.assertEqual(len(sockets), 4)
        self.assertEqual(len(set(sockets)), 1)
        self.assertFalse(Path(sockets[0]).parent.exists())
        self.assertEqual(deployed.read_bytes(), source.read_bytes())
        self.assertFalse((self.remote / "src/example.egg-info").exists())
        self.assertEqual(settings.read_text(), "{}")

    def test_copy_fails_before_remote_changes_when_asset_is_missing(self):
        self.prepare_copy()
        (self.local.parent / "photo.jpg").unlink()
        result = self.run_script("copy_to_ledi.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Referenced content file not found", result.stderr)
        self.assertFalse((self.remote / "layout.json").exists())

    def test_copy_deploys_all_layout_sets_and_their_assets(self):
        layout = self.prepare_copy()
        (self.local / "holiday-photo.png").write_bytes(b"holiday photo")
        layout.update(active_set="Daily", sets={"Holiday": {"windows": [
            {"module": "photo", "content": "holiday-photo.png", "visible": True},
            {"module": "gallery", "settings": {"photos": ["holiday-photo.png", "../photo.jpg"]}},
        ]}})
        local_path = self.local / "layout.json"
        local_path.write_text(json.dumps(layout), encoding="utf-8")
        result = self.run_script("copy_to_ledi.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        copied = json.loads((self.remote / "layout.json").read_text(encoding="utf-8"))
        self.assertEqual(copied["active_set"], "Daily")
        holiday_photo = copied["sets"]["Holiday"]["windows"][0]["content"]
        self.assertEqual((self.remote / holiday_photo).read_bytes(), b"holiday photo")
        photos = copied["sets"]["Holiday"]["windows"][1]["settings"]["photos"]
        self.assertEqual(photos, [holiday_photo, copied["windows"][0]["content"]])
        self.assertEqual(json.loads(local_path.read_text(encoding="utf-8")), layout)

    def test_reset_requires_confirmation_and_preserves_untracked_files(self):
        tracked = self.remote / "tracked.txt"
        tracked.write_text("staged", encoding="utf-8")
        self.git("add", "tracked.txt")
        tracked.write_text("unstaged", encoding="utf-8")
        untracked = self.remote / "untracked.txt"
        untracked.write_text("keep", encoding="utf-8")
        cancelled = self.run_script("reset_ledi_to_git.sh", input="no\n")
        self.assertNotEqual(cancelled.returncode, 0)
        self.assertEqual(tracked.read_text(), "unstaged")
        result = self.run_script("reset_ledi_to_git.sh", input="RESET\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Current HEAD:", result.stdout)
        self.assertIn("Restoring tracked files to HEAD on ledi.local", result.stdout)
        self.assertEqual(tracked.read_text(), "original")
        self.assertEqual(untracked.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
