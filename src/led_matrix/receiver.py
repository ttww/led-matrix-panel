"""Headless display receiver with an HTTP preview."""

import hashlib
import io
import json
import re
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

from PIL import Image

from .layout import Layout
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


class Handler(BaseHTTPRequestHandler):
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

    def do_HEAD(self):
        name = self.path[1:]
        found = ASSET.fullmatch(name) and (self.server.directory / name).is_file()
        self.reply(204 if found else 404)

    def do_PUT(self):
        name = self.path[1:]
        host = self.headers.get("Host", "").partition(":")[0].lower()
        if self.headers.get("Origin") or (self.server.local_only and host not in ("127.0.0.1", "localhost")):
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


class Receiver(HTTPServer):
    def __init__(self, directory, port, bind="127.0.0.1",
                 initial_path=None, initial_directory=None):
        self.directory = directory
        (directory / "assets").mkdir(parents=True, exist_ok=True)
        self.path = directory / "layout.json"
        if self.path.exists():
            layout, frame_directory = Layout.load(self.path, MODULES), directory
        elif initial_path is not None:
            layout = Layout.load(initial_path, MODULES) if initial_path.exists() else Layout.demo()
            frame_directory = initial_directory
        else:
            layout, frame_directory = Layout([]), directory
        self.state = layout, frame_directory
        self.frame = render(layout, datetime.now().astimezone(), 0, frame_directory)
        super().__init__((bind, port), Handler)
        self.local_only = self.server_address[0].startswith("127.")

    @property
    def layout(self):
        return self.state[0]

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(10)
        return connection, address

    def accept_layout(self, data):
        snapshot = json.loads(data)
        candidate = Layout.from_dict(snapshot, MODULES)
        for window in snapshot["windows"]:
            for owner, key in assets(window):
                name = owner[key]
                if not ASSET.fullmatch(name) or not (self.directory / name).is_file():
                    raise ValueError("Missing or invalid asset")
            if "lux_file" in window.get("settings", {}):
                raise ValueError("The lux source is local to the receiver")
        if (candidate, self.directory) != self.state:
            # Exercise the renderer before replacing the running layout.
            render(candidate, datetime.now().astimezone(), 0, self.directory)
            self.state = candidate, self.directory


def serve(directory, port, bind="127.0.0.1", matrix=None, matrix_size=None,
          initial_path=None, initial_directory=None):
    if matrix is not None:
        from .hardware import show_frame
    weather = WeatherCache()
    forecast = WeatherCache(daily=True)
    layer_states = {}
    with Receiver(directory, port, bind, initial_path, initial_directory) as server:
        canvas = matrix.CreateFrameCanvas() if matrix is not None else None
        print(f"Preview: http://{bind}:{server.server_port}/", flush=True)
        Thread(target=server.serve_forever, daemon=True).start()
        start = time.monotonic()
        active = server.state
        changed = start
        saved = active
        try:
            while True:
                now = time.monotonic()
                if active != server.state:
                    active = server.state
                    changed = now
                if saved != active and now - changed >= 2:
                    try:
                        active[0].save(server.path)
                        saved = active
                    except OSError as exc:
                        print(f"Cannot persist layout: {exc}", flush=True)
                        changed = now
                layout, frame_directory = active
                server.frame = render(layout, datetime.now().astimezone(), now-start,
                                      frame_directory, weather.get, forecast.get, layer_states=layer_states)
                if matrix is not None:
                    canvas = show_frame(matrix, canvas, server.frame, layout, *matrix_size)
                time.sleep(0.04)
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            weather.close()
            forecast.close()
            if saved != server.state:
                server.layout.save(server.path)
