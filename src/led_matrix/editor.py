"""Browser editor metadata and receiver asset storage."""

import hashlib
import io
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageFont

from .hardware_control import FIELDS
from .layout import SIZE
from .modules.art import image_title
from .modules.display import CALIBRATION_COLORS, DISPLAY_FIELDS
from .modules.gallery import BUNDLED, GROUPS
from .modules.sayings import LANGUAGES
from .registry import LAYER_NAMES, MODULES
from .sync import MAX_ASSET, assets, remove_missing_photos
from .typography import custom_font

WEB = Path(__file__).with_name("web")
PAGES = {
    "/editor": ("index.html", "text/html"),
    "/editor.css": ("editor.css", "text/css"),
    "/displays.js": ("displays.js", "text/javascript"),
    "/lux.js": ("lux.js", "text/javascript"),
    "/gallery.js": ("gallery.js", "text/javascript"),
    "/sounds.js": ("sounds.js", "text/javascript"),
    "/connections.js": ("connections.js", "text/javascript"),
    "/overlays.js": ("overlays.js", "text/javascript"),
    "/topics.js": ("topics.js", "text/javascript"),
    "/automations.js": ("automations.js", "text/javascript"),
    "/controls.js": ("controls.js", "text/javascript"),
    "/kiosk.js": ("kiosk.js", "text/javascript"),
    "/editor.js": ("editor.js", "text/javascript"),
}


def editor_schema(hardware):
    modules = {}
    for name, module in MODULES.items():
        fields = {}
        for key, field in module.fields.items():
            fields[key] = {**asdict(field), "alpha": module.supports_alpha(key)}
        palettes = {}
        if module.editor_color:
            settings = {key: field.default for key, field in module.fields.items()}
            for style in module.fields["style"].choices:
                settings["style"] = style
                palettes[style] = {
                    key: "#" + bytes(module.editor_color(settings, key)).hex()
                    for key, field in module.fields.items() if field.is_color
                }
        modules[name] = {
            "label": LAYER_NAMES[name], "window": asdict(module.window), "fields": fields,
            "styles": {style: list(keys) for style, keys in (module.style_fields or {}).items()},
            "palettes": palettes,
        }
    modules["ticker"]["languages"] = LANGUAGES
    modules["gallery"]["groups"] = {name: list(group) for name, group in GROUPS.items()}
    modules["gallery"]["catalog"] = {
        name: [image_title(path) for path in images] for name, images in BUNDLED.items()
    }
    options = []
    if hardware:
        from .matrix_service import BOOLEAN_OPTIONS, NUMBER_OPTIONS
        options = [dict(key=key, label=label, hint=hint, bounds=NUMBER_OPTIONS.get(key),
                        boolean=key in BOOLEAN_OPTIONS) for key, label, _, hint in FIELDS]
    display = {key: asdict(field) for key, field in DISPLAY_FIELDS.items() if key != "lux_file"}
    return {"size": SIZE, "modules": modules, "display": display, "calibration_colors": CALIBRATION_COLORS,
            "hardware": options, "max_asset": MAX_ASSET}


def store_asset(directory, data, kind=None):
    if kind == "photo":
        with Image.open(io.BytesIO(data)) as photo:
            photo.verify()
    elif kind == "font":
        ImageFont.truetype(io.BytesIO(data), 12)
    name = "assets/" + hashlib.sha256(data).hexdigest()
    path = directory / name
    if not path.exists():
        with NamedTemporaryFile(dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            try:
                file.write(data)
                file.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)
    return name


def startup_snapshot(scenes, source, directory):
    """Translate trusted startup paths into portable references on first edit."""
    snapshot = scenes.to_dict()
    for scene in [snapshot, *snapshot["sets"].values()]:
        for window in scene["windows"]:
            settings = window["settings"]
            settings.pop("lux_file", None)
            if not custom_font(settings):
                settings.pop("font", None)
            for owner, key in assets(window):
                path = source / owner[key]
                if not path.is_file():
                    owner[key] = ""
                else:
                    if path.stat().st_size > MAX_ASSET:
                        raise ValueError("Startup asset exceeds 32 MiB")
                    owner[key] = store_asset(directory, path.read_bytes())
            remove_missing_photos(settings)
    return snapshot
