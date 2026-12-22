"""Bound the pixel storage of shared, read-only Pillow images."""

from collections import OrderedDict
from threading import Lock


class ImageCache:
    def __init__(self, limit):
        self.limit = limit
        self.used = 0
        self.entries = OrderedDict()
        self.lock = Lock()

    def get(self, key):
        with self.lock:
            if key in self.entries:
                self.entries.move_to_end(key)
                return self.entries[key][0]

    def put(self, key, image):
        # Pillow stores RGB and RGBA pixels in four-byte slots.
        cost = image.width * image.height * 4
        with self.lock:
            if key in self.entries:
                self.used -= self.entries.pop(key)[1]
            if cost > self.limit:
                return
            while self.used + cost > self.limit or len(self.entries) >= 1024:
                self.used -= self.entries.popitem(last=False)[1][1]
            self.entries[key] = image, cost
            self.used += cost

    def clear(self):
        with self.lock:
            self.entries.clear()
            self.used = 0

    def stats(self):
        with self.lock:
            return {"entries": len(self.entries), "bytes": self.used, "limit": self.limit}
