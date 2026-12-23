"""Local schedules, state transitions and non-destructive display overrides."""

import math
import operator
import re
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from functools import lru_cache

from .layout import Layout, SIZE, Window
from .layout_sets import valid_name
from .overlays import bind_overlay, geometry, number, overlay_window, validate_overlay
from .registry import MODULES
from .render import active_display
from .settings import settings_for
from .sounds import validate_sound
from .solar import latest_sun_event, sun_matches, validate_sun

WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
COMPARE = {"eq": operator.eq, "ne": operator.ne, "lt": operator.lt,
           "le": operator.le, "gt": operator.gt, "ge": operator.ge}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def scalar(value):
    return type(value) in (str, bool, int) or type(value) is float and math.isfinite(value)


@lru_cache(maxsize=256)
def clock(text):
    require(re.fullmatch(r"\d\d:\d\d(:\d\d)?", text), "Expected HH:MM or HH:MM:SS")
    return time.fromisoformat(text)


def validate_condition(c, event=False, depth=0):
    require(isinstance(c, dict) and c and depth < 8, "Invalid condition or too deeply nested")
    if "state" in c:
        op = c.get("op", "eq")
        if op == "changed":
            require(event and c.keys() == {"state", "op"} and isinstance(c["state"], str)
                    and c["state"].startswith(("mqtt.", "ha.")), "Changed requires an MQTT or HA event")
            return
        if op == "available":
            require(not event and c.keys() == {"state", "op"} and isinstance(c["state"], str)
                    and c["state"].strip(), "Has value requires a state condition")
            return
        if "message" in c:
            require(event and c["message"] is True and isinstance(c["state"], str)
                    and c["state"].startswith("mqtt."), "Message events require an MQTT source")
        require(c.keys() <= {"state", "op", "value", "message"} and isinstance(c["state"], str)
                and c["state"].strip() and isinstance(op, str) and op in COMPARE
                and scalar(c.get("value")), "Expected state, comparison and a scalar value")
        require(op in ("eq", "ne") or type(c["value"]) in (int, float),
                "Ordering requires a numeric value")
        return
    require(len(c) == 1, "Use all or any to combine conditions")
    kind, value = next(iter(c.items()))
    if kind == "sun":
        validate_sun(value, event)
    elif kind == "calendar":
        keys = {"from", "to", "weekdays"} | ({"at"} if event else {"start", "end"})
        require(isinstance(value, dict) and value and value.keys() <= keys, "Invalid calendar fields")
        require(not event or "at" in value, "Calendar event needs at")
        for key in ("at", "start", "end"):
            if key in value:
                require(isinstance(value[key], str), "Expected a time")
                clock(value[key])
        require(("start" in value) == ("end" in value), "Provide both start and end")
        if "start" in value:
            require(clock(value["start"]) != clock(value["end"]), "Start and end must differ")
        days = value.get("weekdays", list(WEEK))
        require(isinstance(days, list) and days and all(d in WEEK for d in days), "Invalid weekdays")
        first = value.get("from")
        last = value.get("to", first)
        if "from" in value or "to" in value:
            for day in (first, last):
                require(isinstance(day, str) and re.fullmatch(r"(\d{4}-)?\d\d-\d\d", day),
                        "Expected MM-DD or YYYY-MM-DD")
                date.fromisoformat("2000-" + day if len(day) == 5 else day)
            require(len(first) == len(last) and (len(first) == 5 or first <= last), "Invalid date range")
    elif not event and kind in ("all", "any", "not"):
        children = [value] if kind == "not" else value
        require(isinstance(children, list) and children, "Empty condition group")
        for child in children:
            validate_condition(child, depth=depth+1)
    else:
        raise ValueError("Expected calendar or state trigger")


def target(action, scenes):
    name = action.get("set")
    require(isinstance(name, str) and name in scenes.layouts, f"Unknown set {name!r}")
    window = next((w for w in scenes.layouts[name].windows if w.id == action.get("layer")), None)
    require(window is not None, f"Unknown layer in {name}")
    return window


def validate_action(action, scenes):
    require(isinstance(action, dict), "Expected an action")
    if "sound" in action or "stop_sound" in action:
        validate_sound(action)
        return
    if "overlay_source" in action or "overlay_text" in action:
        validate_overlay(action)
        return
    if len(action) == 1:
        key, value = next(iter(action.items()))
        if key in ("select_set", "overlay"):
            require(isinstance(value, str) and value in scenes.layouts, f"Unknown set {value!r}")
            return
        if key == "brightness":
            require(type(value) is int and 0 <= value <= 100, "Expected brightness 0–100")
            return
    require(action.keys() <= {"set", "layer", "visible", "content", "content_source", "settings"}
            and action.keys() & {"visible", "content", "content_source", "settings"}, "Invalid layer action")
    w = target(action, scenes)
    require(isinstance(action.get("visible", True), bool), "Visibility must be boolean")
    if "content_source" in action:
        require(w.module == "ticker" and isinstance(action["content_source"], str)
                and action["content_source"].strip() and "content" not in action, "Expected ticker source key")
    if "content" in action:
        require(w.module == "ticker" and isinstance(action["content"], str), "Expected ticker text")
    if "settings" in action:
        patch = action["settings"]
        require(isinstance(patch, dict) and patch and w.module in MODULES, "Expected layer settings")
        for key, value in patch.items():
            require(key in MODULES[w.module].fields and scalar(value)
                    and key not in ("lux_file", "font", "font_preset", "image", "playback"),
                    f"Unsupported setting {key}")
        settings_for(w.module, {**w.settings, **patch})


def validate(rules, scenes):
    require(isinstance(rules, list) and len(rules) <= 128, "Expected up to 128 rules")
    names = set()
    for i, rule in enumerate(rules, 1):
        try:
            require(isinstance(rule, dict) and rule.keys() <= {
                "name", "group", "order", "queue", "enabled", "priority", "while", "when", "if", "duration", "actions"
            }, "Invalid rule fields")
            name = rule.get("name")
            require(valid_name(name) and name not in names, "Choose a unique rule name")
            names.add(name)
            require("group" not in rule or valid_name(rule["group"]), "Choose a group name of up to 64 characters")
            require(type(rule.get("order", 0)) is int and 0 <= rule.get("order", 0) < 128, "Invalid display order")
            priority = rule.get("priority", 50)
            require(type(priority) is int and 0 <= priority <= 100, "Priority must be 0–100")
            require(type(rule.get("enabled", True)) is bool, "Invalid enabled flag")
            event = "when" in rule
            require(event != ("while" in rule), "Provide either when or while")
            validate_condition(rule["when" if event else "while"], event)
            if "if" in rule:
                validate_condition(rule["if"])
            duration = rule.get("duration")
            require((event and type(duration) is int and 1 <= duration <= 86400)
                    or (not event and "duration" not in rule), "Events need duration in seconds (1–86400)")
            actions = rule.get("actions")
            require(isinstance(actions, list) and 1 <= len(actions) <= 16, "Expected 1–16 actions")
            for action in actions:
                validate_action(action, scenes)
            require(type(rule.get("queue", False)) is bool and (not rule.get("queue") or
                    event and all("overlay_source" in a or "overlay_text" in a or "sound" in a for a in actions)),
                    "Only events with overlays or sounds can be queued")
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"Rule {i} — {exc}") from exc


def matches_day(c, day):
    if "weekdays" in c and WEEK[day.weekday()] not in c["weekdays"]:
        return False
    if "from" not in c:
        return True
    first = c["from"]
    last = c.get("to", first)
    current = day.isoformat()[-len(first):]
    if first > last:
        return current >= first or current <= last
    return first <= current <= last


def matches(c, now, states):
    """Unknown input stays unknown under negation and cannot activate a rule."""
    if "state" in c:
        if c.get("op") == "available":
            return states.get(c["state"]) is not None
        actual, expected = states.get(c["state"]), c["value"]
        if actual is None:
            return None
        if type(actual) != type(expected) and not (type(actual) in (float, int)
                                                  and type(expected) in (float, int)):
            return None
        return COMPARE[c.get("op", "eq")](actual, expected)
    if "sun" in c:
        return sun_matches(c["sun"], now)
    if "calendar" in c:
        spec = c["calendar"]
        day = now.date()
        if "start" in spec:
            start, end = clock(spec["start"]), clock(spec["end"])
            if start > end and now.time() < end:
                day -= timedelta(days=1)
            elif not (start <= now.time() and (start > end or now.time() < end)):
                return False
        return matches_day(spec, day)
    if "not" in c:
        result = matches(c["not"], now, states)
        return None if result is None else not result
    key, children = next(iter(c.items()))
    results = [matches(child, now, states) for child in children]
    decisive = key == "any"
    if decisive in results:
        return decisive
    return None if None in results else not decisive


@dataclass(frozen=True)
class Reading:
    value: object
    updated: float
    expires: float = math.inf


@dataclass
class Result:
    scene: str
    layout: Layout
    status: dict
    sounds: tuple = ()


def compose(scenes, scene, actions, owners):
    """Build a transient layout. Only copy windows touched by an action."""
    layers = {w.id: w for w in scenes.layouts[scene].windows}
    overlays = {}
    readings = {}
    for owner, action in actions:
        if "brightness" in action:
            owners["Brightness"] = owner
            w = active_display(Layout(list(layers.values())))
            if w is None:
                key = "@brightness"
                while key in layers:
                    key += "_"
                w = Window(key, "display", 0, 0, SIZE, SIZE)
            layers[w.id] = replace(w, settings=dict(w.settings, mode="manual", brightness=action["brightness"]))
        elif action.get("set") == scene:
            w = layers[action["layer"]]
            for key in ("visible", "content"):
                if key in action:
                    owners[f"{w.id} · {key}"] = owner
            for key in action.get("settings", {}):
                label = "Brightness" if w.module == "display" and key == "brightness" else f"{w.id} · {key}"
                owners[label] = owner
            layers[w.id] = replace(w, visible=action.get("visible", w.visible),
                                   content=action.get("content", w.content),
                                   settings={**w.settings, **action.get("settings", {})})
        elif "overlay_source" in action or "overlay_text" in action:
            box = tuple(geometry(action))
            position = action.get("position", "bottom") if "box" not in action else str(box)
            owners[f"Live overlay · {position}"] = owner
            readings.pop(box, None)
            readings[box] = action
        elif "overlay" in action:
            name = action["overlay"]
            owners[f"Overlay · {name}"] = owner
            overlays.pop(name, None)
            overlays[name] = scenes.layouts[name]
    for name, layout in overlays.items():
        for w in layout.windows:
            if w.visible and w.module != "display":
                key = f"@overlay:{len(name)}:{name}:{w.id}"
                while key in layers:
                    key += "_"
                layers[key] = replace(w, id=key)
    for box, action in readings.items():
        key = f"@reading:{box}"
        while key in layers:
            key += "_"
        layers[key] = overlay_window(key, action, action["content"])
    return Layout(list(layers.values()), scenes.layouts[scene].output)


class Engine:
    """The receiver serializes updates and evaluation under its layout lock."""

    def __init__(self, rules):
        self.rules = rules
        self.ordered = sorted((r for r in rules if r.get("enabled", True)),
                              key=lambda r: r.get("priority", 50))
        self.readings = {}
        self.previous = {}
        self.messages = set()
        self.changed = set()
        self.until = {}
        self.tests = {}
        self.draft = None
        self.starts = {}
        self.queued_rules = [rule for rule in reversed(self.ordered) if rule.get("queue")]
        self.waiting = {}
        self.trends = {action["overlay_source"]: () for rule in self.ordered for action in rule["actions"]
                       if action.get("meter", {}).get("kind") == "Trend"}
        self.visible = {}
        self.exiting = {}
        self.seen = {}
        self.cached = None

    def reconfigure(self, rules):
        """Keep running timers and edge detection for unchanged rules."""
        updated = Engine(rules)
        updated.readings = self.readings.copy()
        for key in updated.trends:
            updated.trends[key] = self.trends.get(key, ())

        def behavior(rule):
            return {k: v for k, v in rule.items() if k not in ("group", "order")}

        old = {r["name"]: behavior(r) for r in self.ordered}
        for rule in updated.ordered:
            name = rule["name"]
            if old.get(name) == behavior(rule):
                for source, dest in ((self.previous, updated.previous), (self.until, updated.until),
                                     (self.seen, updated.seen), (self.starts, updated.starts)):
                    if name in source:
                        dest[name] = source[name]
        unchanged = {r["name"] for r in updated.queued_rules if old.get(r["name"]) == behavior(r)}
        updated.waiting = {k: v for k, v in self.waiting.items() if k in unchanged}
        return updated

    def prime(self, now, tick):
        """Set a simulation baseline without consuming scheduled events."""
        values = self.values(tick)
        for rule in self.ordered:
            if "state" in rule.get("when", {}) and rule["when"].get("op") != "changed":
                self.previous[rule["name"]] = matches(rule["when"], now, values)

    def update(self, source, value, tick, ttl=None, *, snapshot=False, message=False):
        require(isinstance(source, str) and source and (value is None or scalar(value)), "Invalid reading")
        if message and not snapshot:
            self.messages.add(source)
        if source in self.trends:
            sample = number(value)
            if sample is not None:
                self.trends[source] = (*self.trends[source][-31:], sample)
        previous = self.readings.get(source)
        # Compare scalar readings before replacement. JSON booleans are distinct from numbers.
        if (not snapshot and previous and previous.expires > tick
                and previous.value is not None and value is not None
                and (previous.value != value or isinstance(previous.value, bool) != isinstance(value, bool))):
            self.changed.add(source)
        else:
            self.changed.discard(source)
        self.readings[source] = Reading(value, tick, math.inf if ttl is None else tick + ttl)
        if snapshot or (previous and previous.expires <= tick):
            for rule in self.ordered:
                if rule.get("when", {}).get("state") == source:
                    self.previous.pop(rule["name"], None)

    def values(self, tick):
        return {key: item.value for key, item in self.readings.items() if tick < item.expires}

    def event(self, rule, now, tick, states):
        trigger, name, duration = rule["when"], rule["name"], rule["duration"]
        delay = 0
        if trigger.get("op") == "changed":
            fire = trigger["state"] in self.changed
        elif "state" in trigger:
            current = matches(trigger, now, states)
            if trigger.get("message"):
                fire = current is True and trigger["state"] in self.messages
            else:
                fire = current is True and self.previous.get(name) is False
            self.previous[name] = current
        elif "sun" in trigger:
            instant = latest_sun_event(trigger["sun"], now)
            fire = False
            if instant is not None and (name not in self.seen or self.seen[name] < instant):
                self.seen[name] = instant
                delay = now.timestamp() - instant
                fire = delay < duration
        else:
            c = trigger["calendar"]
            at = clock(c["at"])
            day = now.date()
            if now.time() < at:
                day -= timedelta(days=1)
            fire = False
            if (name not in self.seen or self.seen[name] < day) and matches_day(c, day):
                # Local civil time follows the receiver timezone, including DST.
                scheduled = datetime.combine(day, at)
                stamp = scheduled.timestamp()
                delay = now.timestamp() - stamp
                if delay >= 0 and datetime.fromtimestamp(stamp) == scheduled:
                    self.seen[name] = day
                    fire = delay < duration
        if fire and ("if" not in rule or matches(rule["if"], now, states)):
            if rule.get("queue") and self.until.get(name, tick) <= tick:
                # One pending notification per rule. Retriggers refresh its duration.
                self.waiting[name] = duration - delay
            else:
                self.until[name] = tick + duration - delay
        return max(0, self.until.get(name, tick) - tick)

    def advance_queue(self, now, tick, states):
        playing = False
        for rule in self.queued_rules:
            if self.event(rule, now, tick, states) > 0:
                playing = True
        if not playing and self.waiting:
            name = next(iter(self.waiting))
            self.until[name] = tick + self.waiting.pop(name)

    def finish_transitions(self, actions, now, tick, bindings):
        """Keep only the last visible state overlay for each unoccupied box."""
        current = {}
        for name, action in actions:
            if "overlay_text" in action or "overlay_source" in action:
                current[tuple(geometry(action))] = (name, action)
        for box, (name, action) in self.visible.items():
            if box not in current and action.get("transition", "None") != "None" and action.get("_end") is None:
                self.exiting[box] = (tick + .35, name, dict(action, _end=now.timestamp() + .35))
        self.visible = current
        for box, (expires, name, action) in list(self.exiting.items()):
            if tick >= expires or box in current:
                del self.exiting[box]
            else:
                actions.append((name, action))
                bindings.append((box, expires))

    def test_rule(self, name, tick):
        require(any(rule["name"] == name for rule in self.ordered), "Choose a saved, enabled rule")
        self.tests[name] = tick + 5

    def test_draft(self, rule, tick):
        self.draft = rule, tick + 5
        self.cached = None
        self.starts.pop(rule["name"], None)

    def resolve(self, scenes, now, tick, manual=None, fallback=None):
        states = self.values(tick)
        selected = fallback or scenes.active
        active, actions, bindings, sounds = [], [], [], []
        owners = {}
        if self.draft and tick >= self.draft[1]:
            self.draft = None
            self.cached = None
        draft = self.draft[0] if self.draft else None
        ordered = self.ordered if not draft else [*self.ordered, draft]
        starts = {}
        if self.queued_rules:
            self.advance_queue(now, tick, states)
        for rule in ordered:
            name = rule["name"]
            test = self.tests.get(name, tick) - tick
            remaining = None
            if rule is draft:
                test = self.draft[1] - tick
            elif "when" in rule:
                remaining = (self.until.get(name, tick) - tick if rule.get("queue")
                             else self.event(rule, now, tick, states))
                applies = remaining > 0
            else:
                applies = matches(rule["while"], now, states) and (
                    "if" not in rule or matches(rule["if"], now, states))
            if draft and name == draft["name"] and rule is not draft:
                continue
            if test > 0:
                remaining = test
                active.append({"name": name, "remaining": test, "test": True})
            elif applies:
                active.append({"name": name, "remaining": remaining})
            else:
                continue
            starts[name] = self.starts.get(name, now.timestamp())
            for index, action in enumerate(rule["actions"]):
                if "sound" in action or "stop_sound" in action:
                    sounds.append(((name, index), action))
                elif "select_set" in action:
                    selected = action["select_set"]
                    owners["Set"] = rule["name"]
                else:
                    if "overlay_source" in action or "overlay_text" in action or "content_source" in action:
                        source = action.get("overlay_source", action.get("content_source"))
                        age = action.get("max_age", 0)

                        def reading(key):
                            if age and key in self.readings and tick - self.readings[key].updated >= age:
                                return None
                            return states.get(key)

                        samples = [reading(key) for key in action.get("sources", [])]
                        action, text = bind_overlay(action, reading(source), now, samples,
                                                    self.trends.get(source, ()))
                        bindings.append((action.get("_level"), action.get("_trend"),
                                         action.get("appearance", {}).get("color")))
                        if action.get("transition", "None") != "None" or action.get("animation", "None") != "None":
                            end = now.timestamp() + remaining if remaining else None
                            action = dict(action, _start=starts[name], _end=end)
                            bindings.append((starts[name], round(end, 1) if end else None))
                        bindings.append(text)
                        if not text:
                            continue
                        action = {**action, "content": text}
                        if "content_source" in action:
                            action["settings"] = {**action.get("settings", {}), "style": "Custom text"}
                    actions.append((rule["name"], action))
        self.finish_transitions(actions, now, tick, bindings)
        self.starts = starts
        self.messages.clear()
        self.changed.clear()
        scene = manual or selected
        key = (scene, tuple(a["name"] for a in active), bindings)
        if self.cached is None or self.cached[0] is not scenes or self.cached[1] != key:
            layout = compose(scenes, scene, actions, owners) if actions else scenes.layouts[scene]
            self.cached = scenes, key, layout, owners
        return Result(scene, self.cached[2], {"automatic_set": selected, "active": active,
                                              "sources": self.cached[3], "queued": list(self.waiting)}, tuple(sounds))
