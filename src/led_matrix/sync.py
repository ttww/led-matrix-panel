"""One-way layout sync over HTTP or an SSH port forward."""

import hashlib
import io
import json
import re
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event

from PIL import Image, ImageFont

from .typography import custom_font

MAX_ASSET = 32 * 1024 * 1024
MAX_LAYOUT = 512 * 1024


SYNC_TARGETS = {"Direct (LAN)": "127.0.0.1", "SSH tunnel": "pi@ledi"}


def load_preferences(path, default_port):
    defaults = {"mode": "Direct (LAN)", "host": SYNC_TARGETS["Direct (LAN)"],
                "port": default_port, "enabled": False}
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
        if (isinstance(values, dict)
                and isinstance(values.get("mode"), str) and values["mode"] in SYNC_TARGETS
                and isinstance(values.get("host"), str) and values["host"].strip()
                and type(values.get("port")) is int and 1 <= values["port"] <= 65535
                and type(values.get("enabled")) is bool):
            return {key: values[key] for key in defaults}
    except (OSError, ValueError, RecursionError):
        pass
    return defaults


def save_preferences(path, preferences):
    payload = json.dumps(preferences, indent=2) + "\n"
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary = Path(temp.name)
    try:
        temporary.write_text(payload, encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def assets(window):
    if window["module"] == "photo" and window.get("content"):
        yield window, "content"
    settings = window.get("settings", {})
    if window["module"] == "gallery":
        photos = settings.get("photos", [])
        for index in range(len(photos)):
            yield photos, index
    if custom_font(settings):
        yield settings, "font"


def remove_missing_photos(settings):
    photos = settings.get("photos", [])
    if "" not in photos:
        return
    selected = settings.get("image", "")
    if selected.startswith("photo:"):
        index = int(selected[6:])
        settings["image"] = f"photo:{index - photos[:index].count('')}" if photos[index] else ""
    settings["photos"] = [p for p in photos if p]


class LayoutConflict(Exception):
    """The receiver has newer edits than this publisher."""


class Publisher:
    def __init__(self, directory, port, host="127.0.0.1", ssh=False, resume=False):
        if not 1 <= port <= 65535:
            raise ValueError("Port must be between 1 and 65535")
        pattern = r"(?:[a-zA-Z0-9_][a-zA-Z0-9_.-]*@)?" if ssh else ""
        if not re.fullmatch(pattern + r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", host):
            raise ValueError("Enter a hostname or IPv4 address")
        self.host = host
        self.ssh = ssh
        self.tunnel = None
        self.stopped = Event()
        self.local_port = None
        self.directory = directory
        self.port = port
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.next_check = 0
        self.status = "Connecting…"
        self.files = {}
        self.last = None
        self.resume = resume
        self.etag = None
        self.heartbeat = 0

    @property
    def preview_url(self):
        if not self.heartbeat:
            return None
        host, port = (("127.0.0.1", self.local_port) if self.ssh else (self.host, self.port))
        return f"http://{host}:{port}/"

    def open_tunnel(self):
        if self.tunnel is not None and self.tunnel.poll() is None:
            return
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.local_port = sock.getsockname()[1]
        forward = f"127.0.0.1:{self.local_port}:127.0.0.1:{self.port}"
        self.tunnel = subprocess.Popen(
            ["ssh", "-N", "-T", "-o", "BatchMode=yes", "-o", "ExitOnForwardFailure=yes",
             "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=10",
             "-o", "ServerAliveCountMax=2", "-o", "ControlPath=none", "-L", forward, self.host],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        deadline = time.monotonic() + 8
        while not self.stopped.wait(0.05):
            if self.tunnel.poll() is not None:
                error = self.tunnel.stderr.read().decode(errors="replace").strip()
                raise ConnectionError(error or "SSH tunnel closed")
            try:
                with socket.create_connection(("127.0.0.1", self.local_port), timeout=0.2):
                    return
            except OSError:
                if time.monotonic() >= deadline:
                    self.stop_tunnel()
                    raise TimeoutError("SSH tunnel timed out")

    def stop_tunnel(self):
        if self.tunnel is not None:
            self.tunnel.terminate()
            try:
                self.tunnel.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.tunnel.kill()
                self.tunnel.wait()
            self.tunnel.stderr.close()
            self.tunnel = None

    def request(self, method, path, body=None):
        if self.stopped.is_set():
            raise ConnectionAbortedError("Disconnected")
        host, port = ("127.0.0.1", self.local_port) if self.ssh else (self.host, self.port)
        connection = HTTPConnection(host, port, timeout=5)
        try:
            headers = {}
            if path == "/layout":
                if self.etag:
                    headers["If-Match"] = self.etag
                elif self.resume:
                    headers["X-Resume-Sync"] = "1"
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            message = response.read()
            if response.status == 404 and method == "HEAD":
                return False
            if response.status == 412:
                raise LayoutConflict()
            if response.status != 204:
                raise ValueError(message.decode(errors="replace")[:100] or str(response.status))
            if path == "/layout":
                self.etag = response.getheader("ETag")
            return True
        finally:
            connection.close()

    def upload(self, path, key, verify):
        stat = path.stat()
        if stat.st_size > MAX_ASSET or not path.is_file():
            raise ValueError("Expected a file up to 32 MiB")
        signature = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        cached = self.files.get((path, key))
        if cached and cached[0] == signature and not verify:
            return cached[1]
        data = None
        if cached and cached[0] == signature:
            name = cached[1]
        else:
            data = path.read_bytes()
            if key == "font":
                ImageFont.truetype(io.BytesIO(data), 12)
            else:
                with Image.open(io.BytesIO(data)) as image:
                    image.verify()
            name = "assets/" + hashlib.sha256(data).hexdigest()
        if not self.request("HEAD", "/" + name):
            self.request("PUT", "/" + name, data if data is not None else path.read_bytes())
        self.files[path, key] = signature, name
        return name

    def publish(self, snapshot):
        if self.ssh:
            self.open_tunnel()
        verify = time.monotonic() >= self.heartbeat
        scenes = [snapshot, *snapshot["sets"].values()]
        for window in (window for scene in scenes for window in scene["windows"]):
            settings = window.get("settings", {})
            if not custom_font(settings):
                settings.pop("font", None)
            for owner, key in assets(window):
                try:
                    kind = "font" if key == "font" else "photo"
                    owner[key] = self.upload(self.directory / owner[key], kind, verify)
                except (FileNotFoundError, IsADirectoryError):
                    if window["visible"] and (window["module"] != "gallery"
                                              or "My Photos" in settings.get("collections", [])):
                        raise
                    owner[key] = ""
            remove_missing_photos(settings)
            if window["module"] == "display":
                window["settings"].pop("lux_file", None)
        body = json.dumps(snapshot).encode()
        if verify or body != self.last:
            self.request("PUT", "/layout", body)
            self.last = body
            self.heartbeat = time.monotonic() + 4

    def update(self, layout_sets):
        # Only one request batch is active. Sample the latest edits when it finishes.
        now = time.monotonic()
        if self.pending is not None:
            if not self.pending.done():
                return self.status
            try:
                self.pending.result()
                self.status = "Connected"
                if self.ssh:
                    self.status += f" • 127.0.0.1:{self.local_port}"
            except LayoutConflict:
                self.status = "Sync paused • receiver changed. Reconnect to replace it with this layout."
                self.next_check = float("inf")
            except (OSError, HTTPException, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                self.status = f"Error • retrying • {str(exc)[:140]}"
                self.heartbeat = 0
                self.next_check = now + 2
            self.pending = None
        if now >= self.next_check:
            self.pending = self.pool.submit(self.publish, layout_sets.to_dict())
            self.next_check = now + 0.1
        return self.status

    def close(self):
        self.stopped.set()
        if self.pending is not None:
            self.pending.cancel()
        self.pool.submit(self.stop_tunnel)
        self.pool.shutdown(wait=False)
