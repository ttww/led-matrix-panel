"""Audio playback and library tests without a physical sound device."""

import io
import tempfile
import time
import unittest
import wave
from datetime import datetime
from pathlib import Path
from threading import Event
from unittest.mock import patch

from led_matrix.sounds import (DEFAULTS, RATE, Sounds, devices, gain, output, pcm, quiet,
                               tone, validate_config, validate_sound)


def clip():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", ""))
        stream.writeframes(tone("ding"))
    return buf.getvalue()


class AudioTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.audio = Sounds(self.root)
        self.addCleanup(self.audio.close)

    def test_device_ids_survive_number_changes_and_disconnect(self):
        for index in (1, 3):
            (self.root / "pcm").write_text(f"0{index}-00: Headphones : bcm2835 : playback 8\n"
                                          "00-00: HDMI : HDMI : playback 1\n02-00: mic : mic : capture 1\n")
            folder = self.root / f"card{index}"
            folder.mkdir()
            (folder / "id").write_text("Headphones\n")
            self.assertEqual(output(DEFAULTS, devices(self.root)), "Headphones:0")
        self.assertIsNone(output(dict(DEFAULTS, device="USB:0"), devices(self.root)))
        self.assertIsNone(output(DEFAULTS, {"vc4hdmi:0": "HDMI"}))
        self.assertEqual(output(DEFAULTS, {"Device:0": "USB"}), "Device:0")

    def test_ir_click_is_short_and_skips_busy_or_muted_output(self):
        self.assertEqual(len(tone("click")), 2 * round(.024 * RATE))
        played = Event()
        with patch.object(self.audio, "play", side_effect=lambda job: played.set()) as play:
            self.audio.config["mute"] = True
            self.audio.ir_click()
            self.assertIsNone(self.audio.worker)
            self.audio.config["mute"] = False
            with self.audio.cv:
                self.audio.ir_click()
                self.audio.ir_click()
                self.assertEqual(len(self.audio.pending), 1)
                self.assertEqual(self.audio.pending[0].action["sound"], "click")
            self.assertTrue(played.wait(1))
            play.assert_called_once()

    def test_santa_clip_is_available_without_upload(self):
        validate_sound({"sound": "hohohoho"})
        self.assertIn("hohohoho", self.audio.library())
        self.assertGreater(len(tone("hohohoho")), 2 * RATE)

    def test_quiet_hours_and_mute(self):
        cfg = dict(DEFAULTS, quiet=True, quiet_volume=10)
        evening = datetime(2026, 12, 21, 22)
        self.assertTrue(quiet(cfg, evening))
        self.assertTrue(quiet(cfg, evening.replace(hour=6)))
        self.assertFalse(quiet(cfg, evening.replace(hour=7)))
        self.assertEqual(gain(cfg, {"volume": 50}, evening), .05)
        action = {"volume": 50, "respect_quiet": False}
        self.assertEqual(gain(cfg, action, evening), .15)
        self.assertEqual(gain(dict(cfg, mute=True), action, evening), 0)

    def test_library_stable_id_and_references(self):
        key = self.audio.upload("Test clip", clip())
        self.audio.edit(key, "Renamed", [])
        self.audio.configure(dict(DEFAULTS, volume=16))
        loaded = Sounds(self.root)
        self.assertEqual(loaded.library()[key], "Renamed")
        self.assertEqual(loaded.config["volume"], 16)
        with self.assertRaises(ValueError):
            loaded.edit(key, None, [{"actions": [{"sound": key}]}])
        loaded.edit(key, None, [])
        self.assertNotIn(key, loaded.library())
        self.assertEqual(pcm(clip()), tone("ding"))

    def test_validation(self):
        for values in ({"volume": 101}, {"device": "../../etc/passwd"}, {"to": "25:00"}, {"mute": 1}):
            with self.assertRaises(ValueError):
                validate_config(dict(DEFAULTS, **values))
        for values in ({"count": 0}, {"sound": "../beep"}, {"mode": "bad"}, {"priority": True},
                       {"interval": -1}, {"respect_quiet": 1}, {"command": "ls"}):
            with self.assertRaises(ValueError):
                validate_sound({"sound": "chime", **values})
        for bad in (b"not a wav", clip()[:-10]):
            with self.assertRaises(ValueError):
                self.audio.upload("Broken", bad)

    def test_start_retrigger_cooldown_and_silent_test(self):
        a = self.audio
        actions = [(("Door", 0), {"sound": "chime", "cooldown": 10})]
        with patch.object(a, "enqueue") as enqueue:
            a.sync({"Door": 5}, actions, 0, {"Door"})
            enqueue.assert_not_called()
            a.sync({"Door": 6}, actions, 1, set())
            a.sync({"Door": 6}, actions, 2, set())
            a.sync({"Door": 8}, actions, 3, set())
            self.assertEqual(enqueue.call_count, 1)
            a.sync({"Door": 17}, actions, 12, set())
            self.assertEqual(enqueue.call_count, 2)

    def test_repeat_and_loop_cancel(self):
        a = self.audio
        ready, end = Event(), Event()
        calls = []
        def play(job):
            calls.append(job.action["sound"])
            if job.continuous:
                ready.set()
                if job.cancelled.wait(2):
                    end.set()
        with patch.object(a, "play", play):
            a.sync({"A": None, "B": None}, [
                (("A", 0), {"sound": "ding", "mode": "repeat", "count": 3, "interval": 0}),
                (("B", 0), {"sound": "gong", "mode": "loop", "priority": 10})], time.monotonic(), set())
            self.assertTrue(ready.wait(2))
            self.assertEqual(calls, ["ding", "ding", "ding", "gong"])
            a.sync({}, [], time.monotonic(), set())
            self.assertTrue(end.wait(2))

    def test_priority_interrupt_and_stop(self):
        a = self.audio
        low, high, resumed = Event(), Event(), Event()
        def play(job):
            if job.action["sound"] == "alert":
                high.set()
            else:
                (resumed if low.is_set() else low).set()
                job.cancelled.wait(2)
        with patch.object(a, "play", play):
            actions = [(("A", 0), {"sound": "chime", "mode": "active"})]
            a.sync({"A": None}, actions, time.monotonic(), set())
            self.assertTrue(low.wait(2))
            actions.append((("B", 0), {"sound": "alert", "priority": 90}))
            a.sync({"A": None, "B": None}, actions, time.monotonic(), set())
            self.assertTrue(high.wait(2))
            self.assertTrue(resumed.wait(2))
            a.sync({"Stop": None}, [(("Stop", 0), {"stop_sound": True})], time.monotonic(), set())
            self.assertFalse(a.pending)
