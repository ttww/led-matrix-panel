"""Bindings for gestures on the active scene. The browser only supplies coordinates."""

import re

from .layout import SIZE
from .layout_sets import valid_name

GESTURES = ("tap", "double", "hold")
SWIPES = {"left": "next", "right": "previous", "up": "brighter", "down": "dimmer"}
LOCAL = ("previous", "next", "brighter", "dimmer", "auto_brightness", "power", "skip", "snooze", "stop")
HA = ("ha.toggle", "ha.turn_on", "ha.turn_off")


def valid_target(kind, value):
    if not isinstance(value, str) or not 1 <= len(value) <= 256:
        return False
    if kind == "ha":
        return bool(re.fullmatch(r"(light|switch|input_boolean)\.[a-z0-9_]+", value))
    return value.isprintable() and not any(c in value for c in "+#") and not value.startswith("$")


def validate_events(events):
    if not isinstance(events, dict) or events.keys() - set(GESTURES):
        raise ValueError("Invalid touch gesture")
    for binding in events.values():
        if not isinstance(binding, dict):
            raise ValueError("Expected a touch action")
        action = binding.get("action")
        target = binding.get("target")
        if action in LOCAL and binding.keys() == {"action"}:
            continue
        if binding.keys() == {"action", "target"}:
            if action in ("scene", "toggle_alarm") and valid_name(target):
                continue
            if action in HA and valid_target("ha", target):
                continue
        if (action == "mqtt.publish" and binding.keys() == {"action", "target", "payload"}
                and valid_target("mqtt", target) and isinstance(binding["payload"], str)
                and 0 < len(binding["payload"]) <= 1024):
            continue
        raise ValueError("Invalid touch action or target")


def targets(layout, gesture):
    """Return normalized hit boxes without exposing actions or credentials to the kiosk."""
    for w in reversed(layout.windows):
        if w.visible and w.opacity and w.module != "display" and gesture in w.events:
            yield (w.x / SIZE, w.y / SIZE, (w.x + w.width) / SIZE, (w.y + w.height) / SIZE), w.events[gesture]


def hit(layout, data):
    if not isinstance(data, dict) or data.keys() != {"x", "y", "gesture"}:
        raise ValueError("Expected a gesture and position")
    x, y, gesture = data["x"], data["y"], data["gesture"]
    if (not isinstance(gesture, str) or (gesture not in GESTURES and gesture not in SWIPES) or
            any(type(n) not in (int, float) or not 0 <= n < 1 for n in (x, y))):
        raise ValueError("Invalid gesture or position")
    if gesture in SWIPES:
        return {"action": SWIPES[gesture]}
    for (left, top, right, bottom), binding in targets(layout, gesture):
        if left <= x < right and top <= y < bottom:
            return binding
    return None
