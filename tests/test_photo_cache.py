import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from PIL import Image

from led_matrix.layout import Layout, Window
from led_matrix.modules.photo import resize_photo
from led_matrix.photo_cache import PhotoCache
from led_matrix.render import render


class PhotoCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.disk = self.root / "cache"
        self.paths = []
        for color in ("red", "green", "blue", "yellow"):
            path = self.root / (color + ".png")
            Image.new("RGB", (40, 25), color).save(path)
            self.paths.append(path)
        self.args = (self.paths[0], (20, 20), "fit", 100, Image.Resampling.LANCZOS)
        self.resize = Mock(wraps=resize_photo)

    def cache(self, **kwargs):
        cache = PhotoCache(self.resize, self.disk, **kwargs)
        self.addCleanup(cache.close)
        return cache

    def wait(self, check):
        deadline = time.monotonic() + 3
        while not check():
            if time.monotonic() >= deadline:
                self.fail("Background image processing did not finish")
            time.sleep(.01)

    def test_persistent_hit_and_repair(self):
        cache = self.cache()
        image = cache.get(*self.args)
        self.assertIs(cache.get(*self.args), image)
        self.assertEqual(cache.status()["ram_hits"], 1)
        restarted = self.cache()
        self.assertEqual(restarted.get(*self.args), image)
        self.assertEqual(restarted.status()["disk_hits"], 1)
        self.assertEqual(self.resize.call_count, 1)
        file, = self.disk.glob("*.png")
        file.write_bytes(b"broken")
        self.assertEqual(self.cache().get(*self.args), image)
        self.assertEqual(self.resize.call_count, 2)
        with Image.open(file) as fixed:
            fixed.verify()

    def test_restart_skips_source_read_and_repairs_corrupt_hash(self):
        image = self.cache().get(*self.args)
        record, = self.disk.glob("*.sha256")
        saved = record.read_bytes()
        with patch("led_matrix.photo_cache.content_hash", side_effect=AssertionError):
            self.assertEqual(self.cache().get(*self.args), image)
        record.write_bytes(bytes(64))
        self.assertEqual(self.cache().get(*self.args), image)
        self.assertEqual(record.read_bytes(), saved)
        self.assertEqual(self.resize.call_count, 1)

    def test_keys_and_replacement_with_preserved_mtime(self):
        cache = self.cache()
        path, size, mode, zoom, method = self.args
        first = cache.get(*self.args)
        cache.get(path, (21, 20), mode, zoom, method)
        cache.get(path, size, "fill", zoom, method)
        cache.get(path, size, mode, 120, method)
        cache.get(path, size, mode, zoom, Image.Resampling.BOX)
        stat = path.stat()
        self.paths[1].replace(path)
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        self.assertNotEqual(first, cache.get(*self.args))
        self.assertEqual(cache.status()["disk"]["entries"], 6)
        sentinel = self.disk / "other.png"
        sentinel.touch()
        cache.clear()
        self.assertEqual(list(self.disk.iterdir()), [sentinel])
        self.assertEqual(cache.status()["ram"]["entries"], 0)

    def test_disk_limit_and_read_only_fallback(self):
        cache = self.cache(disk_limit=140)
        for path in self.paths:
            cache.get(path, *self.args[1:])
        self.assertLessEqual(cache.status()["disk"]["bytes"], 140)
        self.assertEqual(len(list(self.disk.glob("*.png"))), 1)
        cache.clear()
        self.disk.rmdir()
        self.disk.touch()
        self.assertEqual(cache.get(*self.args), resize_photo(*self.args))
        self.assertTrue(cache.status()["error"])

    def blocking_worker(self):
        started, release = Event(), Event()

        def slow(*args):
            started.set()
            release.wait(3)
            return resize_photo(*args)

        self.resize.side_effect = slow
        cache = self.cache()
        self.addCleanup(release.set)
        cache.warm(self.paths[:2], self.args[1], self.args[-1])
        self.assertTrue(started.wait(3))
        return cache, release

    def test_prefetch_has_priority_and_deduplicates(self):
        cache, release = self.blocking_worker()
        for path in self.paths[2:] * 2:
            cache.prefetch(path, *self.args[1:])
        release.set()
        self.wait(lambda: not cache.status()["warming"])
        self.assertEqual([call.args[0] for call in self.resize.call_args_list],
                         [self.paths[i] for i in [0, 2, 3, 1]])
        self.assertEqual(cache.status()["prefetched"], 2)
        self.assertEqual(cache.status()["done"], 2)
        self.assertEqual(cache.status()["ram"]["entries"], 2)
        self.assertEqual(cache.status()["disk"]["entries"], 4)

    def test_clear_during_preparation_discards_inflight_results(self):
        cache, release = self.blocking_worker()
        cache.clear()
        release.set()
        cache.close()
        self.assertFalse(cache.status()["warming"])
        self.assertEqual(list(self.disk.glob("*.png")), [])

    def test_gallery_next_frame_uses_prefetch(self):
        cache = self.cache()
        settings = {"collections": ["My Photos"], "photos": [path.name for path in self.paths]}
        layout = Layout([Window("Gallery", "gallery", 0, 0, 128, 128, settings=settings)])
        for slot in range(2):
            render(layout, datetime.fromtimestamp(10 * slot), 0, self.root, photo_cache=cache)
            self.wait(lambda: cache.status()["prefetched"] == slot + 1)
        self.assertEqual(cache.status()["ram_hits"], 1)
        self.assertEqual(cache.status()["misses"], 1)
