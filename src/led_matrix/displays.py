"""Physical display profiles shared by the matrix and room receivers."""

import fcntl
import hashlib
import json
import os
import time
from pathlib import Path
from tempfile import gettempdir
from threading import RLock
from uuid import uuid4

from .layout import Layout, SIZE, write_layout
from .layout_sets import LayoutSets, valid_name
from .settings import settings_for
from .system_stats import client_readings

LOCAL = "@matrix"
SCENE_FIELDS = {"factor", "contrast", "saturation", "preview_resolution", "render_resolution", "downscale_filter"}
COLOR_FIELDS = {"red", "green", "blue", "gamma"}
DEVICE_FIELDS = COLOR_FIELDS | {"mode", "brightness", "minimum", "location", "lux_curve", "lux_smoothing", "full_lux",
                 "rotation", "pattern", "contrast", "saturation"}


def validate_device(settings):
    if not isinstance(settings, dict) or settings.keys() - DEVICE_FIELDS:
        raise ValueError("Invalid display settings")
    settings_for("display", settings)
    return settings


def combined(output, settings):
    result = {**output, **settings}
    for key in ("contrast", "saturation"):
        result[key] = min(200, round(output.get(key, 100) * settings.get(key, 100) / 100))
    return result


def migrate(scenes):
    """Keep rendering options and the startup panel orientation from legacy layouts."""
    layouts, panel = {}, {}
    for name, layout in scenes.layouts.items():
        old = next((w for w in reversed(layout.windows) if w.module == "display" and w.visible), None)
        settings = old.settings if old else {}
        if name == scenes.active:
            panel = {k: settings[k] for k in ("rotation", "pattern") if k in settings}
        output = {k: v for k, v in settings.items() if k in SCENE_FIELDS}
        output.update(layout.output)
        layouts[name] = Layout([w for w in layout.windows if w.module != "display"], output)
    return LayoutSets(scenes.active, layouts), panel


def resolved_layout(layout, device, override=None):
    """Adapt a device and scene to the renderer without modifying either saved object."""
    settings = combined(layout.output, device)
    if override == "lux":
        settings["mode"] = "lux"
    elif override is not None:
        settings.update(mode="manual", brightness=override, factor=100)
    return OutputLayout(layout.windows, layout.output, settings, override)


class OutputLayout(Layout):
    """Runtime calibration is excluded from serialization and layer ordering."""

    def __init__(self, windows, output, settings, override):
        super().__init__(windows, output)
        self.calibration = settings
        self.override = override


class Displays:
    """Atomic read-modify-write with a separate lock inode across receiver processes."""

    def __init__(self, directory):
        self.directory = directory.absolute()
        self.path = Path(os.environ.get("LEDI_DISPLAYS_FILE") or directory / "displays.json")
        self.room = os.environ.get("LEDI_ROOM_ID") or None
        if self.room and (not valid_name(self.room) or self.room == LOCAL):
            raise ValueError("Invalid LEDI_ROOM_ID")
        self.local = self.room or LOCAL
        self.lock = RLock()
        self.stamp = None
        self.checked = 0
        self.records = {}
        # Runtime readings must never generate continuous SD card writes.
        runtime = Path("/dev/shm")
        self.runtime = runtime if runtime.is_dir() else Path(gettempdir())
        self.live = {}

    def read(self, force=False):
        with self.lock:
            tick = time.monotonic()
            if force or tick >= self.checked:
                self.checked = tick + .25
                try:
                    stat = self.path.stat()
                except FileNotFoundError:
                    return {}
                stamp = stat.st_ino, stat.st_mtime_ns
                if stamp != self.stamp:
                    self.records = json.loads(self.path.read_text(encoding="utf-8"))
                    for record in self.records.values():
                        record.setdefault("power", True)
                    self.stamp = stamp
            return self.records

    @staticmethod
    def sources(records, name):
        """Only a registered room can receive its own scene on this host."""
        matrix = records.get(LOCAL, {}).get("ws_port")
        room = records.get(name, {}).get("ws_port")
        if matrix and room and matrix != room:
            return {"Mirror": matrix, "Room": room}
        return {}

    def update(self, name, *, size=None, initial=None, change=None, toggle=False, ws_port=None,
               http_port=None, connected=None):
        with self.lock, self.path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            records = self.read(True).copy()
            record = records.get(name, {}).copy()
            if toggle:
                record.update(power=not record["power"], revision=uuid4().hex)
            elif change is not None:
                if not record or record["revision"] != change.get("revision"):
                    return False
                if "source" in change:
                    if not isinstance(change["source"], str) or change["source"] not in self.sources(records, name):
                        raise ValueError("Invalid source for this display")
                    record["source"] = change["source"]
                settings = validate_device(change.get("settings", record["settings"]))
                follow = change.get("follow", record["follow"])
                if type(follow) is not bool or (follow and name == LOCAL):
                    raise ValueError("Invalid brightness link")
                power = change.get("power", record["power"])
                if type(power) is not bool:
                    raise ValueError("Invalid display power")
                record.update(settings=settings, follow=follow, power=power, revision=uuid4().hex)
            elif not record:
                record.update(settings=validate_device(initial or {}), follow=False, power=True, revision=uuid4().hex)
            if size:
                record["size"] = list(size)
            if ws_port:
                record["ws_port"] = ws_port
            if http_port:
                record["http_port"] = http_port
            if connected:
                record.setdefault("source", connected)
            if records.get(name) != record:
                records[name] = record
                write_layout(self.path, records)
                self.checked = 0
            return record["revision"]

    def initialize(self, scenes, seed=None):
        clean, panel = migrate(scenes)
        if seed and not self.room and scenes == clean and self.local not in self.read() and seed.is_file():
            panel = json.loads(seed.read_text(encoding="utf-8"))
        self.update(self.local, size=None if self.room else (SIZE, SIZE), initial=panel)
        return clean

    def lux_file(self):
        # The matrix sensor file stays in the receiver directory when the scene changes.
        return self.directory / self.read()[LOCAL].get("lux_file", "ambient-lux.txt")

    def settings(self):
        return self.read()[self.local]["settings"].copy()

    def output_layout(self, layout, override):
        settings = self.settings()
        if settings.get("mode") == "lux" or override == "lux":
            settings["lux_file"] = "" if self.room else str(self.lux_file())
        return resolved_layout(layout, settings, override)

    def status_path(self, name):
        token = hashlib.sha256(f"{self.path.resolve()}\n{name}".encode()).hexdigest()
        return self.runtime / ("ledi-" + token)

    def report(self, name, source, scene, level, lux, port, modern=True, *,
               target=None, brightness_source=None, system=None):
        info = dict(source=source, scene=scene, brightness=level, lux=lux, port=port,
                    updated=time.time(), modern=modern, target=target, brightness_source=brightness_source,
                    system=client_readings(system))
        self.live[name] = info
        if self.runtime:
            try:
                write_layout(self.status_path(name), info)
            except OSError:
                # The renderer can keep running if shared memory is unavailable.
                self.runtime = None

    def status(self, name):
        """Read the most recent sample, including reports sent to the other receiver."""
        status = self.live.get(name)
        if self.runtime:
            try:
                status = json.loads(self.status_path(name).read_text())
            except (OSError, ValueError):
                pass
        if status and 0 <= time.time() - status["updated"] < 6:
            return status
        return None

    def public(self):
        result = {}
        records = self.read(True)
        for name, record in records.items():
            status = self.status(name)
            item = {k: v for k, v in record.items() if k not in ("lux_file", "ws_port", "source")}
            if self.sources(records, name):
                item["source"] = record.get("source") or (status and status["source"]) or "Mirror"
            result[name] = dict(item, status=status)
        return {"local": self.local, "devices": result}
