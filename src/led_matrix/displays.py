"""Physical display profiles shared by the matrix and room receivers."""

import fcntl
import hashlib
import json
import os
import time
from pathlib import Path
from threading import RLock
from uuid import uuid4

from .layout import Layout, SIZE, write_layout
from .layout_sets import LayoutSets, valid_name
from .settings import settings_for

LOCAL = "@matrix"
SCENE_FIELDS = {"factor", "contrast", "saturation", "preview_resolution", "render_resolution", "downscale_filter"}
DEVICE_FIELDS = {"mode", "brightness", "minimum", "location", "lux_curve", "lux_smoothing", "full_lux",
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
    windows = []
    for w in layout.windows:
        if w.module != "display":
            windows.append(w)
        elif w.visible:  # Transient automation brightness
            settings.update(w.settings)
            if "brightness" in w.settings:
                settings["factor"] = 100
    if override == "lux":
        settings["mode"] = "lux"
    elif override is not None:
        settings.update(mode="manual", brightness=override, factor=100)
    return OutputLayout(windows, layout.output, settings)


class OutputLayout(Layout):
    """Runtime calibration is excluded from serialization and layer ordering."""

    def __init__(self, windows, output, settings):
        super().__init__(windows, output)
        self.calibration = settings


class Displays:
    """Atomic read-modify-write with a separate lock inode across receiver processes."""

    def __init__(self, directory):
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
        self.runtime = runtime if runtime.is_dir() else None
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
                    self.stamp = stamp
            return self.records

    def update(self, name, *, size=None, initial=None, change=None):
        with self.lock, self.path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            records = self.read(True).copy()
            record = records.get(name, {}).copy()
            if change is not None:
                if not record or record["revision"] != change.get("revision"):
                    return False
                settings = validate_device(change.get("settings"))
                follow = change.get("follow", record["follow"])
                if type(follow) is not bool or (follow and name == LOCAL):
                    raise ValueError("Invalid brightness link")
                record.update(settings=settings, follow=follow, revision=uuid4().hex)
            elif not record:
                record.update(settings=validate_device(initial or {}), follow=False, revision=uuid4().hex)
            if size:
                record["size"] = list(size)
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

    def settings(self):
        record = self.read()[self.local]
        settings = record["settings"].copy()
        if "lux_file" in record:
            settings["lux_file"] = record["lux_file"]
        return settings

    def status_path(self, name):
        token = hashlib.sha256(f"{self.path.resolve()}\n{name}".encode()).hexdigest()
        return self.runtime / ("ledi-" + token)

    def report(self, name, source, scene, level, lux, port, modern=True):
        info = dict(source=source, scene=scene, brightness=level, lux=lux, port=port,
                    updated=time.time(), modern=modern)
        self.live[name] = info
        if self.runtime:
            try:
                write_layout(self.status_path(name), info)
            except OSError:
                # The renderer can keep running if shared memory is unavailable.
                self.runtime = None

    def public(self):
        result = {}
        for name, record in self.read(True).items():
            status = self.live.get(name)
            if self.runtime:
                try:
                    status = json.loads(self.status_path(name).read_text())
                except (OSError, ValueError):
                    pass
            if status and not 0 <= time.time() - status["updated"] < 6:
                status = None
            result[name] = {k: v for k, v in record.items() if k != "lux_file"}
            result[name]["status"] = status
        return {"local": self.local, "devices": result}
