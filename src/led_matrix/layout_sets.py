"""Named layouts stored together with the active layout."""

import json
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

    def save(self, path):
        write_layout(path, self.to_dict())
