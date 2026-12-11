"""Headless display receiver with an HTTP preview."""

import hashlib
import io
import json
import re
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from uuid import uuid4

from PIL import Image

from .hardware_control import MAX_REQUEST
from .inputs import BUTTONS, FEEDBACK_SECONDS, draw_feedback, watch_inputs
from .layout import Layout, SIZE
from .layout_sets import LayoutSets
from .registry import MODULES
from .render import render
from .sync import MAX_ASSET, MAX_LAYOUT, assets
from .weather import WeatherCache

ASSET = re.compile(r"assets/[0-9a-f]{64}")
PREVIEW = b"""<!doctype html><title>LED Matrix</title>
<style>body{background:#161616;display:grid;place-items:center;height:100vh;margin:0}
img{width:90vmin;image-rendering:pixelated}</style>
<img alt="Matrix" onload="setTimeout(refresh,100)" onerror="setTimeout(refresh,1000)">
<script>function refresh(){document.querySelector('img').src='/frame.png?'+Date.now()}refresh()</script>"""


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data=b"", mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path == "/":
            self.reply(200, PREVIEW, "text/html")
        elif path == "/frame.png":
            buffer = io.BytesIO()
            self.server.frame.save(buffer, format="PNG")
            self.reply(200, buffer.getvalue(), "image/png")
        else:
            self.reply(404)


class BrowserPreview(ThreadingHTTPServer):
    """Expose the editor's current frame over a read-only loopback port."""

    def __init__(self, frame):
        self.frame = frame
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
        if path == "/hardware":
            self.hardware_request("read")
        elif path == "/inputs":
            if self.control_allowed():
                self.reply(200, json.dumps(self.server.input_status()).encode(), "application/json")
            else:
                self.reply(403)
        else:
            super().do_GET()

    def do_POST(self):
        prefix, _, action = self.path.rpartition("/")
        if prefix != "/inputs" or action not in BUTTONS:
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
        host = self.headers.get("Host", "").partition(":")[0].lower()
        return not self.headers.get("Origin") and (
            not self.server.local_only or host in ("127.0.0.1", "localhost"))

    def hardware_request(self, action):
        if self.server.hardware is None:
            self.reply(404)
            return
        if not self.control_allowed():
            self.reply(403)
            return
        profile = None
        if action in ("apply", "apply_inputs"):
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
        if action == "apply_inputs":
            status, response = self.server.hardware.request(action, profile, prepare=self.server.gpio.prepare)
        else:
            status, response = self.server.hardware.request(action, profile)
        self.reply(status, json.dumps(response).encode(), "application/json")

    def do_PUT(self):
        name = self.path[1:]
        if name == "hardware":
            self.hardware_request("apply")
            return
        if name == "hardware/inputs":
            self.hardware_request("apply_inputs")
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
            with self.server.layout_lock:
                if name == "layout":
                    self.server.accept_layout(data)
                else:
                    if hashlib.sha256(data).hexdigest() != name.split("/")[1]:
                        raise ValueError("Asset digest mismatch")
                    path = self.server.directory / name
                    if not path.exists():
                        temporary = path.with_suffix(".part")
                        temporary.write_bytes(data)
                        temporary.replace(path)
        except (ValueError, RecursionError, Image.DecompressionBombError) as exc:
            self.reply(400, str(exc).encode())
            return
        except OSError as exc:
            self.reply(500, str(exc).encode())
            return
        self.reply(204)


class Receiver(ThreadingHTTPServer):
    def __init__(self, directory, port, bind="127.0.0.1",
                 initial_path=None, initial_directory=None, hardware=None):
        self.directory = directory
        self.hardware = hardware
        self.layout_lock = Lock()
        self.power = True
        self.motion = self.lux = None
        self.feedback = None
        self.feedback_until = 0
        self.session = uuid4().hex
        self.serial = 0
        self.events = deque(maxlen=32)
        (directory / "assets").mkdir(parents=True, exist_ok=True)
        self.path = directory / "layout.json"
        if self.path.exists():
            scenes, frame_directory = LayoutSets.load(self.path, MODULES), directory
        elif initial_path is not None:
            scenes = (LayoutSets.load(initial_path, MODULES) if initial_path.exists()
                      else LayoutSets.single(Layout.demo()))
            frame_directory = initial_directory
        else:
            scenes, frame_directory = LayoutSets.single(Layout([])), directory
        self.scenes, self.frame_directory = scenes, frame_directory
        self.scene = scenes.active
        self.frame = render(self.layout, datetime.now().astimezone(), 0, frame_directory)
        super().__init__((bind, port), Handler)
        self.local_only = self.server_address[0].startswith("127.")

    @property
    def layout(self):
        return self.scenes.layouts[self.scene]

    def input_status(self):
        with self.layout_lock:
            return {"session": self.session, "scene": self.scene, "power": self.power,
                    "motion": self.motion, "lux": self.lux, "events": list(self.events)}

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

    def set_motion(self, value):
        with self.layout_lock:
            self.motion = value

    def set_lux(self, value):
        with self.layout_lock:
            self.lux = value

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(10)
        return connection, address

    def accept_layout(self, data):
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
        if (candidate, self.directory) != (self.scenes, self.frame_directory):
            now = datetime.now().astimezone()
            for name, layout in candidate.layouts.items():
                if self.frame_directory != self.directory or self.scenes.layouts.get(name) != layout:
                    render(layout, now, 0, self.directory)
            if candidate.active != self.scenes.active or self.scene not in candidate.layouts:
                self.scene = candidate.active
            self.scenes, self.frame_directory = candidate, self.directory


def serve(directory, port, bind="127.0.0.1", frame_output=None,
          initial_path=None, initial_directory=None, hardware=None, input_options=None):
    weather = WeatherCache()
    forecast = WeatherCache(daily=True)
    layer_states = {}
    with Receiver(directory, port, bind, initial_path, initial_directory, hardware) as server, \
            watch_inputs(input_options or {}, server.press, server.set_motion, server.set_lux) as gpio:
        server.gpio = gpio
        print(f"Preview: http://{bind}:{server.server_port}/", flush=True)
        start = time.monotonic()
        published = (server.scenes, server.frame_directory)
        changed = start
        saved = published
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
                if saved != published and now - changed >= 2:
                    try:
                        published[0].save(server.path)
                        saved = published
                    except OSError as exc:
                        print(f"Cannot persist layout: {exc}", flush=True)
                        changed = now
                if previous_scene != scene:
                    layer_states.clear()
                    previous_scene = scene
                frame = (render(layout, datetime.now().astimezone(), now-start, current[1],
                                weather.get, forecast.get, layer_states=layer_states, ambient_lux=lux)
                         if power else Image.new("RGB", (SIZE, SIZE)))
                if feedback:
                    draw_feedback(frame, feedback)
                server.frame = frame
                if frame_output is not None:
                    frame_output(frame, layout)
                time.sleep(0.04)
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            weather.close()
            forecast.close()
            with server.layout_lock:
                if saved != (server.scenes, server.frame_directory):
                    server.scenes.save(server.path)
