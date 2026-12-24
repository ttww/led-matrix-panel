"""Named layouts stored together with the active layout."""

import fcntl
import json
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from typing import Dict

from .layout import Layout, write_layout


def valid_name(name):
    return (isinstance(name, str) and 0 < len(name) <= 64
            and name == name.strip() and name.isprintable())


@dataclass(frozen=True)
class LayoutSets:
    active: str
    layouts: Dict[str, Layout]

    @classmethod
    def single(cls, layout):
        return cls("Default", {"Default": layout})

    @classmethod
    def load(cls, path, modules):
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")), modules)

    @classmethod
    def from_dict(cls, data, modules):
        layout = Layout.from_dict(data, modules)
        if "active_set" not in data and "sets" not in data:
            return cls.single(layout)
        active = data.get("active_set")
        sets = data.get("sets")
        if (not valid_name(active) or not isinstance(sets, dict)
                or active in sets or not all(valid_name(name) for name in sets)):
            raise ValueError("Invalid layout sets")
        layouts = {name: Layout.from_dict(saved, modules) for name, saved in sets.items()}
        layouts[active] = layout
        return cls(active, layouts)

    def to_dict(self):
        def export(layout):
            data = asdict(layout)
            if not layout.output:
                del data["output"]
            return data

        data = export(self.layouts[self.active])
        data["active_set"] = self.active
        data["sets"] = {name: export(layout) for name, layout in self.layouts.items()
                        if name != self.active}
        return data

    def save(self, path, *, starts=None):
        data = self.to_dict()
        if starts:
            data["start_scenes"] = starts
        write_layout(path, data)


class SceneLibrary:
    """One atomic layout file, projected with each display's own startup scene."""

    def __init__(self, path, displays):
        self.path = path
        self.displays = displays
        self.starts = {}
        self.stamp = None

    @contextmanager
    def locked(self):
        # The data file is replaced on each commit. Lock a stable inode instead.
        with self.path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def version(self):
        try:
            stat = self.path.stat()
        except FileNotFoundError:
            return None
        return stat.st_ino, stat.st_mtime_ns

    def read(self, modules):
        stamp = self.version()
        if stamp is None or stamp == self.stamp:
            return None
        data = json.loads(self.path.read_text(encoding="utf-8"))
        sets = LayoutSets.from_dict(data, modules)
        self.starts = data.get("start_scenes", {})
        self.stamp = stamp
        return LayoutSets(self.starts.get(self.displays.local, sets.active), sets.layouts)

    def save(self, scenes, previous):
        starts = dict.fromkeys(self.displays.read(True), previous.active)
        starts.update(self.starts)
        starts[self.displays.local] = scenes.active
        for device, name in starts.items():
            if name not in scenes.layouts:
                renamed = scenes.layouts.keys() - previous.layouts.keys()
                if len(renamed) != 1:
                    raise ValueError(f"{name} is the startup scene of {device}")
                starts[device] = next(iter(renamed))
        scenes.save(self.path, starts=starts)
        self.starts = starts
        self.stamp = self.version()
