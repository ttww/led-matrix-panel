"""Portable display layout. Window order is back to front."""

import json
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import List

SIZE = 128


@dataclass
class Window:
    id: str
    module: str
    x: int
    y: int
    width: int
    height: int
    visible: bool = True
    content: str = ""

    settings: dict = field(default_factory=dict)
    events: dict = field(default_factory=dict)
    opacity: int = 100

    def move(self, x, y):
        self.x = max(0, min(x, SIZE - self.width))
        self.y = max(0, min(y, SIZE - self.height))

    def resize(self, width, height):
        self.width = max(1, min(width, SIZE - self.x))
        self.height = max(1, min(height, SIZE - self.y))


@dataclass
class Layout:
    windows: List[Window]
    output: dict = field(default_factory=dict)

    @classmethod
    def demo(cls):
        from .registry import MODULES

        return cls([deepcopy(module.window) for module in MODULES.values()])

    @classmethod
    def load(cls, path, modules):
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")), modules)

    @classmethod
    def from_dict(cls, data, modules):
        from .modules.gallery import migrate_gallery
        from .registry import LEGACY
        from .settings import settings_for
        from .touch import validate_events

        if not isinstance(data, dict) or not isinstance(data.get("windows"), list):
            raise ValueError("Expected a windows array")
        allowed = set(modules)
        if "gallery" in allowed:
            allowed.update(LEGACY)
            allowed.add("display")  # Read pre-profile layouts for migration.
        windows = []
        ids = set()
        for item in data["windows"]:
            try:
                w = Window(**item)
            except TypeError as exc:
                raise ValueError(f"Invalid window: {exc}") from exc
            if (not isinstance(w.id, str) or not w.id or w.id in ids
                    or not isinstance(w.module, str) or w.module not in allowed
                    or not isinstance(w.visible, bool) or not isinstance(w.content, str)):
                raise ValueError(f"Invalid window settings: {w.id!r}")
            if (any(type(v) is not int for v in (w.x, w.y, w.width, w.height))
                    or min(w.x, w.y) < 0 or min(w.width, w.height) < 1
                    or w.x + w.width > SIZE or w.y + w.height > SIZE):
                raise ValueError(f"Window outside the display: {w.id}")
            if type(w.opacity) is not int or not 0 <= w.opacity <= 100:
                raise ValueError("Layer opacity must be between 0 and 100")
            validate_events(w.events)
            validated = settings_for(w.module, w.settings)
            if w.module == "ticker" and "language" in w.settings:
                w.settings = dict(w.settings, languages=validated["languages"])
                del w.settings["language"]
            windows.append(w)
            ids.add(w.id)
        migrate_gallery(windows)
        from .displays import SCENE_FIELDS
        output = data.get("output", {})
        if not isinstance(output, dict) or output.keys() - SCENE_FIELDS:
            raise ValueError("Invalid scene output")
        settings_for("display", output)
        return cls(windows, output)

    def save(self, path: Path):
        write_layout(path, asdict(self))


class DragLayout(Layout):
    """Transient geometry for one widget, leaving the published layout intact."""

    def __init__(self, base, geometry):
        if not isinstance(geometry, dict) or geometry.keys() != {"id", "x", "y", "width", "height"}:
            raise ValueError("Expected a widget ID and geometry")
        x, y, width, height = (geometry[k] for k in ("x", "y", "width", "height"))
        if (any(type(n) is not int for n in (x, y, width, height))
                or min(x, y) < 0 or min(width, height) < 1 or x+width > SIZE or y+height > SIZE):
            raise ValueError("Widget outside the display")
        super().__init__(base.windows.copy(), base.output)
        self.base = base
        self.geometry = geometry
        for i, w in enumerate(self.windows):
            if w.id == geometry["id"] and w.module != "display":
                self.windows[i] = replace(w, **geometry)
                return
        raise ValueError("Unknown widget")


def write_layout(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
    try:
        name.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)
