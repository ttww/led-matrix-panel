"""Receive scene descriptions and fetch immutable assets outside the display loop."""

from collections import deque
from datetime import date
from http.client import HTTPException
import hashlib
import json
from pathlib import Path
from queue import Empty, Full, Queue
import re
from tempfile import NamedTemporaryFile
from threading import Event, Thread
import time
from urllib.parse import urlsplit
from urllib.request import urlopen

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from led_matrix.alarms import validate_alarms
from led_matrix.displays import validate_device
from led_matrix.layout import Layout, write_layout
from led_matrix.registry import MODULES
from led_matrix.sounds import CUSTOM, TONES, validate_config
from led_matrix.sync import MAX_ASSET, assets


def fetch_asset(base, token, target):
    if not re.fullmatch("[0-9a-f]{64}", token):
        raise ValueError("Invalid asset ID")
    if target.is_file():
        return
    target.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        path = Path(tmp.name)
        try:
            digest = hashlib.sha256()
            with urlopen(base + "/client/assets/" + token, timeout=10) as response:
                for chunk in iter(lambda: response.read(65536), b""):
                    if tmp.tell() + len(chunk) > MAX_ASSET:
                        raise ValueError("Oversized asset")
                    digest.update(chunk)
                    tmp.write(chunk)
            if digest.hexdigest() != token:
                raise ValueError("Asset digest mismatch")
            tmp.close()
            path.replace(target)
        finally:
            path.unlink(missing_ok=True)


def prepare(config, directory, host):
    if "device" in config:
        validate_device(config["device"])
    layout = Layout.from_dict(config, MODULES)
    base = f"http://{host}:{int(config['http'])}"
    for item in config["windows"]:
        for owner, key in assets(item):
            name = owner[key]
            if not re.fullmatch("assets/[0-9a-f]{64}", name):
                raise ValueError("Non-portable asset path")
            fetch_asset(base, name[7:], directory / name)
        if "lux_file" in item["settings"]:
            raise ValueError("Local lux paths cannot be supplied by a server")
    if config["room"]:
        validate_config(config["audio"])
        validate_alarms(config["alarms"], TONES.keys() | config["sounds"].keys())
        for key, (_, token) in config["sounds"].items():
            if not CUSTOM.fullmatch(key):
                raise ValueError("Invalid audio key")
            fetch_asset(base, token, directory / "sounds" / (key + ".wav"))
    return layout


def weather_maps(state):
    current, daily = {}, {}
    for location, reading, forecast in state["weather"]:
        current[tuple(location)] = reading
        if forecast:
            daily[tuple(location)] = [(date.fromisoformat(day), *temps) for day, *temps in forecast]
    return current, daily


def cache_directory(root, url, name):
    key = hashlib.sha256((url + "\n" + name).encode()).hexdigest()[:16]
    return root / key


class Link:
    def __init__(self, url, name, size, directory, device_path=None):
        parsed = urlsplit(url)
        if parsed.scheme != "ws" or not parsed.hostname or parsed.username:
            raise ValueError("Expected ws://host:port on a trusted LAN")
        self.entry = self.url = url
        self.host = parsed.hostname
        self.initial_directory = self.directory = directory
        self.path = directory / "last.json"
        self.device_path = device_path or directory / "device.json"
        self.device = self.read_device()
        self.telemetry = None
        self.hello = dict(type="HELLO", version=1, device=True, switch=True, id=name, width=size[0], height=size[1])
        self.closed = Event()
        self.connected = False
        self.outgoing = Queue(8)
        self.output = self.result = None
        self.origin = time.monotonic()
        self.saved = None

    @property
    def scene(self):
        return self.output[1] if self.output else None

    def select_port(self, port):
        """Switch receivers on the configured host, retaining the last complete frame."""
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Invalid source port")
        entry = urlsplit(self.entry)
        if port == (entry.port or 80):
            self.url = self.entry
            self.directory = self.initial_directory
        else:
            host = f"[{self.host}]" if ":" in self.host else self.host
            self.url = entry._replace(netloc=f"{host}:{port}").geturl()
            self.directory = cache_directory(self.device_path.parent, self.url, self.hello["id"])
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "last.json"
        self.saved = self.result = self.telemetry = None

    def read_device(self):
        try:
            profile = json.loads(self.device_path.read_text())
            validate_device(profile["device"])
            if "entry" in profile and (type(profile.get("port")) is not int or not 1 <= profile["port"] <= 65535):
                return None
            return profile
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def publish(self, config, layout, state):
        current, daily = weather_maps(state)
        # Do not log every status update, brightness sample or animation frame to SD.
        if "drag" not in state and self.saved != config:
            offline = dict(state, feedback=None)
            offline.pop("override", None)
            write_layout(self.path, {"config": config, "state": offline})
            self.saved = config
        if "device" in config:
            device = {"device": config["device"], "follow": config.get("follow", False),
                      "power": state.get("power", True), "entry": self.entry, "port": urlsplit(self.url).port or 80}
            if device != self.device:
                write_layout(self.device_path, device)
                self.device = device
        # Hand off assets and their scene together, after the new source is ready.
        self.output = self.directory, (config, layout, state, current, daily)

    def start(self):
        if self.device and self.device.get("entry") == self.entry:
            self.select_port(self.device["port"])
        if self.path.is_file():
            try:
                snapshot = json.loads(self.path.read_text())
                config = snapshot["config"]
                if self.device:
                    config.update(device=self.device["device"], follow=self.device.get("follow", False))
                    snapshot["state"]["power"] = self.device.get("power", True)
                snapshot["state"]["feedback"] = None
                self.saved = config
                self.publish(config, Layout.from_dict(config, MODULES), snapshot["state"])
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print(f"Cannot load offline scene: {exc}", flush=True)
        Thread(target=self.run, name="display-link", daemon=True).start()

    def send(self, action, data, point):
        if not self.connected:
            return False
        try:
            self.outgoing.put_nowait((time.monotonic(), dict(type="EVENT", action=action, data=data), point))
            return True
        except Full:
            return False

    def session(self, ws):
        ws.send(json.dumps(self.hello))
        # The receiver replies once per event, in order, within this connection.
        pending = deque()
        config = None
        last = time.monotonic()
        report = 0
        while not self.closed.is_set():
            if self.connected and config and "device" in config and self.telemetry and time.monotonic() >= report:
                sample, self.telemetry = self.telemetry, None
                ws.send(json.dumps(dict(type="DISPLAY", **sample)))
                report = time.monotonic() + 1
            if time.monotonic() - last > 25:
                raise TimeoutError("Heartbeat missing")
            try:
                stamp, event, point = self.outgoing.get_nowait()
                if time.monotonic() - stamp < 2:
                    ws.send(json.dumps(event))
                    pending.append((point, stamp))
            except Empty:
                pass
            try:
                msg = json.loads(ws.recv(timeout=.08))
            except TimeoutError:
                continue
            last = time.monotonic()
            if msg["type"] == "SOURCE":
                return msg["port"]
            if msg["type"] == "CONFIG":
                config = msg
                layout = prepare(config, self.directory, self.host)
            elif msg["type"] == "STATE" and config:
                if not self.connected:
                    self.telemetry = None
                self.publish(config, layout, msg)
                self.connected = True
            elif msg["type"] == "HEARTBEAT":
                self.origin = last - msg["elapsed"] - max(0, min(1, time.time() - msg["timestamp"]))
            elif msg["type"] == "RESULT" and pending:
                point, sent = pending.popleft()
                self.result = (last, msg, point, sent)

    def run(self):
        fallback = urlsplit(self.entry).port or 80
        while not self.closed.is_set():
            try:
                with connect(self.url, proxy=None, open_timeout=6, close_timeout=2,
                             compression=None, max_size=2 * 1024**2) as ws:
                    port = self.session(ws)
                if port is not None:
                    fallback = urlsplit(self.url).port or 80
                    self.select_port(port)
                    continue
            except (OSError, HTTPException, WebSocketException, ValueError, KeyError, TypeError) as exc:
                print(f"Offline, retrying: {exc}", flush=True)
                # The other receiver can redirect us again if the selection changes.
                current = urlsplit(self.url).port or 80
                if current != fallback:
                    self.select_port(fallback)
                    fallback = current
            finally:
                self.connected = False
                if self.scene and ("drag" in self.scene[2] or self.scene[2].get("feedback")):
                    config, layout, state, current, daily = self.scene
                    state = state.copy()
                    state.pop("drag", None)
                    state["feedback"] = None
                    self.output = self.output[0], (config, layout, state, current, daily)
                # Never replay a light toggle after reconnecting.
                while not self.outgoing.empty():
                    self.outgoing.get_nowait()
            self.closed.wait(5)
