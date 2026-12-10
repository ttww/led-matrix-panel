"""Portable display layout. Window order is back to front."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import List

from .settings import settings_for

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

    def move(self, x, y):
        self.x = max(0, min(x, SIZE - self.width))
        self.y = max(0, min(y, SIZE - self.height))

    def resize(self, width, height):
        self.width = max(1, min(width, SIZE - self.x))
        self.height = max(1, min(height, SIZE - self.y))


@dataclass
class Layout:
    windows: List[Window]

    @classmethod
    def demo(cls):
        return cls([
            Window("picture", "photo", 4, 33, 120, 71),
            Window("time", "clock", 16, 3, 96, 27),
            Window("weather", "weather", 64, 34, 60, 20),
            Window("calendar", "date", 4, 88, 120, 16, settings={"background": "transparent"}),
            Window("forecast", "forecast", 4, 56, 120, 22, visible=False),
            Window("analog", "analog", 4, 32, 54, 54, visible=False),
            Window("eyes", "eyes", 0, 0, SIZE, SIZE, visible=False),
            Window("tesseract", "tesseract", 0, 0, SIZE, SIZE, visible=False),
            Window("life", "life", 0, 0, SIZE, SIZE, visible=False),
            Window("display", "display", 0, 0, SIZE, SIZE, visible=False),
            Window("news", "ticker", 0, 110, 128, 16, content="Willkommen zu Hause!"),
        ])

    @classmethod
    def load(cls, path, modules):
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")), modules)

    @classmethod
    def from_dict(cls, data, modules):
        if not isinstance(data, dict) or not isinstance(data.get("windows"), list):
            raise ValueError("Expected a windows array")
        windows = []
        ids = set()
        for item in data["windows"]:
            try:
                w = Window(**item)
            except TypeError as exc:
                raise ValueError(f"Invalid window: {exc}") from exc
            if (not isinstance(w.id, str) or not w.id or w.id in ids
                    or not isinstance(w.module, str) or w.module not in modules
                    or not isinstance(w.visible, bool) or not isinstance(w.content, str)):
                raise ValueError(f"Invalid window settings: {w.id!r}")
            if (any(type(v) is not int for v in (w.x, w.y, w.width, w.height))
                    or min(w.x, w.y) < 0 or min(w.width, w.height) < 1
                    or w.x + w.width > SIZE or w.y + w.height > SIZE):
                raise ValueError(f"Window outside the display: {w.id}")
            settings_for(w.module, w.settings)
            windows.append(w)
            ids.add(w.id)
        return cls(windows)

    def save(self, path: Path):
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            name = Path(tmp.name)
        try:
            name.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)
