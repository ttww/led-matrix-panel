"""Presentation and validation of text overlays on the 128-pixel canvas."""

from functools import lru_cache
import math
import re
from datetime import datetime
from decimal import Decimal

from .formulas import calculate, parse_formula
from .overlay_effects import ICONS

from .layout import SIZE, Window
from .layout_sets import valid_name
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
    common = {"position", "box", "appearance", "icon", "animation", "transition", "fit", "pixels", "design"}
    if "design" in action and not valid_name(action["design"]):
        raise ValueError("Choose a design name up to 64 characters")
    if (action.get("icon", "None") not in ("None", *ICONS)
            or action.get("animation", "None") not in ("None", "Pulse", "Bounce", "Blink")
            or action.get("transition", "None") not in ("None", "Fade", "Slide")):
        raise ValueError("Unknown overlay effect")
    if type(action.get("fit", False)) is not bool:
        raise ValueError("Invalid auto fit option")
    if "pixels" in action and (not isinstance(action["pixels"], str)
                               or not re.fullmatch("(?:[a-fA-F0-9]{2048}){1,4}", action["pixels"])):
        raise ValueError("Expected 16 × 16 RGBA icon pixels")
    if "overlay_text" in action:
        text = action["overlay_text"]
        if not isinstance(text, str) or not text.strip() or len(text) > 256:
            raise ValueError("Enter 1–256 characters for the overlay")
        allowed = common | {"overlay_text"}
    else:
        allowed = common | {"overlay_source", "prefix", "suffix", "decimals", "max_age", "formula",
                            "template", "sources", "formats", "meter"}
        extra = action.get("sources", [])
        if (not isinstance(extra, list) or len(extra) > 3 or
                any(not isinstance(key, str) or not key.strip() or len(key) > 512 for key in extra)):
            raise ValueError("Choose up to three additional data sources")
        formats = action.get("formats", [])
        if not isinstance(formats, list) or len(formats) > 16:
            raise ValueError("Choose up to 16 value formats")
        for fmt in formats:
            if (not isinstance(fmt, dict) or fmt.keys() - {"op", "value", "color", "text"}
                    or fmt.get("op") not in ("=", ">=", "<=")
                    or not isinstance(fmt.get("value"), str) or not 1 <= len(fmt["value"]) <= 128
                    or not isinstance(fmt.get("text", ""), str) or len(fmt.get("text", "")) > 128
                    or not isinstance(fmt.get("color", ""), str)
                    or "color" in fmt and not re.fullmatch("#[0-9a-fA-F]{6}", fmt["color"])
                    or fmt["op"] != "=" and number(fmt["value"]) is None):
                raise ValueError("Check the value, threshold and color of each format")
        if "meter" in action:
            meter = action["meter"]
            if (not isinstance(meter, dict) or meter.keys() != {"kind", "min", "max"}
                    or meter["kind"] not in ("Bar", "Battery", "Trend")
                    or any(type(meter[k]) not in (int, float) or not -1e12 <= meter[k] <= 1e12
                           for k in ("min", "max")) or meter["min"] >= meter["max"]):
                raise ValueError("Choose a meter maximum greater than its minimum")
        if "formula" in action:
            if not isinstance(action["formula"], str):
                raise ValueError("Expected a numeric formula")
            parse_formula(action["formula"])
        if extra and "template" not in action:
            raise ValueError("Additional data sources require a template")
        if "template" in action:
            template = action["template"]
            if not isinstance(template, str) or not template.strip() or len(template) > 256:
                raise ValueError("Enter a template of up to 256 characters")
            for i in range(len(extra)):
                template = template.replace("{value%d}" % (i + 2), "")
            if re.search(r"[{}]", re.sub(r"\{(value|raw|source|time|date)\}", "", template)):
                raise ValueError("Check template fields and add a source for each numbered value")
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


def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def formatted(value, decimals):
    if type(value) in (float, int) and decimals is not None:
        return f"{Decimal(str(value)):.{decimals}f}"
    return " ".join(str(value).split())[:256]


@lru_cache(maxsize=128)
def trend(history, formula, low, high):
    converted = (calculate(formula, n) if formula else n for n in history)
    return tuple(max(0, min(1, (n - low) / (high - low))) for n in converted if n is not None)


def bind_overlay(action, value, now=None, samples=(), history=()):
    """Resolve labels, colors and meter values identically in preview and on the panel."""
    if "overlay_text" in action:
        return action, action["overlay_text"]
    raw = value
    if value is not None and "formula" in action:
        value = calculate(action["formula"], value)
    if value is None:
        return action, ""
    decimals = action.get("decimals")
    text = formatted(value, decimals)
    numeric = number(value)
    for fmt in action.get("formats", []):
        op, expected = fmt["op"], fmt["value"]
        threshold = number(expected)
        if op == "=":
            match = str(value) == expected or (numeric is not None and numeric == threshold)
        else:
            match = numeric is not None and (numeric >= threshold if op == ">=" else numeric <= threshold)
        if match:
            if fmt.get("text"):
                text = fmt["text"]
            if "color" in fmt:
                action = dict(action, appearance={**action.get("appearance", {}), "color": fmt["color"]})
    if "meter" in action:
        if numeric is None:
            return action, ""
        meter = action["meter"]
        fraction = (numeric - meter["min"]) / (meter["max"] - meter["min"])
        action = dict(action, _level=max(0, min(1, fraction)))
        if meter["kind"] == "Trend":
            values = trend(history, action.get("formula"), meter["min"], meter["max"])
            action["_trend"] = values if values and values[-1] == action["_level"] else (*values[-31:], action["_level"])
    if not text:
        return action, ""
    if "template" in action:
        now = now or datetime.now()
        fields = {"value": text, "raw": " ".join(str(raw).split())[:256], "time": now.strftime("%H:%M"),
                  "date": now.date().isoformat(), "source": action["overlay_source"]}
        for i, sample in enumerate(samples, 2):
            fields[f"value{i}"] = formatted(sample, decimals) if sample is not None else "–"
        result = re.sub(r"\{(\w+)\}", lambda m: fields.get(m[1], "–"), action["template"])
        return action, result[:384]
    return action, action.get("prefix", "") + text + action.get("suffix", "")


def overlay_window(key, action, text):
    window = Window(key, "ticker", *geometry(action), content=text,
                    settings={**DEFAULTS, **action.get("appearance", {})})
    effects = {k: action.get(k, "None") for k in ("icon", "animation", "transition")}
    if "meter" in action:
        effects.update(meter=action["meter"]["kind"], level=action["_level"], trend=action.get("_trend"))
    if "pixels" in action:
        effects["pixels"] = action["pixels"]
    if action.get("fit") or "\n" in text:
        effects["fit"] = True
    if any(v != "None" for v in effects.values()):
        window.effects = dict(effects, start=action.get("_start", 0), end=action.get("_end"))
    return window
