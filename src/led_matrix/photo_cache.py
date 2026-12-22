"""Receiver-local fitted images and a single prioritized slide preparation worker."""

import hashlib
import os
from collections import Counter, OrderedDict, deque
from concurrent.futures import Future
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Condition, Thread

from PIL import Image

from .image_cache import ImageCache


@lru_cache(maxsize=2048)
def content_hash(path, fingerprint):
    # Re-hash only when the file changes, including replacements preserving mtime.
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(262144), b""):
            digest.update(chunk)
    return digest.hexdigest()


def key_for(path, size, mode, zoom, resample):
    fingerprint = None
    if path:
        stat = path.stat()
        fingerprint = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
    return path, fingerprint, size, mode, zoom, resample


class PhotoCache:
    def __init__(self, resize, directory=None, disk_limit=512 * 1024**2):
        self.resize = resize
        self.directory = directory
        self.disk_limit = disk_limit
        self.memory = ImageCache(32 * 1024**2)
        self.lock = Condition()
        self.pending = OrderedDict()
        self.loading = {}
        self.worker = None
        self.closed = False
        self.generation = 0
        self.counts = Counter()
        self.error = None
        self.batch = deque()
        self.total = self.done = self.failed = 0
        self.preparing = False
        self.disk = OrderedDict()
        self.used = 0
        if directory:
            try:
                entries = [(p.stat(), p) for p in directory.glob("[0-9a-f]" * 64 + ".png")]
                for stat, path in sorted(entries, key=lambda pair: pair[0].st_mtime_ns):
                    self.disk[path] = stat.st_size
                    self.used += stat.st_size
                self._prune()
            except OSError as exc:
                self.error = str(exc)

    def _prune(self):
        while self.used > self.disk_limit:
            path = next(iter(self.disk))
            path.unlink(missing_ok=True)
            self.used -= self.disk.pop(path)

    def _write(self, target, image, generation):
        self.directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.directory, delete=False) as temp:
            path = Path(temp.name)
        try:
            image.save(path, format="PNG", compress_level=2)
            size = path.stat().st_size
            with self.lock:
                if generation != self.generation or self.closed or size > self.disk_limit:
                    return
                path.replace(target)
                self.used += size - self.disk.pop(target, 0)
                self.disk[target] = size
                self._prune()
        finally:
            path.unlink(missing_ok=True)

    def _source_hash(self, path, stamp, generation):
        # Keep one record per source path, shared across all fitted variants.
        name = hashlib.sha256(os.fsencode(path.absolute())).hexdigest()
        record = self.directory / (name + ".sha256")
        try:
            saved = record.read_bytes()
            digest = saved[:32]
            if saved[32:] == hashlib.sha256(repr(stamp).encode() + digest).digest():
                return digest.hex()
        except OSError:
            pass

        value = content_hash(path, stamp)
        digest = bytes.fromhex(value)
        checksum = hashlib.sha256(repr(stamp).encode() + digest).digest()
        pending = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.directory, delete=False) as temp:
                pending = Path(temp.name)
                temp.write(digest + checksum)
            with self.lock:
                if generation == self.generation and not self.closed:
                    pending.replace(record)
        except OSError as exc:
            with self.lock:
                self.error = str(exc)
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)
        return value

    def _load(self, key, generation):
        path, stamp, size, mode, zoom, resample = key
        target = None
        if self.directory and path:
            source = self._source_hash(path, stamp, generation)
            token = f"v1:{source}:{size}:{mode}:{zoom}:{int(resample)}"
            target = self.directory / (hashlib.sha256(token.encode()).hexdigest() + ".png")
            try:
                with Image.open(target, formats=["PNG"]) as saved:
                    if saved.mode != "RGBA" or any(n > max(1, round(d * zoom / 100))
                                                   for n, d in zip(saved.size, size)):
                        raise ValueError("Invalid cached image")
                    saved.load()
                    return saved.copy(), "disk_hits"
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                pass
        image = self.resize(path, size, mode, zoom, resample)
        if target and key == key_for(path, size, mode, zoom, resample):
            try:
                self._write(target, image, generation)
            except OSError as exc:
                with self.lock:
                    self.error = str(exc)
                return image, "write_errors"
        return image, "misses"

    def get(self, *args):
        return self._get(key_for(*args), "display")

    def _get(self, key, reason, generation=None):
        with self.lock:
            if generation is not None and (generation != self.generation or self.closed):
                return
            generation = self.generation
            image = self.memory.get(key)
            if image is not None:
                if reason == "display":
                    self.counts["ram_hits"] += 1
                return image
            job = generation, key
            future = self.loading.get(job)
            owner = future is None
            if owner:
                self.loading[job] = future = Future()
        # Wait only for this exact transformation. Other frames can use RAM meanwhile.
        if not owner:
            image = future.result()
            with self.lock:
                if generation == self.generation and reason == "display":
                    self.memory.put(key, image)
                    self.counts["misses"] += 1
            return image
        try:
            image, result = self._load(key, generation)
            with self.lock:
                if generation == self.generation:
                    if reason != "warm":
                        self.memory.put(key, image)
                    if reason == "display":
                        self.counts["misses" if result == "write_errors" else result] += 1
                    elif reason == "prefetch":
                        self.counts["prefetched"] += 1
                    elif result == "write_errors":
                        self.failed += 1
            future.set_result(image)
            return image
        except Exception as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                del self.loading[job]

    def _wake(self):
        if not self.worker:
            self.worker = Thread(target=self._run, name="slide-preparation", daemon=True)
            self.worker.start()
        self.lock.notify()

    def prefetch(self, *args):
        try:
            key = key_for(*args)
        except OSError:
            return
        with self.lock:
            if (self.closed or key in self.pending or (self.generation, key) in self.loading
                    or self.memory.get(key) is not None):
                return
            self.pending[key] = args
            if len(self.pending) > 16:
                self.pending.popitem(last=False)
            self._wake()

    def warm(self, paths, size, resample):
        with self.lock:
            if self.closed or self.preparing:
                return
            self.batch = deque((path, size, "fit", 100, resample) for path in paths)
            self.total = len(self.batch)
            self.done = self.failed = 0
            self.preparing = bool(self.batch)
            self._wake()

    def _run(self):
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.closed or self.pending or self.batch)
                if self.closed:
                    return
                batch = self.batch
                generation = self.generation
                warm = not self.pending
                args = batch.popleft() if warm else self.pending.popitem(last=False)[1]
            failed = False
            try:
                self._get(key_for(*args), "warm" if warm else "prefetch", generation)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                failed = True
                with self.lock:
                    self.error = str(exc)
            with self.lock:
                if warm and batch is self.batch:
                    self.done += 1
                    self.failed += int(failed)
                    self.preparing = bool(batch)

    def cancel(self):
        with self.lock:
            self.batch = deque()
            self.preparing = False

    def clear(self):
        with self.lock:
            self.cancel()
            self.generation += 1
            self.pending.clear()
            self.memory.clear()
            self.counts.clear()
            self.error = None
            self.total = self.done = self.failed = 0
            if self.directory:
                for record in self.directory.glob("[0-9a-f]" * 64 + ".sha256"):
                    record.unlink(missing_ok=True)
            for path in list(self.disk):
                path.unlink(missing_ok=True)
                self.used -= self.disk.pop(path)

    def status(self):
        with self.lock:
            return dict(ram=self.memory.stats(),
                        disk=dict(entries=len(self.disk), bytes=self.used, limit=self.disk_limit),
                        warming=self.preparing, total=self.total, done=self.done,
                        failed=self.failed, error=self.error,
                        **{k: self.counts[k] for k in ("ram_hits", "disk_hits", "misses", "prefetched")})

    def close(self):
        with self.lock:
            self.closed = True
            self.lock.notify_all()
        if self.worker:
            self.worker.join()
