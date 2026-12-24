"""Validate the settings declared by each display module."""

from PIL import ImageColor

from .layer_types import rgba_color
from .modules.display import DISPLAY_FIELDS, validate_lux_curve
from .modules.gallery import validate_gallery
from .modules.sayings import LANGUAGES
from .registry import RENDER_MODULES
from .weather import coordinates


def settings_for(module, overrides):
    fields = DISPLAY_FIELDS if module == "display" else RENDER_MODULES[module].fields
    if module == "ticker" and isinstance(overrides, dict) and "language" in overrides:
        overrides = overrides.copy()
        legacy = overrides.pop("language")
        overrides.setdefault("languages", [legacy])
    if module == "weather" and isinstance(overrides, dict) and "divider_color" in overrides:
        # Older dashboards may still have a saved bottom-divider color.
        overrides = {key: value for key, value in overrides.items() if key != "divider_color"}
    if not isinstance(overrides, dict) or overrides.keys() - fields.keys():
        raise ValueError(f"Invalid settings for {module}")
    values = {}
    for key, field in fields.items():
        value = overrides.get(key, field.default)
        if type(value) is not type(field.default) and not (type(field.default) is float and type(value) is int):
            raise ValueError(f"Invalid type for {field.label}")
        if field.choices and value not in field.choices:
            raise ValueError(f"{field.label}: choose from {', '.join(field.choices)}")
        if field.bounds and not field.bounds[0] <= value <= field.bounds[1]:
            raise ValueError(f"{field.label}: expected {field.bounds[0]} to {field.bounds[1]}")
        if field.is_color:
            if value == "auto" and field.default == "auto":
                pass
            elif RENDER_MODULES[module].supports_alpha(key):
                rgba_color(value)
            elif len(ImageColor.getrgb(value)) != 3:
                raise ValueError(f"{field.label}: expected an RGB color")
        if key == "label" and (len(value) > 48 or not value.isprintable()):
            raise ValueError("Use a single line of up to 48 characters")
        if key == "location":
            coordinates(value)
        values[key] = value.copy() if isinstance(value, list) else value
    if module == "display":
        validate_lux_curve(values["lux_curve"])
    if module == "gallery":
        validate_gallery(values)
    if module == "ticker":
        languages = values["languages"]
        if (not languages or not all(isinstance(code, str) and code in LANGUAGES for code in languages)
                or len(set(languages)) != len(languages)):
            raise ValueError("Choose at least one language and select each language only once")
    return values
