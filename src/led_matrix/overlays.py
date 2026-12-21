"""Presentation and validation of text overlays on the 128-pixel canvas."""

import re
from datetime import datetime
from decimal import Decimal

from .formulas import calculate, parse_formula
from .overlay_effects import ICONS

from .layout import SIZE, Window
from .typography import FONT_BUILTIN, FONT_FILES

DEFAULTS = {
    "size": 14, "font_preset": "IBM Plex Mono", "color": "#ffffff",
    "background": "#000000bc", "opacity": 100, "motion": "Center",
}


def geometry(action):
    if "box" in action:
        return action["box"]
    return [0, 0 if action.get("position") == "top" else SIZE - 17, SIZE, 17]


def validate_overlay(action):
    common = {"position", "box", "appearance", "icon", "animation", "transition"}
    if (action.get("icon", "None") not in ("None", *ICONS)
            or action.get("animation", "None") not in ("None", "Pulse", "Bounce")
            or action.get("transition", "None") not in ("None", "Fade", "Slide")):
        raise ValueError("Unknown overlay effect")
    if "overlay_text" in action:
        text = action["overlay_text"]
        if not isinstance(text, str) or not text.strip() or len(text) > 256:
            raise ValueError("Enter 1–256 characters for the overlay")
        allowed = common | {"overlay_text"}
    else:
        allowed = common | {"overlay_source", "prefix", "suffix", "decimals", "max_age", "formula", "template"}
        if "formula" in action:
            if not isinstance(action["formula"], str):
                raise ValueError("Expected a numeric formula")
            parse_formula(action["formula"])
        if "template" in action:
            template = action["template"]
            if not isinstance(template, str) or not template.strip() or len(template) > 256:
                raise ValueError("Enter a template of up to 256 characters")
            if re.search(r"[{}]", re.sub(r"\{(value|raw|source|time|date)\}", "", template)):
                raise ValueError("Use {value}, {raw}, {source}, {time} or {date}")
        key = action["overlay_source"]
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Expected a live overlay source")
        for field in ("prefix", "suffix"):
            value = action.get(field, "")
            if not isinstance(value, str) or len(value) > 64:
                raise ValueError("Expected short overlay labels")
        for field, limit in (("decimals", 4), ("max_age", 604800)):
            value = action.get(field, 0)
            if type(value) is not int or not 0 <= value <= limit:
                raise ValueError(f"{field} must be an integer from 0 to {limit}")
    if action.keys() - allowed or action.get("position", "bottom") not in ("top", "bottom"):
        raise ValueError("Invalid overlay fields")
    box = geometry(action)
    if not isinstance(box, list) or len(box) != 4 or any(type(n) is not int for n in box):
        raise ValueError("Expected [x, y, width, height]")
    x, y, width, height = box
    if min(x, y) < 0 or min(width, height) < 1 or x + width > SIZE or y + height > SIZE:
        raise ValueError("Overlay must fit on the display")
    style = action.get("appearance", {})
    if not isinstance(style, dict) or style.keys() - DEFAULTS.keys():
        raise ValueError("Invalid overlay appearance")
    style = {**DEFAULTS, **style}
    if (style["font_preset"] not in (FONT_BUILTIN, *FONT_FILES)
            or style["motion"] not in ("Center", "Scroll")
            or type(style["size"]) is not int or not 1 <= style["size"] <= 64
            or type(style["opacity"]) is not int or not 0 <= style["opacity"] <= 100):
        raise ValueError("Invalid overlay font, size, motion or opacity")
    for key, digits in (("color", 6), ("background", 8)):
        if not isinstance(style[key], str) or not re.fullmatch(f"#[0-9a-fA-F]{{{digits}}}", style[key]):
            raise ValueError(f"Expected {digits} hex digits for {key}")


def label(action, value, now=None):
    if "overlay_text" in action:
        return " ".join(action["overlay_text"].splitlines())
    if value is None:
        return ""
    raw = value
    if "formula" in action:
        value = calculate(action["formula"], value)
    if type(value) in (float, int) and "decimals" in action:
        value = f"{Decimal(str(value)):.{action['decimals']}f}"
    text = "" if value is None else " ".join(str(value).split())[:256]
    if not text:
        return ""
    if "template" in action:
        now = now or datetime.now()
        fields = {"value": text, "raw": str(raw), "time": now.strftime("%H:%M"),
                  "date": now.date().isoformat(), "source": action["overlay_source"]}
        result = re.sub(r"\{(\w+)\}", lambda m: fields[m[1]], action["template"])
        return " ".join(result.splitlines())[:384]
    return " ".join((action.get("prefix", "") + text + action.get("suffix", "")).splitlines())


def overlay_window(key, action, text):
    window = Window(key, "ticker", *geometry(action), content=text,
                    settings={**DEFAULTS, **action.get("appearance", {})})
    effects = {k: action.get(k, "None") for k in ("icon", "animation", "transition")}
    if any(v != "None" for v in effects.values()):
        window.effects = dict(effects, start=action.get("_start", 0), end=action.get("_end"))
    return window
