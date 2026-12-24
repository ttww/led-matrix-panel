"""Per-receiver PNG reuse and stateless, per-browser layer updates."""

from base64 import b64encode
from collections import OrderedDict
from hashlib import blake2b
from io import BytesIO
import json
from threading import Lock

from PIL import Image

from .displays import combined
from .inputs import draw_feedback
from .modules.display import calibration_chart, color_table, output_frame
from .render import display_settings, prepare_layers
from .settings import settings_for


def digest(data):
    return blake2b(data, digest_size=16).hexdigest()


class SceneTooLarge(Exception):
    """Use the flat preview when retaining all decoded tiles would be expensive."""


class StreamCache:
    """Track only tokens and decoded sizes. The client owns the images."""

    def __init__(self):
        self.tokens = OrderedDict()
        self.status = None

    def update(self, layers):
        active = set()
        for layer in layers:
            token = layer["token"]
            self.tokens[token] = layer["width"] * layer["height"] * 4
            self.tokens.move_to_end(token)
            active.add(token)
        # Keep the entire scene, plus a bounded history for blinks and other loops.
        budget = sum(n for token, n in self.tokens.items() if token not in active)
        dropped = []
        while budget > 16 * 1024**2 or len(self.tokens) > len(active) + 32:
            token, n = self.tokens.popitem(last=False)
            budget -= n
            dropped.append(token)
        return dropped


class WebLayers:
    def __init__(self):
        self.lock = Lock()
        self.tiles = OrderedDict()
        self.used = 0

    def tile(self, slot, key, draw):
        previous = self.tiles.get(slot)
        if previous:
            self.tiles.move_to_end(slot)
            if key is not None and previous[0] == key:
                return previous[1:]
        image = draw()
        if image is None:
            return None, None
        token = f"{image.width}x{image.height}-{image.mode}-{digest(image.tobytes())}"
        if previous and previous[1] == token:
            data = previous[2]
        else:
            buffer = BytesIO()
            image.save(buffer, "PNG", compress_level=1)
            data = buffer.getvalue()
        self.tiles[slot] = key, token, data
        self.used += len(data) - (len(previous[2]) if previous else 0)
        while self.used > 32 * 1024**2 or len(self.tiles) > 96:
            self.used -= len(self.tiles.popitem(last=False)[1][2])
        return token, data

    def collect(self, layout, now, elapsed, directory, weather, forecast, snapshot, photo_cache,
                revision, size, known, etag, *, power, feedback, system_stats, brightness,
                device=None, stream=None, status=None):
        settings = combined(layout.output, device) if device is not None else display_settings(layout)
        display = settings_for("display", settings)
        if device is not None:
            brightness = display["brightness"]
            if display["pattern"] == "layout":
                brightness *= display["factor"] / 100
        size = size or (int(display["preview_resolution"]),) * 2
        layers, images = [], []
        filters = [display["saturation"], display["contrast"], brightness] if power else [100] * 3

        def add(identifier, position, dimensions, opacity, key, draw, role="widget", variant=None):
            token, data = self.tile((size, role, identifier, variant), key, draw)
            if data is not None:
                layers.append(dict(id=identifier, role=role, x=position[0], y=position[1],
                                   width=dimensions[0], height=dimensions[1], opacity=opacity, token=token))
                images.append(data)

        # Only HTTP threads enter this lock. The panel publishes immutable snapshots.
        with self.lock:
            if power and display["pattern"] == "layout":
                states = {k: v.copy() if isinstance(v, dict) else v for k, v in snapshot.items()}
                widgets = list(prepare_layers(layout, display, size, now, elapsed, directory, weather.get,
                                              forecast.get, states, system_stats, {}, photo_cache))
                pixels = sum(layer.size[0] * layer.size[1] for layer in widgets)
                if pixels + (size[0] * size[1] if feedback else 0) > 16 * 1024**2:
                    raise SceneTooLarge
                for layer in widgets:
                    # Alternate between two independent cache slots for a blinking colon.
                    blink = layer.window.module == "clock" and layer.settings["blink_separators"] == "on"
                    add(layer.window.id, layer.position, layer.target_size, layer.window.opacity, layer.key, layer.draw,
                        variant=now.microsecond < 500_000 if blink else None)
            elif power:
                filters = [100, 100, 100]
                # A kiosk is an output device. Editor previews use the original chart.
                reference = display["pattern"] == "color calibration" and status is None
                if reference:
                    feedback = None

                def pattern():
                    if reference:
                        return calibration_chart(size)
                    return output_frame(Image.new("RGB", size), now, directory,
                                        dict(display, mode="manual", brightness=brightness), None)
                add(None, (0, 0), size, 100, "reference" if reference else None, pattern, "pattern")
            if feedback:
                def notice():
                    image = Image.new("RGBA", size)
                    draw_feedback(image, feedback)
                    return image
                add(None, (0, 0), size, 100, feedback, notice, "feedback")

        meta = dict(width=size[0], height=size[1], revision=revision, filters=filters, layers=layers)
        if power and display["pattern"] == "layout":
            table = color_table(display)
            if table is not None:
                meta["calibration"] = b64encode(table).decode("ascii")
        if status is not None:
            meta["kiosk"] = status
        tag = '"' + digest(json.dumps(meta).encode()) + '"'
        if tag == etag:
            return None, tag
        # The ETag describes the decoded scene, independent of each client's cache.
        if stream is not None:
            if status == stream.status:
                meta.pop("kiosk", None)
            stream.status = status
            known = set(stream.tokens)
            meta["drop"] = stream.update(layers)
        parts = []
        for layer, data in zip(layers, images):
            layer["length"] = 0 if layer["token"] in known else len(data)
            if layer["length"]:
                parts.append(data)
                known.add(layer["token"])
        return b"".join([json.dumps(meta, separators=(",", ":")).encode(), b"\n", *parts]), tag
