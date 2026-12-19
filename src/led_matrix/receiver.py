"""Headless display receiver with an HTTP preview."""

import hashlib
import io
import json
import re
import time
from collections import deque
from datetime import datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from uuid import uuid4

from PIL import Image

from .editor import PAGES, WEB, editor_schema, startup_snapshot, store_asset
from .hardware_control import MAX_REQUEST
from .inputs import BUTTONS, FEEDBACK_SECONDS, draw_feedback, watch_inputs
from .layer_types import FRAME_RATE
from .layout import SIZE, Layout
from .layout_sets import LayoutSets
from .modules.gallery import ALL, BUNDLED, thumbnail
from .registry import MODULES
from .render import active_display, blank_frame, render
from .sync import MAX_ASSET, MAX_LAYOUT, assets
from .system_stats import SystemMonitor
from .weather import WeatherCache

ASSET = re.compile(r"assets/[0-9a-f]{64}")
PREVIEW = b"""<!doctype html><title>LED Matrix</title>
<style>body{background:#161616;display:grid;place-items:center;height:100vh;margin:0}
img{width:90vmin;image-rendering:pixelated}</style>
<img alt="Matrix">
<script src="/preview.js"></script>
<script>watchPreview(document.querySelector('img'), '/frame.png?live')</script>"""


FRAME_INTERVAL = 1 / FRAME_RATE


def next_tick(deadline, now):
    # Skip missed deadlines instead of queueing a burst of late frames.
    deadline += FRAME_INTERVAL
    if deadline < now:
        deadline += (int((now - deadline) / FRAME_INTERVAL) + 1) * FRAME_INTERVAL
    return deadline


class PreviewCache:
    """Serialize browser requests without holding the panel or layout lock."""

    def __init__(self):
        self.lock = Lock()
        self.pixels = None
        self.source = None
        self.data = None
        self.etag = None

    def png(self, source):
        with self.lock:
            if source is not self.source:
                image = source() if callable(source) else source
                # Metadata such as lux can change without affecting the RGB output.
                pixels = (image.size, image.tobytes())
                if pixels != self.pixels:
                    buffer = io.BytesIO()
                    image.save(buffer, format="PNG", compress_level=1)
                    self.data = buffer.getvalue()
                    self.etag = f'"{uuid4().hex}"'
                    self.pixels = pixels
                self.source = source
            return self.data, self.etag


def render_preview(layout, now, elapsed, directory, weather, forecast, states, lux, power, feedback,
                   system_stats=None):
    frame = (render(layout, now, elapsed, directory, weather.get, forecast.get,
                    layer_states=states, ambient_lux=lux, system_stats=system_stats)
             if power else blank_frame(layout))
    if feedback:
        draw_feedback(frame, feedback)
    return frame


def render_tick(layout, now, elapsed, directory, weather, forecast, states, lux, power, feedback,
                system_stats=None):
    """Return a native frame and an optional deferred high-resolution render."""
    frame = (render(layout, now, elapsed, directory, weather.get, forecast.get,
                    layer_states=states, ambient_lux=lux, native=True, system_stats=system_stats)
             if power else Image.new("RGB", (SIZE, SIZE)))
    if feedback:
        draw_feedback(frame, feedback)
    display = active_display(layout)
    if not display or int(display.settings.get("preview_resolution", SIZE)) == SIZE:
        return frame, None

    # Only the panel thread advances simulations and polls weather providers.
    snapshot = {key: value.copy() if isinstance(value, dict) else value.snapshot()
                for key, value in states.items()}
    current = weather.snapshot() if weather else {}
    daily = forecast.snapshot() if forecast else {}
    return frame, partial(render_preview, layout, now, elapsed, directory, current,
                          daily, snapshot, lux, power, feedback, system_stats)


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data=b"", mime="text/plain", etag=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.path.partition("?")[0] == "/editor":
            self.send_header("X-Frame-Options", "DENY")
        if etag is not None:
            self.send_header("ETag", etag)
        if status != 304:
            self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path == "/":
            self.reply(200, PREVIEW, "text/html")
        elif path == "/preview.js":
            self.reply(200, (WEB / "preview.js").read_bytes(), "text/javascript")
        elif path == "/frame.png":
            data, tag = self.server.preview_cache.png(self.server.preview or self.server.frame)
            if self.headers.get("If-None-Match") == tag:
                self.reply(304, etag=tag)
            else:
                self.reply(200, data, "image/png", etag=tag)
        else:
            self.reply(404)


class BrowserPreview(ThreadingHTTPServer):
    """Expose the editor's current frame over a read-only loopback port."""

    def __init__(self, frame):
        self.frame = frame
        self.preview = None
        self.preview_cache = PreviewCache()
        super().__init__(("127.0.0.1", 0), PreviewHandler)
        Thread(target=self.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}/"

    def close(self):
        self.shutdown()
        self.server_close()


class Handler(PreviewHandler):
    def do_GET(self):
        path = self.path.partition("?")[0]
        if path.startswith("/thumbnail/"):
            if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.reply(403)
                return
            name = path[len("/thumbnail/"):]
            if ASSET.fullmatch(name):
                source = self.server.directory / name
            elif re.fullmatch(r"[0-9]{1,6}", name) and int(name) < len(BUNDLED[ALL]):
                source = BUNDLED[ALL][int(name)]
            else:
                self.reply(404)
                return
            try:
                self.reply(200, thumbnail(source, source.stat().st_mtime_ns), "image/png")
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                self.reply(404)
        elif path in PAGES:
            filename, mime = PAGES[path]
            self.reply(200, (WEB / filename).read_bytes(), mime + "; charset=utf-8")
        elif path == "/hardware":
            self.hardware_request("read")
        elif path in ("/inputs", "/modules", "/layout"):
            if not self.control_allowed():
                self.reply(403)
                return
            etag = None
            if path == "/inputs":
                payload = self.server.input_status()
            elif path == "/modules":
                payload = editor_schema(self.server.hardware is not None)
            else:
                try:
                    with self.server.layout_lock:
                        payload = self.server.snapshot()
                        etag = self.server.etag
                except (OSError, ValueError):
                    self.reply(500, b"Cannot import startup assets")
                    return
            self.reply(200, json.dumps(payload).encode(), "application/json", etag)
        else:
            super().do_GET()

    def do_POST(self):
        prefix, _, action = self.path.rpartition("/")
        if prefix == "/assets" and action in ("photo", "font"):
            if not self.control_allowed():
                self.reply(403)
                return
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= MAX_ASSET:
                    self.reply(413)
                    return
                data = self.rfile.read(size)
                if len(data) != size:
                    raise ValueError("Incomplete upload")
                name = store_asset(self.server.directory, data, action)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                self.reply(400, b"Cannot read or store this file")
                return
            self.reply(200, json.dumps({"path": name}).encode(), "application/json")
        elif prefix != "/inputs" or action not in BUTTONS:
            self.reply(404)
        elif not self.control_allowed():
            self.reply(403)
        else:
            self.server.press(action, "editor")
            self.reply(204)

    def do_HEAD(self):
        name = self.path[1:]
        found = ASSET.fullmatch(name) and (self.server.directory / name).is_file()
        self.reply(204 if found else 404)

    def control_allowed(self):
        host = self.headers.get("Host", "").lower()
        if self.server.local_only and host.partition(":")[0] not in ("127.0.0.1", "localhost"):
            return False
        origins = self.headers.get_all("Origin", [])
        return not origins or origins == ["http://" + host]

    def hardware_request(self, action):
        if self.server.hardware is None:
            self.reply(404)
            return
        if not self.control_allowed():
            self.reply(403)
            return
        profile = None
        if action == "apply":
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= MAX_REQUEST:
                    self.reply(413)
                    return
                data = self.rfile.read(size)
                if len(data) != size:
                    raise ValueError("Incomplete hardware profile")
                profile = json.loads(data)
            except (ValueError, RecursionError) as exc:
                self.reply(400, json.dumps({"error": str(exc)}).encode(), "application/json")
                return
        status, response = self.server.hardware.request(action, profile)
        self.reply(status, json.dumps(response).encode(), "application/json")

    def do_PUT(self):
        name = self.path[1:]
        if name == "hardware":
            self.hardware_request("apply")
            return
        if not self.control_allowed():
            self.reply(403)
            return
        if name != "layout" and not ASSET.fullmatch(name):
            self.reply(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= (MAX_LAYOUT if name == "layout" else MAX_ASSET):
                self.reply(413)
                return
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError("Incomplete upload")
            etag = None
            if name == "layout":
                with self.server.layout_lock:
                    if self.headers.get("If-Match", self.server.etag) != self.server.etag:
                        self.reply(412, b"Layout changed on the receiver. Reload before editing.")
                        return
                    if (self.headers.get("X-Resume-Sync") == "1"
                            and self.server.scenes != LayoutSets.single(Layout([]))
                            and self.server.snapshot() != json.loads(data)):
                        self.reply(412, b"Receiver has a different layout")
                        return
                    self.server.accept_layout(data, save=self.headers.get("X-Save-Layout") == "1")
                    if self.headers.get("X-Select-Set") == "1":
                        self.server.scene = self.server.scenes.active
                    etag = self.server.etag
            else:
                if hashlib.sha256(data).hexdigest() != name.split("/")[1]:
                    raise ValueError("Asset digest mismatch")
                store_asset(self.server.directory, data)
        except (ValueError, RecursionError, Image.DecompressionBombError) as exc:
            self.reply(400, str(exc).encode())
            return
        except OSError as exc:
            self.reply(500, str(exc).encode())
            return
        self.reply(204, etag=etag)


class Receiver(ThreadingHTTPServer):
    def __init__(self, directory, port, bind="127.0.0.1",
                 initial_path=None, initial_directory=None, hardware=None):
        self.directory = directory
        self.hardware = hardware
        self.layout_lock = Lock()
        self.power = True
        self.lux = None
        self.system_monitor = SystemMonitor()
        self.feedback = None
        self.feedback_until = 0
        self.session = uuid4().hex
        self.etag = f'"{uuid4().hex}"'
        self.startup = False
        self.portable = None
        self.serial = 0
        self.events = deque(maxlen=32)
        (directory / "assets").mkdir(parents=True, exist_ok=True)
        self.path = directory / "layout.json"
        if self.path.exists():
            scenes, frame_directory = LayoutSets.load(self.path, MODULES), directory
        elif initial_path is not None:
            scenes = (LayoutSets.load(initial_path, MODULES) if initial_path.exists()
                      else LayoutSets.single(Layout.demo()))
            frame_directory = initial_directory or initial_path.parent
            self.startup = True
        else:
            scenes, frame_directory = LayoutSets.single(Layout([])), directory
        self.scenes, self.frame_directory = scenes, frame_directory
        self.saved = (scenes, frame_directory)
        self.scene = scenes.active
        self.preview_cache = PreviewCache()
        self.frame, self.preview = render_tick(self.layout, datetime.now().astimezone(), 0,
                                               frame_directory, {}, {}, {}, None, True, None)
        super().__init__((bind, port), Handler)
        self.local_only = self.server_address[0].startswith("127.")

    @property
    def layout(self):
        return self.scenes.layouts[self.scene]

    def snapshot(self):
        if not self.startup:
            return self.scenes.to_dict()
        if self.portable is None:
            self.portable = startup_snapshot(self.scenes, self.frame_directory, self.directory)
        return self.portable

    def input_status(self):
        with self.layout_lock:
            info = self.frame.info
            brightness = info.get("brightness", {
                "source": "unscaled", "lux": None, "target": 100, "current": 100})
            if not self.power:
                brightness = {"source": "off", "lux": None, "target": 0, "current": 0}
            return {"brightness": brightness, "session": self.session, "etag": self.etag,
                    "gallery": info.get("gallery") if self.power else None,
                    "scene": self.scene, "power": self.power,
                    "motion": None, "lux": self.lux, "system": self.system_monitor.snapshot,
                    "events": list(self.events)}

    def press(self, action, source):
        with self.layout_lock:
            if action == "power":
                self.power = not self.power
                message = "Display on" if self.power else "Display off"
            else:
                names = sorted(self.scenes.layouts, key=str.casefold)
                step = 1 if action == "next" else -1
                self.scene = names[(names.index(self.scene) + step) % len(names)]
                message = self.scene
            self.feedback = message
            self.feedback_until = time.monotonic() + FEEDBACK_SECONDS
            self.serial += 1
            self.events.append({"id": self.serial, "button": action, "source": source, "message": message})

    def set_lux(self, value):
        with self.layout_lock:
            self.lux = value

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(10)
        return connection, address

    def accept_layout(self, data, *, save=False):
        snapshot = json.loads(data)
        candidate = LayoutSets.from_dict(snapshot, MODULES)
        for layout in candidate.layouts.values():
            for window in layout.windows:
                for owner, key in assets(vars(window)):
                    name = owner[key]
                    if not ASSET.fullmatch(name) or not (self.directory / name).is_file():
                        raise ValueError("Missing or invalid asset")
                if "lux_file" in window.settings:
                    raise ValueError("The lux source is local to the receiver")
        changed = (candidate, self.directory) != (self.scenes, self.frame_directory)
        if changed:
            now = datetime.now().astimezone()
            for name, layout in candidate.layouts.items():
                if self.frame_directory != self.directory or self.scenes.layouts.get(name) != layout:
                    render(layout, now, 0, self.directory, native=True)
        if save:
            candidate.save(self.path)
            self.saved = (candidate, self.directory)
        if changed:
            if candidate.active != self.scenes.active or self.scene not in candidate.layouts:
                self.scene = candidate.active
            self.scenes, self.frame_directory = candidate, self.directory
            self.startup = False
            self.portable = None
            self.etag = f'"{uuid4().hex}"'


def serve(directory, port, bind="127.0.0.1", frame_output=None,
          initial_path=None, initial_directory=None, hardware=None, input_options=None):
    weather = WeatherCache()
    forecast = WeatherCache(daily=True)
    layer_states = {}
    with Receiver(directory, port, bind, initial_path, initial_directory, hardware) as server, \
            watch_inputs(input_options or {}, server.press, server.set_lux), server.system_monitor.watch():
        print(f"Preview: http://{bind}:{server.server_port}/", flush=True)
        print(f"Editor: http://{bind}:{server.server_port}/editor", flush=True)
        start = time.monotonic()
        published = (server.scenes, server.frame_directory)
        deadline = changed = start
        previous_scene = server.scene
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            while True:
                now = time.monotonic()
                with server.layout_lock:
                    current = (server.scenes, server.frame_directory)
                    scene, layout = server.scene, server.layout
                    power, lux = server.power, server.lux
                    feedback = server.feedback if now < server.feedback_until else None
                if published != current:
                    published = current
                    changed = now
                if server.saved != published and now - changed >= 2:
                    try:
                        with server.layout_lock:
                            if published == (server.scenes, server.frame_directory) and server.saved != published:
                                published[0].save(server.path)
                                server.saved = published
                    except OSError as exc:
                        print(f"Cannot persist layout: {exc}", flush=True)
                        changed = now
                if previous_scene != scene:
                    layer_states.clear()
                    previous_scene = scene
                frame, preview = render_tick(layout, datetime.now().astimezone(), now-start,
                                             current[1], weather, forecast, layer_states, lux, power, feedback,
                                             server.system_monitor.snapshot)
                server.frame, server.preview = frame, preview
                if frame_output is not None:
                    frame_output(frame, layout)
                finished = time.monotonic()
                deadline = next_tick(deadline, finished)
                time.sleep(max(0, deadline - finished))
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            weather.close()
            forecast.close()
            with server.layout_lock:
                if server.saved != (server.scenes, server.frame_directory):
                    server.scenes.save(server.path)
