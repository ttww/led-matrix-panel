"""Headless display receiver with an HTTP preview."""

import base64
import hashlib
import io
import json
import random
import re
import time
from collections import deque
from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Lock, RLock, Thread
from urllib.parse import parse_qs, unquote
from uuid import uuid4

from PIL import Image

from .alarms import Alarms
from .touch import hit, targets
from .automations import Engine, scalar, validate
from .overlays import bind_overlay, overlay_window, validate_overlay
from .connections import Connections, validate_sources
from .displays import COLOR_FIELDS, Displays, LOCAL, OutputLayout, migrate, resolved_layout
from .editor import PAGES, WEB, editor_schema, startup_snapshot, store_asset
from .hardware_control import MAX_REQUEST
from .inputs import BUTTONS, FEEDBACK_SECONDS, draw_feedback, watch_inputs
from .layer_types import FRAME_RATE
from .layout import SIZE, DragLayout, Layout, write_layout
from .layout_sets import LayoutSets, SceneLibrary
from .modules.display import calibration_chart, read_lux
from .modules.gallery import ALL, BUNDLED, thumbnail
from .modules.photo import resize_photo
from .photo_cache import PhotoCache
from .registry import MODULES
from .native import native_service
from .render import PanelCache, display_settings, blank_frame, render
from .web_layers import SceneTooLarge, StreamCache, WebLayers
from .sounds import MAX_WAV, Sounds
from .sync import MAX_ASSET, MAX_LAYOUT, assets
from .system_stats import FIELDS as SYSTEM_FIELDS, SystemMonitor
from .weather import WeatherCache

ASSET = re.compile(r"assets/[0-9a-f]{64}")
PREVIEW = (WEB / "preview.html").read_bytes()


MANUAL_SECONDS = 300
FRAME_INTERVAL = 1 / FRAME_RATE


def requested_size(path):
    params = parse_qs(path.partition("?")[2], keep_blank_values=True, max_num_fields=16)
    if not {"width", "height"} & params.keys():
        return None
    size = []
    for key in ("width", "height"):
        values = params.get(key, [])
        if (len(values) != 1 or not re.fullmatch("[0-9]{3,4}", values[0])
                or not SIZE <= int(values[0]) <= 2048):
            raise ValueError("Supply width and height in pixels (128 to 2048 each).")
        size.append(int(values[0]))
    return tuple(size)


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

    def png(self, source, size=None):
        with self.lock:
            if source is not self.source or (size and size != self.pixels[0]):
                if size is not None:
                    image = source(output_size=size)
                else:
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
                   system_stats=None, photo_cache=None, output_size=None, device=None, reference=False, kiosk=False):
    if device is not None:
        layout = resolved_layout(Layout(layout.windows, layout.output), device)
    settings = display_settings(layout)
    if power and not kiosk and settings.get("pattern") == "color calibration":
        side = int(settings.get("preview_resolution", SIZE))
        return calibration_chart(output_size or (side, side))
    if reference:
        neutral = {key: value for key, value in settings.items() if key not in COLOR_FIELDS}
        layout = OutputLayout(layout.windows, layout.output, neutral, None)
    states = {key: value.copy() if isinstance(value, dict) else value for key, value in states.items()}
    if power:
        frame = render(layout, now, elapsed, directory, weather.get, forecast.get,
                       layer_states=states, ambient_lux=lux, system_stats=system_stats,
                       photo_cache=photo_cache, output_size=output_size)
    else:
        frame = Image.new("RGB", output_size) if output_size else blank_frame(layout)
    if feedback:
        draw_feedback(frame, feedback)
    return frame


def render_tick(layout, now, elapsed, directory, weather, forecast, states, lux, power, feedback,
                system_stats=None, photo_cache=None, receiver=None, revision=None, scene=None):
    """Return a native frame and an optional deferred high-resolution render."""
    native = getattr(receiver, "native", None)
    frame = (render(layout, now, elapsed, directory, weather.get, forecast.get,
                    layer_states=states, ambient_lux=lux, native=True, system_stats=system_stats, photo_cache=photo_cache,
                    panel_cache=receiver.panel_cache if receiver is not None else None)
             if power or native else Image.new("RGB", (SIZE, SIZE)))
    brightness = frame.info.get("brightness", {}).get("current", 100)
    if not power and native:
        frame = Image.new("RGB", (SIZE, SIZE))
    if feedback:
        draw_feedback(frame, feedback)
    display = display_settings(layout)
    enlarged = int(display.get("preview_resolution", SIZE)) != SIZE
    if not enlarged and receiver is None:
        return frame, None

    # Only the panel thread advances simulations and polls weather providers.
    snapshot = {key: value.copy() if isinstance(value, dict) else value.snapshot()
                for key, value in states.items()}
    current = weather.snapshot() if weather else {}
    daily = forecast.snapshot() if forecast else {}
    preview = partial(render_preview, layout, now, elapsed, directory, current,
                      daily, snapshot, lux, power=power, feedback=feedback,
                      system_stats=system_stats, photo_cache=photo_cache)
    if receiver is not None:
        if native:
            # Publish one snapshot. Disk, network and JSON work stay off the panel thread.
            native.frame = (layout, scene, revision, directory, now, elapsed, current, daily, brightness)
        receiver.custom_preview = preview
        receiver.web_source = partial(receiver.web_layers.collect, layout, now, elapsed, directory,
                                      current, daily, snapshot, photo_cache, revision or receiver.etag,
                                      power=power, feedback=feedback, system_stats=system_stats, brightness=brightness)
    # The native frame already contains the panel correction, even at 128 × 128.
    return frame, preview if enlarged or display.get("pattern") == "color calibration" else None


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data=b"", mime="text/plain", etag=None, *, kiosk_hit=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.path.partition("?")[0] in ("/editor", "/kiosk"):
            self.send_header("X-Frame-Options", "DENY")
        if etag is not None:
            self.send_header("ETag", etag)
        if kiosk_hit is not None:
            self.send_header("X-Kiosk-Hit", "1" if kiosk_hit else "0")
        if status != 304:
            self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_GET(self):
        path = self.path.partition("?")[0]
        try:
            size = requested_size(self.path)
        except ValueError as exc:
            self.reply(400, str(exc).encode())
            return
        name = parse_qs(self.path.partition("?")[2]).get("display", [None])[0]
        if name and path in ("/layers", "/frame.png"):
            if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.reply(403)
                return
            if name not in self.server.displays.read():
                self.reply(404)
                return
        if path in ("/", "/kiosk"):
            self.reply(200, PREVIEW, "text/html")
        elif path == "/preview.js":
            self.reply(200, (WEB / "preview.js").read_bytes(), "text/javascript")
        elif path == "/layers":
            if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.reply(403)
                return
            stream = self.headers.get("X-Layer-Stream")
            if stream in ("preview", "kiosk"):
                self.stream_layers(size, stream == "kiosk", name)
                return
            known = set(self.headers.get("X-Layer-Cache", "").split(","))
            try:
                data, tag = self.server.web_source(size, known, self.headers.get("If-None-Match"),
                                                   **self.server.preview_options(name))
            except SceneTooLarge:
                self.reply(413, b"Layer pixel budget exceeded. Use /frame.png.")
                return
            if data is None:
                self.reply(304, etag=tag)
            else:
                self.reply(200, data, "application/octet-stream", tag)
        elif path == "/frame.png":
            kiosk = self.headers.get("X-Layer-Stream") == "kiosk"
            if size or name or kiosk:
                source = self.server.custom_preview
                if name or kiosk:
                    source = partial(source, kiosk=kiosk, **self.server.preview_options(name))
                data, tag = self.server.custom_cache.png(source, size)
            else:
                data, tag = self.server.preview_cache.png(self.server.preview or self.server.frame)
            if self.headers.get("If-None-Match") == tag:
                self.reply(304, etag=tag)
            else:
                self.reply(200, data, "image/png", etag=tag)
        else:
            self.reply(404)


class Handler(PreviewHandler):
    def stream_layers(self, size, kiosk, name=None):
        """One ordered byte stream per viewer. A reconnect always starts with a full scene."""
        cache = StreamCache()
        tag = status = None
        next_status = heartbeat = 0
        unchanged = 0
        try:
            while not self.server.closing.is_set():
                start = time.monotonic()
                if kiosk and start >= next_status:
                    status = self.server.kiosk_status(device=name)
                    next_status = start + .8
                data, current = self.server.web_source(size, None, tag, stream=cache, status=status,
                                                       **self.server.preview_options(name))
                if tag is None:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/vnd.ledi.layers")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("X-Accel-Buffering", "no")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.close_connection = True
                tag = current
                if data is not None or start >= heartbeat:
                    packet = data or b""
                    self.wfile.write(len(packet).to_bytes(4, "big"))
                    if packet:
                        self.wfile.write(packet)
                    heartbeat = start + 5
                unchanged = unchanged + 1 if data is None else 0
                small = size[0] <= 256 if size else self.server.preview is None
                dragging = self.server.drag_active.is_set()
                interval = .05 if dragging else .25 if unchanged >= 5 else .04 if small and unchanged < 3 else .1
                wake = self.server.closing if dragging else self.server.drag_active
                wake.wait(max(0, start + interval - time.monotonic()))
        except SceneTooLarge:
            if tag is None:
                self.reply(413, b"Layer pixel budget exceeded. Use /frame.png.")
            # If already streaming, closing triggers a new request and the same 413 fallback.
        except (ConnectionError, TimeoutError):
            pass


    def do_GET(self):
        path = self.path.partition("?")[0]
        if path.startswith("/client/assets/") and self.server.native:
            if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.reply(403)
                return
            try:
                data = self.server.native.assets.read(path[len("/client/assets/"):])
            except (OSError, ValueError):
                self.reply(404)
                return
            self.reply(200, data, "application/octet-stream")
        elif path.startswith("/thumbnail/"):
            if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.reply(403)
                return
            name = path[len("/thumbnail/"):]
            if ASSET.fullmatch(name):
                source = self.server.library_dir / name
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
            if path == "/editor":
                try:
                    requested_size(self.path)
                except ValueError as exc:
                    self.reply(400, str(exc).encode())
                    return
            filename, mime = PAGES[path]
            self.reply(200, (WEB / filename).read_bytes(), mime + "; charset=utf-8")
        elif path == "/image-cache":
            self.image_cache_request("status")
        elif path in ("/alarms", "/kiosk/status"):
            if not self.control_allowed():
                self.reply(403)
                return
            device = unquote(self.headers.get("X-Display", "")) if path == "/kiosk/status" else None
            if device and device not in self.server.displays.read():
                self.reply(404)
                return
            payload = self.server.kiosk_status(include_library=path == "/alarms", device=device)
            self.reply(200, json.dumps(payload).encode(), "application/json", payload.get("revision"))
        elif path == "/sounds":
            if not self.control_allowed():
                self.reply(403)
                return
            self.reply(200, json.dumps(self.server.sounds.status()).encode(), "application/json")
        elif path == "/display.png":
            if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.reply(403)
                return
            name = parse_qs(self.path.partition("?")[2]).get("id", [""])[0]
            record = self.server.displays.public()["devices"].get(name)
            if not record or not record["status"] or not record.get("size"):
                self.reply(404)
                return
            width, height = record["size"]
            scale = min(1, 400 / max(width, height))
            size = round(width*scale), round(height*scale)
            rotation = int(record["settings"].get("rotation", 0))
            image = self.server.custom_preview(reference=True, output_size=size[::-1] if rotation % 180 else size,
                                               **self.server.preview_options(name))
            buffer = io.BytesIO()
            image.rotate(-rotation, expand=True).save(buffer, format="PNG", compress_level=1)
            self.reply(200, buffer.getvalue(), "image/png")
        elif path == "/displays":
            if not self.control_allowed():
                self.reply(403)
                return
            self.reply(200, json.dumps(self.server.displays.public()).encode(), "application/json")
        elif path == "/hardware":
            self.hardware_request("read")
        elif path in ("/ha/entities", "/automations/history", "/connections", "/connections/status", "/inputs", "/modules", "/layout", "/automations", "/automations/status"):
            if not self.control_allowed():
                self.reply(403)
                return
            etag = None
            if path == "/inputs":
                payload = self.server.input_status()
                if self.path == "/inputs?editor":
                    payload["devices"] = self.server.displays.public()["devices"]
            elif path == "/ha/entities":
                with self.server.layout_lock:
                    ha = self.server.connections.links["ha"]
                    payload = {"state": ha.status["state"], "entities": ha.entities.copy()}
            elif path == "/automations/history":
                with self.server.layout_lock:
                    payload = list(reversed(self.server.history))
            elif path in ("/connections", "/connections/status"):
                with self.server.layout_lock:
                    if path == "/connections":
                        payload = self.server.connections.public()
                        etag = self.server.connections.etag
                    else:
                        payload = self.server.connections.status()
            elif path == "/automations":
                with self.server.layout_lock:
                    payload = self.server.rules
                    etag = self.server.rules_etag
            elif path == "/automations/status":
                payload = self.server.input_status()["automations"]
            elif path == "/modules":
                payload = editor_schema(self.server.hardware is not None)
            else:
                try:
                    with self.server.layout_lock:
                        self.server.refresh_library()
                        payload = self.server.snapshot()
                        etag = self.server.etag
                except (OSError, ValueError):
                    self.reply(500, b"Cannot import startup assets")
                    return
            self.reply(200, json.dumps(payload).encode(), "application/json", etag)
        else:
            super().do_GET()

    def sound_request(self, op):
        if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.reply(403)
            return
        audio = self.server.sounds
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= (MAX_WAV if op == "upload" else 16384):
                self.reply(413)
                return
            raw = self.rfile.read(size)
            if op == "upload":
                key = audio.upload(unquote(self.headers.get("X-Sound-Name", "")), raw)
                self.reply(201, json.dumps({"id": key}).encode(), "application/json")
                return
            data = json.loads(raw or b"{}")
            if not isinstance(data, dict):
                raise ValueError("Expected audio settings")
            if op == "settings":
                audio.configure(data)
            elif op == "play":
                audio.preview(data)
            elif op == "stop":
                audio.stop()
            elif op in ("rename", "delete"):
                if op == "rename" and not isinstance(data.get("name"), str):
                    raise ValueError("Expected a sound name")
                with self.server.layout_lock:
                    if op == "delete" and any(a["sound"] == data.get("id") for a in self.server.alarms.items):
                        raise ValueError("Remove this sound from alarms first")
                    audio.edit(data.get("id"), data.get("name", "") if op == "rename" else None, self.server.rules)
            else:
                self.reply(404)
                return
            self.reply(204)
        except (ValueError, RecursionError, OverflowError) as exc:
            self.reply(400, str(exc).encode(errors="replace"))
        except OSError as exc:
            self.reply(500, str(exc).encode(errors="replace"))

    def image_cache_request(self, action):
        if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.reply(403)
            return
        cache = self.server.photo_cache
        try:
            if action == "warm":
                cache.warm(BUNDLED[ALL], (SIZE, SIZE), Image.Resampling.LANCZOS)
            elif action == "cancel":
                cache.cancel()
            elif action == "clear":
                cache.clear()
                thumbnail.cache_clear()
            elif action != "status":
                self.reply(404)
                return
            self.reply(200, json.dumps(cache.status()).encode(), "application/json")
        except OSError as exc:
            self.reply(500, str(exc).encode(errors="replace"))

    def do_POST(self):
        prefix, _, action = self.path.rpartition("/")
        if self.path in ("/kiosk/touch", "/kiosk/stop", "/kiosk/snooze"):
            if not self.control_allowed() or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.reply(403)
                return
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= 2048:
                    self.reply(413)
                    return
                data = json.loads(self.rfile.read(size))
                with self.server.layout_lock:
                    device = unquote(self.headers.get("X-Display", "")) or self.server.displays.local
                    if device not in self.server.displays.read():
                        self.reply(404)
                        return
                    level = (self.server.displays.status(device) or {}).get("brightness")
                    handled = self.server.interact(action, data, device=device, level=level)
                self.reply(204, kiosk_hit=handled)
            except (ValueError, RecursionError) as exc:
                self.reply(400, str(exc).encode(errors="replace"))
        elif prefix == "/image-cache" and action != "status":
            self.image_cache_request(action)
        elif prefix == "/sounds":
            self.sound_request(action)
        elif self.path == "/automations/overlay.png":
            if not self.control_allowed():
                self.reply(403)
                return
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= 16384:
                    self.reply(413)
                    return
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict) or not isinstance(data.get("action"), dict):
                    raise ValueError("Expected overlay action")
                action = data["action"]
                if not ("overlay_text" in action or "overlay_source" in action):
                    raise ValueError("Expected overlay source or text")
                validate_overlay(action)
                value = data.get("sample", "")
                if not scalar(value):
                    raise ValueError("Expected a sample value")
                samples = data.get("samples", [])
                if not isinstance(samples, list) or len(samples) > 3 or not all(map(scalar, samples)):
                    raise ValueError("Expected up to three sample values")
                history = self.server.engine.trends.get(action.get("overlay_source"), ())
                action, content = bind_overlay(action, value, samples=samples, history=history)
                if not content:
                    raise ValueError("No text to display. Check the sample and formula.")
                now = datetime.now().astimezone()
                phase = data.get("phase", 0)
                if type(phase) not in (int, float) or not 0 <= phase <= 3600:
                    raise ValueError("Invalid preview time")
                if "phase" in data:
                    start = now.timestamp() - phase
                    action = dict(action, _start=start, _end=start + 2)
                window = overlay_window("preview", action, content)
                image = render(Layout([window]), now, phase, self.server.library_dir,
                               native=True, backdrop=self.server.frame)
                buf = io.BytesIO()
                image.save(buf, format="PNG")
                self.reply(200, buf.getvalue(), "image/png")
            except (ValueError, RecursionError, OverflowError) as exc:
                self.reply(400, str(exc).encode(errors="replace"))
        elif self.path == "/mqtt/browser":
            if not self.control_allowed():
                self.reply(403)
                return
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= 1024:
                    self.reply(413)
                    return
                data = json.loads(self.rfile.read(size))
                with self.server.layout_lock:
                    result = self.server.connections.browse(data)
                self.reply(200, json.dumps(result).encode(), "application/json")
            except (ValueError, RecursionError) as exc:
                self.reply(400, str(exc).encode())
        elif self.path == "/automations/test":
            self.automation_request(test=True)
        elif self.path == "/automations/simulate":
            self.automation_request(simulate=True)
        elif prefix == "/assets" and action in ("photo", "font"):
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
                name = store_asset(self.server.library_dir, data, action)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                self.reply(400, b"Cannot read or store this file")
                return
            self.reply(200, json.dumps({"path": name}).encode(), "application/json")
        elif self.path == "/inputs/scene":
            if not self.control_allowed():
                self.reply(403)
                return
            with self.server.layout_lock:
                self.server.refresh_library()
                if self.headers.get("If-Match") != self.server.etag:
                    self.reply(412, b"Scene library changed.")
                    return
                name = unquote(self.headers.get("X-Manual-Set", ""))
                if name not in self.server.scenes.layouts:
                    self.reply(400, b"Unknown scene")
                    return
                self.server.select_manual(name)
                self.reply(204, etag=self.server.etag)
        elif prefix != "/inputs" or action not in BUTTONS:
            self.reply(404)
        elif not self.control_allowed():
            self.reply(403)
        else:
            device = unquote(self.headers.get("X-Display", "")) or self.server.displays.local
            if device not in self.server.displays.read():
                self.reply(404)
                return
            self.server.press(action, "editor", device=device)
            self.reply(204)

    def do_HEAD(self):
        name = self.path[1:]
        found = ASSET.fullmatch(name) and (self.server.library_dir / name).is_file()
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

    def automation_request(self, simulate=False, connections=False, test=False, alarms=False):
        if not self.control_allowed():
            self.reply(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= MAX_LAYOUT:
                self.reply(413)
                return
            data = json.loads(self.rfile.read(size))
            with self.server.layout_lock:
                if simulate:
                    result, preview = self.server.simulate(data)
                elif alarms:
                    clock = self.server.alarms
                    if self.headers.get("If-Match") != clock.etag:
                        self.reply(412, b"Alarms changed elsewhere. Reopen Alarms.")
                        return
                    clock.save(data)
                    self.server.effective()
                    etag = clock.etag
                elif connections:
                    links = self.server.connections
                    if self.headers.get("If-Match", links.etag) != links.etag:
                        self.reply(412, b"Connections changed elsewhere. Reopen Connections.")
                        return
                    links.save(data)
                    etag = links.etag
                else:
                    if self.headers.get("If-Match", self.server.rules_etag) != self.server.rules_etag:
                        self.reply(412, b"Rules changed elsewhere. Reopen Automations.")
                        return
                    if test:
                        if not isinstance(data, dict):
                            raise ValueError("Expected a rule name")
                        if "rule" in data:
                            rule = data["rule"]
                            validate([rule], self.server.scenes)
                            validate_sources([rule])
                            self.server.engine.test_draft(rule, time.monotonic())
                        else:
                            self.server.engine.test_rule(data.get("name"), time.monotonic())
                        self.server.effective()
                    else:
                        self.server.save_rules(data)
                    etag = self.server.rules_etag
            if simulate:
                # Render outside the layout lock so a preview cannot stall the panel.
                if preview:
                    buf = io.BytesIO()
                    preview().save(buf, format="PNG")
                    result["preview"] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
                self.reply(200, json.dumps(result).encode(), "application/json")
            else:
                self.reply(204, etag=etag)
        except (ValueError, RecursionError, OverflowError) as exc:
            self.reply(400, str(exc).encode(errors="replace"))
        except OSError as exc:
            self.reply(500, str(exc).encode())

    def do_PUT(self):
        name = self.path[1:]
        if name in ("automations", "connections", "alarms"):
            self.automation_request(connections=name == "connections", alarms=name == "alarms")
            return
        if name == "hardware":
            self.hardware_request("apply")
            return
        if not self.control_allowed():
            self.reply(403)
            return
        if name not in ("layout", "layout/preview", "displays") and not ASSET.fullmatch(name):
            self.reply(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            limit = 4096 if name == "layout/preview" else MAX_LAYOUT if name in ("layout", "displays") else MAX_ASSET
            if not 0 < size <= limit:
                self.reply(413)
                return
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError("Incomplete upload")
            etag = None
            if name == "displays":
                change = json.loads(data)
                if not isinstance(change, dict) or not isinstance(change.get("id"), str):
                    raise ValueError("Expected a display ID")
                displays = self.server.displays
                with self.server.layout_lock:
                    previous = displays.read().get(change["id"])
                    revision = displays.update(change["id"], change=change)
                    if not revision:
                        self.reply(412, b"Display changed elsewhere. Reopen Displays to refresh.")
                        return
                    etag = f'"{revision}"'
                    if change["id"] == displays.local and "settings" in change:
                        old, new = previous["settings"], change["settings"]
                        if any(old.get(k) != new.get(k) for k in (old.keys() | new.keys()) - COLOR_FIELDS):
                            self.server.brightness_override = None
            elif name == "layout/preview":
                with self.server.layout_lock:
                    if self.headers.get("If-Match") != self.server.etag:
                        self.reply(412, b"Layout changed on the receiver.")
                        return
                    self.server.preview_geometry(json.loads(data))
            elif name == "layout":
                with self.server.layout_lock, self.server.library.locked():
                    self.server.refresh_library()
                    if self.headers.get("If-Match", self.server.etag) != self.server.etag:
                        self.reply(412, b"Layout changed on the receiver. Reload before editing.")
                        return
                    if (self.headers.get("X-Resume-Sync") == "1"
                            and self.server.scenes != LayoutSets.single(Layout([]))
                            and self.server.snapshot() != json.loads(data)):
                        self.reply(412, b"Receiver has a different layout")
                        return
                    manual = self.headers.get("X-Manual-Set")
                    self.server.accept_layout(data, save=self.headers.get("X-Save-Layout") == "1",
                                              manual=unquote(manual) if manual is not None else None)
                    if self.headers.get("X-Select-Set") == "1":
                        self.server.manual_scene = None
                    etag = self.server.etag
            else:
                if hashlib.sha256(data).hexdigest() != name.split("/")[1]:
                    raise ValueError("Asset digest mismatch")
                store_asset(self.server.library_dir, data)
        except (ValueError, RecursionError, Image.DecompressionBombError) as exc:
            self.reply(400, str(exc).encode())
            return
        except OSError as exc:
            self.reply(500, str(exc).encode())
            return
        self.reply(204, etag=etag)


class Receiver(ThreadingHTTPServer):
    def __init__(self, directory, port, bind="127.0.0.1",
                 initial_path=None, initial_directory=None, hardware=None, input_options=None):
        self.directory = directory
        self.layout_lock = RLock()
        self.closing = Event()
        self.drag_active = Event()
        self.native = None
        self.lux = self.esp_lux = None
        self.remote_status = None
        self.next_sample = 0
        self.feedback = {}
        self.session = uuid4().hex
        self.etag = f'"{uuid4().hex}"'
        self.startup = False
        self.portable = None
        self.serial = 0
        self.events = deque(maxlen=32)
        directory.mkdir(parents=True, exist_ok=True)
        self.displays = Displays(directory)
        self.library_dir = self.displays.path.parent
        (self.library_dir / "assets").mkdir(parents=True, exist_ok=True)
        self.path = self.library_dir / "layout.json"
        self.library = SceneLibrary(self.path, self.displays)
        self.next_library_check = 0
        scenes = self.library.read(MODULES)
        if scenes is not None:
            frame_directory = self.library_dir
        elif initial_path is not None:
            scenes = (LayoutSets.load(initial_path, MODULES) if initial_path.exists()
                      else LayoutSets.single(Layout.demo()))
            frame_directory = initial_directory or initial_path.parent
            self.startup = True
        else:
            scenes, frame_directory = LayoutSets.single(Layout([])), self.library_dir
        self.system_monitor = None if self.displays.room else SystemMonitor()
        self.hardware = hardware if not self.displays.room else None
        self.input_options = (input_options or {}) if not self.displays.room else {}
        seed = (initial_path.parent / "deploy/displays.json"
                if self.startup and initial_path.name == "layout.json" else None)
        migrated = self.displays.initialize(scenes, seed=seed)
        if migrated != scenes and self.path.exists():
            backup = directory / "layout.before-displays.json"
            if not backup.exists():
                write_layout(backup, json.loads(self.path.read_text(encoding="utf-8")))
            self.library.save(migrated, scenes)
        scenes = migrated
        self.scenes, self.frame_directory = scenes, frame_directory
        self.saved = (scenes, frame_directory)
        self.manual_scene = None
        self.drag = None
        self.history = deque(maxlen=100)
        self.active_rules = {}
        self.sounds = Sounds(directory)
        self.alarms = Alarms(directory, self.sounds)
        self.sound_dirty = False
        self.manual_until = 0
        self.cycle_seconds = self.input_options.get("cycle_seconds", 60)
        self.cycle_due = None
        self.brightness_step = self.input_options.get("brightness_step", 5)
        self.brightness_override = None
        self.rules_path = directory / "automations.json"
        self.rules_etag = f'"{uuid4().hex}"'
        self.rules = []
        self.rules_error = None
        try:
            if self.rules_path.exists():
                self.rules = json.loads(self.rules_path.read_text(encoding="utf-8"))
                validate(self.rules, self.scenes)
                validate_sources(self.rules)
        except (ValueError, OSError, RecursionError) as exc:
            self.rules_error = str(exc)
            print(f"Automations inactive: {exc}", flush=True)
        self.engine = Engine([] if self.rules_error else self.rules)
        self.power = self.displays.read()[self.displays.local]["power"]
        self.engine.update("power", self.power, time.monotonic())
        self.weather_cache = self.forecast_cache = None
        self.panel_cache = PanelCache()
        self.web_layers = WebLayers()
        self.preview_cache = PreviewCache()
        self.custom_cache = PreviewCache()
        self.photo_cache = PhotoCache(resize_photo, directory / "cache/images")
        self.connections = Connections(self)
        self.frame = None
        self.frame, self.preview = render_tick(self.layout, datetime.now().astimezone(), 0,
                                               frame_directory, {}, {}, {}, self.lux, self.power, None,
                                               system_stats=self.system_stats, photo_cache=self.photo_cache, receiver=self)
        if not self.displays.room:
            self.engine.update("brightness", self.brightness_info()["current"], time.monotonic())
        super().__init__((bind, port), Handler)
        self.local_only = self.server_address[0].startswith("127.")
        self.connections.refresh()

    def server_close(self):
        self.closing.set()
        if hasattr(self, "photo_cache"):
            self.photo_cache.close()
        if hasattr(self, "sounds"):
            self.sounds.close()
        if hasattr(self, "connections"):
            self.connections.close()
        super().server_close()

    def kiosk_status(self, include_library=False, device=None):
        with self.layout_lock:
            result = self.effective()
            alarms = self.alarms
            payload = alarms.status()
            payload["scene"] = result.scene
            payload["etag"] = self.etag
            device = device or self.displays.local
            if device != self.displays.local:
                payload.update(ring=None, next="", sunrise=0, error="")
            if include_library:
                payload.update(alarms=alarms.items, revision=alarms.etag,
                               library=self.sounds.library())
            elif not payload["ring"]:
                record = self.displays.read()[device]
                if not record["power"]:
                    payload["taps"] = [(0, 0, 1, 1)]
                elif record["settings"].get("pattern", "layout") == "layout":
                    payload["taps"] = [box for box, _ in targets(result.layout, "tap")]
            if payload["ring"]:
                audio = self.sounds
                muted = audio.config["mute"] or not audio.config["volume"]
                payload["audio"] = "Master volume muted" if muted else audio.error
            return payload

    def select_manual(self, name):
        self.drag = None
        self.manual_scene = name
        now = time.monotonic()
        self.manual_until = now + MANUAL_SECONDS
        if self.cycle_due is not None:
            self.cycle_due = now + self.cycle_seconds

    def save_rules(self, rules):
        validate(rules, self.scenes)
        validate_sources(rules)
        self.sounds.check_rules(rules)
        write_layout(self.rules_path, rules)
        self.engine = self.engine.reconfigure(rules)
        self.sound_dirty = True
        self.connections.refresh()
        self.rules, self.rules_error = rules, None
        self.rules_etag = f'"{uuid4().hex}"'
        self.effective()

    def simulate(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("states", {}), dict):
            raise ValueError("Expected simulation settings")
        rules = data.get("rules", self.rules)
        validate(rules, self.scenes)
        validate_sources(rules)
        now = datetime.now().astimezone()
        if "time" in data:
            if not isinstance(data["time"], str):
                raise ValueError("Expected local date and time")
            now = datetime.fromisoformat(data["time"]).astimezone()
        engine = Engine(rules)
        tick = time.monotonic()
        for key, value in self.engine.values(tick).items():
            engine.update(key, value, self.engine.readings[key].updated - tick)
        for key in engine.trends:
            if key in self.engine.trends:
                engine.trends[key] = self.engine.trends[key]
        engine.prime(now, 0)
        for key, value in data.get("states", {}).items():
            engine.update(key, value, 0, message=key.startswith("mqtt."))
        result = engine.resolve(self.scenes, now, 0)
        preview = None
        if data.get("preview") is True:
            # Show the settled overlay even for a newly triggered fade or slide.
            for window in result.layout.windows:
                if hasattr(window, "effects"):
                    window.effects["transition"] = "None"
            weather = self.weather_cache.snapshot() if self.weather_cache else {}
            forecast = self.forecast_cache.snapshot() if self.forecast_cache else {}
            lux = engine.values(0).get("lux")
            if lux is not None and (type(lux) not in (int, float) or not 0 <= lux <= 1_000_000):
                raise ValueError("Enter a numeric lux reading between 0 and 1000000")
            preview = partial(render, self.displays.output_layout(result.layout, result.brightness),
                              now, 0, self.frame_directory, weather.get,
                              forecast.get, layer_states={}, ambient_lux=lux,
                              native=True, system_stats=self.system_stats)
        return {**result.status, "scene": result.scene, "time": now.isoformat(timespec="seconds"),
                "brightness": result.brightness,
                "sounds": [a.get("sound", "Stop") for _, a in result.sounds],
                "overlays": [w.content for w in result.layout.windows if w.id.startswith("@reading:")],
                "windows": [vars(w) for w in result.layout.windows]}, preview

    def preview_geometry(self, data):
        if not isinstance(data, dict) or data.keys() != {"scene", "widget"}:
            raise ValueError("Expected a scene and widget")
        scene, widget = data["scene"], data["widget"]
        if scene != self.scene:
            raise ValueError("Scene changed")
        DragLayout(self.scenes.layouts[scene], widget)
        self.drag = time.monotonic() + 2, scene, widget

    @property
    def system_stats(self):
        if self.system_monitor:
            return self.system_monitor.snapshot
        return (self.remote_status or {}).get("system") or dict.fromkeys(SYSTEM_FIELDS)

    def brightness_info(self):
        if not self.power:
            return dict(source="off", lux=self.lux, target=0, current=0)
        if self.displays.room:
            sample = self.remote_status
            if not sample:
                return dict(source="offline", lux=None, target=None, current=None)
            return dict(source=sample.get("brightness_source") or "client", lux=self.lux,
                        target=sample.get("target"), current=sample["brightness"])
        return self.frame.info.get("brightness", dict(source="unscaled", lux=None, target=100, current=100))

    def sample_inputs(self, tick):
        """Feed only the local physical display's readings to this receiver's rules."""
        if self.displays.room:
            status = self.displays.status(self.displays.local)
            unchanged = self.next_sample and status == self.remote_status
            self.next_sample = tick + .25
            if unchanged:
                return
            self.remote_status = status
            self.lux = status["lux"] if status else None
        else:
            self.next_sample = tick + 1
            self.lux = self.esp_lux
            if self.lux is None:
                self.lux = read_lux(self.displays.lux_file(), int(time.time()))
        self.engine.update("lux", self.lux, tick)
        if self.displays.room or self.frame is not None:
            self.engine.update("brightness", self.brightness_info()["current"], tick)

    def effective(self):
        tick = time.monotonic()
        power = self.displays.read()[self.displays.local]["power"]
        if power != self.power:
            self.next_sample = 0
            self.power = power
            self.engine.update("power", power, tick)
            if power and self.cycle_due is not None:
                self.cycle_due = tick + self.cycle_seconds
        if tick >= self.next_sample:
            self.sample_inputs(tick)
        if self.cycle_due is not None:
            if self.manual_scene is None:
                self.select_manual(self.scenes.active)
            if self.power and tick >= self.cycle_due:
                names = sorted(self.scenes.layouts, key=str.casefold)
                self.select_manual(names[(names.index(self.manual_scene) + 1) % len(names)])
        manual = self.manual_scene if self.cycle_due is not None or tick < self.manual_until else None
        now = datetime.now().astimezone()
        # Only the priority over set rules expires. Keep the last selection as the session default.
        result = self.engine.resolve(self.scenes, now, tick, manual, fallback=self.manual_scene)
        active = {r["name"]: (self.engine.tests if r.get("test") else self.engine.until).get(r["name"])
                  for r in result.status["active"]}
        if self.engine.draft:
            rule, until = self.engine.draft
            active[rule["name"]] = until
        if self.sound_dirty or active != self.active_rules:
            testing = {r["name"] for r in result.status["active"] if r.get("test")}
            self.sounds.sync(active, result.sounds, tick, testing)
            self.sound_dirty = False
        if active != self.active_rules:
            for name in sorted(active.keys() | self.active_rules.keys()):
                if name not in active:
                    event = "Ended"
                elif (self.engine.tests.get(name, tick) > tick or
                      self.engine.draft and self.engine.draft[0]["name"] == name):
                    event = "Panel test"
                elif name not in self.active_rules:
                    event = "Started"
                elif active[name] != self.active_rules[name]:
                    event = "Restarted"
                else:
                    continue
                self.history.append({"time": now.isoformat(timespec="seconds"), "name": name, "event": event})
            self.active_rules = active
        override = self.brightness_override if self.brightness_override is not None else result.brightness
        result.layout = self.displays.output_layout(result.layout, override)
        self.alarms.update(now, self.connections.links)
        windows = None
        for index, window in enumerate(result.layout.windows):
            if not window.visible or window.module not in ("alarm", "button"):
                continue
            if window.module == "alarm":
                status = self.alarms.status()
                value = "Ringing" if status["ring"] else status["next"]
            else:
                tap = window.events.get("tap", {})
                ha = self.connections.links.get("ha")
                value = None
                if tap.get("action", "").startswith("ha.") and ha:
                    value = ha.entities.get(tap["target"], {}).get("value")
            if windows is None:
                windows = list(result.layout.windows)
            windows[index] = replace(window, content=value if isinstance(value, str) else "")
        if windows is not None:
            result.layout.windows = windows
        if self.drag:
            until, scene, widget = self.drag
            if tick < until and scene == result.scene:
                result.layout = DragLayout(result.layout, widget)
            else:
                self.drag = None
        return result

    def interact(self, action, data, *, device=None, level=None):
        if not isinstance(data, dict):
            raise ValueError("Invalid kiosk request")
        result = self.effective()
        now = datetime.now().astimezone()
        device = device or self.displays.local
        local = device == self.displays.local
        if action not in ("touch", "snooze", "stop"):
            raise ValueError("Invalid kiosk action")
        if action == "touch":
            if data.get("scene") != result.scene or data.get("etag") != self.etag:
                raise ValueError("Display changed. Try again.")
            binding = hit(result.layout, data.get("event"))
            action = binding["action"] if binding else None
        if action in ("stop", "snooze"):
            ring = self.alarms.status()["ring"]
            if not local or not ring or data.get("id") != ring["id"]:
                raise ValueError("Alarm has changed")
            self.alarms.command(action, now, self.connections.links)
            return True
        if local and self.alarms.ringing:
            return False
        record = self.displays.read(True)[device]
        if not record["power"]:
            self.press("power", "touch", device=device)
            return True
        settings = record["settings"]
        if settings.get("pattern", "layout") != "layout":
            return False
        if not action:
            return False
        if action in ("skip", "toggle_alarm"):
            if not local:
                raise ValueError("Alarms belong to the local display")
            if action == "skip":
                self.alarms.command(action, now, self.connections.links)
            else:
                alarm = self.alarms.toggle(binding["target"])
                self.alarms.update(now, self.connections.links)
                self.notify(device, action, "touch", alarm["name"] + (" on" if alarm["enabled"] else " off"))
        elif action.startswith(("ha.", "mqtt.")):
            self.connections.links[action.split(".")[0]].submit(binding)
        else:
            if action == "scene":
                if binding["target"] not in self.scenes.layouts:
                    raise ValueError("Unknown scene")
                action = "scene:" + binding["target"]
            return self.press(action, "touch", device=device, level=level)
        return True

    def update_state(self, source, value, *, ttl=None, snapshot=False):
        """Adapters deliver snapshots on connect and transitions thereafter."""
        with self.layout_lock:
            self.engine.update(source, value, time.monotonic(), ttl, snapshot=snapshot)
            self.effective()

    @property
    def scene(self):
        return self.effective().scene

    @property
    def layout(self):
        return self.effective().layout

    def snapshot(self):
        if not self.startup:
            return self.scenes.to_dict()
        if self.portable is None:
            self.portable = startup_snapshot(self.scenes, self.frame_directory, self.library_dir)
        return self.portable

    def input_status(self):
        with self.layout_lock:
            self.refresh_library()
            result = self.effective()
            info = self.frame.info
            brightness = self.brightness_info()
            stamp = time.time()
            return {"clock": [datetime.fromtimestamp(stamp + offset).isoformat(timespec="seconds")
                              for offset in (0, 60)],
                    "connections": self.connections.status(),
                    "display": self.displays.local, "display_location": self.displays.settings().get("location"),
                    "brightness": brightness, "session": self.session, "etag": self.etag,
                    "gallery": info.get("gallery") if self.power else None,
                    "manual_seconds": max(0, self.manual_until - time.monotonic()) if self.manual_scene else 0,
                    "scene": result.scene, "start_scene": self.scenes.active, "power": self.power, "cycling": self.cycle_due is not None,
                    "automations": {**result.status, "error": self.rules_error},
                    "motion": None, "lux": self.lux, "system": self.system_stats,
                    "events": list(self.events)}

    def preview_options(self, name):
        """Apply the selected panel's settings to this receiver's scene."""
        if not name or name == LOCAL:
            return {}
        record = self.displays.read()[name]
        status = self.displays.status(name) or {}
        device = dict(record["settings"], mode="manual")
        following = record["follow"] and status.get("source") == "Mirror"
        if status and (record["settings"].get("mode", "manual") != "manual" or following
                       or status.get("brightness_source") == "automation"):
            device.update(brightness=round(status["brightness"]), factor=100)
        return dict(device=device, power=record["power"], feedback=self.feedback_for(name),
                    system_stats=status.get("system"))

    def feedback_for(self, device):
        message, until = self.feedback.get(device, (None, 0))
        return message if time.monotonic() < until else None

    def notify(self, device, action, source, message):
        self.feedback[device] = message, time.monotonic() + FEEDBACK_SECONDS
        if device == self.displays.local:
            self.serial += 1
            self.events.append({"id": self.serial, "button": action, "source": source, "message": message})

    def press(self, action, source, *, device=None, level=None):
        with self.layout_lock:
            device = device or self.displays.local
            if source in ("ir", "esp32") and (self.displays.room or device != LOCAL):
                return False
            if action == "power":
                self.displays.update(device, toggle=True)
                self.effective()
                message = "Display on" if self.displays.read()[device]["power"] else "Display off"
            elif device != LOCAL and action in ("brighter", "dimmer", "auto_brightness"):
                record = self.displays.read()[device]
                settings = record["settings"].copy()
                if action == "auto_brightness":
                    settings["mode"] = "lux"
                    message = "Auto brightness"
                else:
                    current = settings.get("brightness", 100)
                    following = record["follow"] and not self.displays.room
                    if level is not None and (following or settings.get("mode", "manual") != "manual"):
                        current = round(level)
                    delta = 5 if action == "brighter" else -5
                    settings.update(mode="manual", brightness=max(1, min(100, current + delta)))
                    message = f"Brightness {settings['brightness']}%"
                change = dict(revision=record["revision"], settings=settings, follow=False)
                if not self.displays.update(device, change=change):
                    return False
            elif action in ("brighter", "dimmer"):
                level = self.brightness_override
                if level is None or level == "lux":
                    level = round(self.frame.info.get("brightness", {}).get("current", 100))
                delta = self.brightness_step if action == "brighter" else -self.brightness_step
                self.brightness_override = max(1, min(100, level + delta))
                message = f"Brightness {self.brightness_override}%"
            elif action == "auto_brightness":
                self.brightness_override = "lux"
                message = "Auto brightness"
            elif action == "cycle":
                current = self.scene
                self.cycle_due = None if self.cycle_due is not None else 0
                self.select_manual(current)
                message = "Cycle off" if self.cycle_due is None else "Cycle on"
            else:
                names = sorted(self.scenes.layouts, key=str.casefold)
                current = self.scene
                if action in ("next", "previous"):
                    step = 1 if action == "next" else -1
                    target = names[(names.index(current) + step) % len(names)]
                elif action == "random":
                    target = random.choice([name for name in names if name != current] or names)
                elif action.startswith("slot:"):
                    index = int(action[5:]) - 1
                    target = names[index] if 0 <= index < len(names) else None
                elif action.startswith("scene:"):
                    target = action[6:]
                else:
                    return False
                if target in self.scenes.layouts:
                    self.select_manual(target)
                    message = target
                else:
                    message = "No scene"
            if source == "ir":
                self.sounds.ir_click()
            self.notify(device, action, source, message)
            return True

    def set_lux(self, value):
        with self.layout_lock:
            if self.displays.room:
                return
            self.esp_lux = value
            self.next_sample = 0
            self.effective()

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(10)
        return connection, address

    def refresh_library(self):
        """Apply edits from other receivers without changing the local selection."""
        scenes = self.library.read(MODULES)
        if scenes is None or scenes == self.scenes:
            return
        try:
            validate(self.engine.rules, scenes)
        except ValueError as exc:
            self.rules_error = str(exc)
            self.engine = Engine([])
        self.install_scenes(scenes)
        self.saved = (scenes, self.library_dir)

    def install_scenes(self, scenes):
        if self.manual_scene and self.manual_scene not in scenes.layouts:
            added = scenes.layouts.keys() - self.scenes.layouts.keys()
            self.manual_scene = next(iter(added)) if len(added) == 1 else None
        self.drag = None
        self.engine.draft = None
        self.engine.cached = None
        self.scenes, self.frame_directory = scenes, self.library_dir
        self.startup = False
        self.portable = None
        self.etag = f'"{uuid4().hex}"'

    def accept_layout(self, data, *, save=False, manual=None):
        snapshot = json.loads(data)
        candidate = LayoutSets.from_dict(snapshot, MODULES)
        if any(w.module == "display" for l in candidate.layouts.values() for w in l.windows):
            if any("lux_file" in w.settings for l in candidate.layouts.values() for w in l.windows):
                raise ValueError("The lux source is local to the receiver")
            candidate, _ = migrate(candidate)
        validate(self.engine.rules, candidate)
        if manual is not None and manual not in candidate.layouts:
            raise ValueError("Unknown manual set")
        for layout in candidate.layouts.values():
            for window in layout.windows:
                for owner, key in assets(vars(window)):
                    name = owner[key]
                    if not ASSET.fullmatch(name) or not (self.library_dir / name).is_file():
                        raise ValueError("Missing or invalid asset")
                if "lux_file" in window.settings:
                    raise ValueError("The lux source is local to the receiver")
        changed = (candidate, self.library_dir) != (self.scenes, self.frame_directory)
        if changed:
            now = datetime.now().astimezone()
            for name, layout in candidate.layouts.items():
                if self.frame_directory != self.library_dir or self.scenes.layouts.get(name) != layout:
                    render(layout, now, 0, self.library_dir, native=True, photo_cache=self.photo_cache)
        # Multiple receivers must see the same commit before accepting another write.
        if save or (changed and len(self.displays.read(True)) > 1):
            self.library.save(candidate, self.scenes)
            self.saved = (candidate, self.library_dir)
        self.drag = None
        if changed:
            if candidate.active != self.scenes.active:
                self.manual_scene = None
            self.install_scenes(candidate)
        if manual is not None:
            self.select_manual(manual)


def serve(directory, port, bind="127.0.0.1", frame_output=None,
          initial_path=None, initial_directory=None, hardware=None, input_options=None):
    weather = WeatherCache()
    forecast = WeatherCache(daily=True)
    layer_states = {}
    with Receiver(directory, port, bind, initial_path, initial_directory, hardware, input_options) as server, \
            watch_inputs(server.input_options, server.press, server.set_lux), \
            (server.system_monitor.watch() if server.system_monitor else nullcontext()), native_service(server, bind):
        print(f"Preview: http://{bind}:{server.server_port}/", flush=True)
        print(f"Editor: http://{bind}:{server.server_port}/editor", flush=True)
        server.weather_cache, server.forecast_cache = weather, forecast
        start = time.monotonic()
        published = (server.scenes, server.frame_directory)
        deadline = changed = next_report = start
        previous_scene = server.scene
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            while True:
                now = time.monotonic()
                with server.layout_lock:
                    if now >= server.next_library_check:
                        server.refresh_library()
                        server.next_library_check = now + .25
                    current = (server.scenes, server.frame_directory)
                    result = server.effective()
                    scene, layout = result.scene, result.layout
                    power, revision = server.power, server.etag
                    system_stats = server.system_stats
                    lux = server.lux if server.displays.room else server.esp_lux
                    feedback = server.feedback_for(server.displays.local)
                if published != current:
                    published = current
                    changed = now
                if server.saved != published and now - changed >= 2:
                    try:
                        with server.layout_lock, server.library.locked():
                            server.refresh_library()
                            if published == (server.scenes, server.frame_directory) and server.saved != published:
                                server.library.save(published[0], server.saved[0])
                                server.saved = published
                    except OSError as exc:
                        print(f"Cannot persist layout: {exc}", flush=True)
                        changed = now
                if previous_scene != scene:
                    layer_states.clear()
                    previous_scene = scene
                frame, preview = render_tick(layout, datetime.now().astimezone(), now-start,
                                             current[1], weather, forecast, layer_states, lux, power, feedback,
                                             system_stats, server.photo_cache, receiver=server, revision=revision, scene=scene)
                server.frame, server.preview = frame, preview
                if now >= next_report and not server.displays.room:
                    info = server.brightness_info()
                    server.displays.report(LOCAL, "Local", scene, info["current"], server.lux,
                                           server.server_port, target=info["target"], brightness_source=info["source"],
                                           system=system_stats)
                    next_report = now + 1
                # Wake idle browser streams only once the first drag frame is available.
                if isinstance(layout, DragLayout) != server.drag_active.is_set():
                    if isinstance(layout, DragLayout):
                        server.drag_active.set()
                    else:
                        server.drag_active.clear()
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
            with server.layout_lock, server.library.locked():
                server.refresh_library()
                if server.saved != (server.scenes, server.frame_directory):
                    server.library.save(server.scenes, server.saved[0])
