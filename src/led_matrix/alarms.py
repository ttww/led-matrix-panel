"""Receiver-local alarms. A set change or browser restart never resets the schedule."""

import json
import re
import time
from datetime import date, datetime, timedelta
from uuid import uuid4

from .layout import write_layout
from .layout_sets import valid_name
from .touch import valid_target

OWNER = ("alarm",)
LIMIT = 30 * 60


def validate_alarms(alarms, library):
    if not isinstance(alarms, list) or len(alarms) > 32:
        raise ValueError("Expected up to 32 alarms")
    seen = set()
    for a in alarms:
        if not isinstance(a, dict) or a.keys() != {
            "id", "enabled", "name", "time", "days", "date", "sound", "volume", "snooze", "fade", "sunrise", "light"
        }:
            raise ValueError("Invalid alarm fields")
        if (not valid_name(a["id"]) or a["id"] in seen or not valid_name(a["name"])
                or type(a["enabled"]) is not bool or not isinstance(a["time"], str)
                or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", a["time"])):
            raise ValueError("Choose a name, unique ID and time for each alarm")
        seen.add(a["id"])
        days = a["days"]
        if (not isinstance(days, list) or any(type(d) is not int or not 0 <= d <= 6 for d in days)
                or len(set(days)) != len(days) or not isinstance(a["date"], str)
                or bool(a["date"]) == bool(days)):
            raise ValueError("Choose weekdays or a single date")
        if a["date"] and date.fromisoformat(a["date"]).isoformat() != a["date"]:
            raise ValueError("Choose a date in YYYY-MM-DD format")
        if not isinstance(a["sound"], str) or a["sound"] not in library:
            raise ValueError("Select an available alarm sound")
        if a["light"] != "" and not valid_target("ha", a["light"]):
            raise ValueError("Invalid wake-up light")
        for key, low, high in (("volume", 1, 100), ("snooze", 1, 60), ("fade", 0, 300), ("sunrise", 0, 60)):
            if type(a[key]) is not int or not low <= a[key] <= high:
                raise ValueError(f"{key} must be between {low} and {high}")


def next_time(alarm, today, last):
    if alarm["date"]:
        days = [date.fromisoformat(alarm["date"])]
    else:
        days = (today + timedelta(days=i) for i in range(8))
    for day in days:
        if day < today or day.isoformat() <= last or (not alarm["date"] and day.weekday() not in alarm["days"]):
            continue
        local = datetime.fromisoformat(day.isoformat() + "T" + alarm["time"])
        stamp = local.timestamp()
        # A non-existent local time during a spring DST change is skipped.
        if datetime.fromtimestamp(stamp) == local:
            yield stamp


class Alarms:
    def __init__(self, directory, sounds):
        self.path = directory / "alarms.json"
        self.sounds = sounds
        self.local_audio = True
        self.items, self.state = [], {}
        self.etag = f'"{uuid4().hex}"'
        self.error = ""
        self.ringing = self.upcoming = self.checked = None
        self.sunrise = 0
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                validate_alarms(data["alarms"], sounds.library())
                state = data["state"]
                if not isinstance(state, dict) or any(
                    not isinstance(s, dict) or not isinstance(s.get("last", ""), str)
                    or any(type(s.get(k, 0)) not in (int, float) or not 0 <= s.get(k, 0) < 253402300800
                           for k in ("ring", "snooze")) for s in state.values()
                ):
                    raise ValueError("Invalid alarm state")
                self.items, self.state = data["alarms"], state
            except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                self.error = f"Check alarms.json ({exc})"

    def save(self, items):
        validate_alarms(items, self.sounds.library())
        old = {a["id"]: a for a in self.items}
        state = {a["id"]: self.state[a["id"]] for a in items
                 if a == old.get(a["id"]) and a["id"] in self.state}
        # Switching off cancels a snooze but must not replay today's alarm on re-enable.
        for a in items:
            key = a["id"]
            if old.get(key) == dict(a, enabled=not a["enabled"]) and "last" in self.state.get(key, {}):
                state[key] = {"last": self.state[key]["last"]}
        write_layout(self.path, {"alarms": items, "state": state})
        self.items, self.state = items, state
        self.etag = f'"{uuid4().hex}"'
        self.error, self.checked = "", None

    def toggle(self, target):
        for i, alarm in enumerate(self.items):
            if alarm["id"] == target:
                items = self.items.copy()
                items[i] = dict(alarm, enabled=not alarm["enabled"])
                self.save(items)
                return items[i]
        raise ValueError("Unknown alarm on this display")

    def persist(self):
        try:
            write_layout(self.path, {"alarms": self.items, "state": self.state})
        except OSError as exc:
            self.error = f"Cannot persist alarm state ({exc})"

    def update(self, now, links):
        stamp = now.timestamp()
        if self.checked == int(stamp):
            return
        self.checked = int(stamp)
        active, upcoming = [], []
        changed = False
        for a in self.items:
            if not a["enabled"]:
                continue
            s = self.state.setdefault(a["id"], {})
            if "ring" in s and stamp - s["ring"] >= LIMIT:
                del s["ring"]
                changed = True
            if "snooze" in s and stamp >= s["snooze"]:
                due = s.pop("snooze")
                if stamp - due < LIMIT:
                    s["ring"] = due
                changed = True
            for due in next_time(a, now.date(), s.get("last", "")):
                if due > stamp:
                    upcoming.append((due, a))
                    break
                if stamp - due < 60:
                    s.update(last=now.date().isoformat(), ring=due)
                    changed = True
                    if a["light"]:
                        try:
                            if "ha" not in links:
                                raise ValueError("Connection unavailable")
                            links["ha"].submit({"action": "ha.turn_on", "target": a["light"]})
                        except ValueError as exc:
                            self.error = f"Wake-up light ({exc})"
            if "snooze" in s:
                upcoming.append((s["snooze"], a))
            if "ring" in s:
                active.append((s["ring"], a))
        if changed:
            self.persist()
        ringing = min(active, default=None, key=lambda pair: pair[0])
        if ringing != self.ringing:
            self.ringing = ringing
            self.sounds.stop(OWNER)
            if ringing and self.local_audio:
                _, a = ringing
                with self.sounds.cv:
                    self.sounds.enqueue(OWNER, {"sound": a["sound"], "volume": a["volume"],
                                              "mode": "loop", "priority": 110, "respect_quiet": False,
                                              "fade": a["fade"]}, time.monotonic())
        self.upcoming = min(upcoming, default=None, key=lambda pair: pair[0])
        self.sunrise = 0
        if self.upcoming:
            due, a = self.upcoming
            if a["sunrise"] and "snooze" not in self.state[a["id"]]:
                self.sunrise = max(0, 1 - (due - stamp) / (60 * a["sunrise"]))

    def command(self, action, now, links):
        self.update(now, links)
        if action == "skip" and self.upcoming and not self.ringing:
            due, a = self.upcoming
            s = self.state[a["id"]]
            if "snooze" in s:
                del s["snooze"]
            else:
                s["last"] = datetime.fromtimestamp(due).date().isoformat()
        elif action in ("stop", "snooze") and self.ringing:
            _, a = self.ringing
            s = self.state[a["id"]]
            del s["ring"]
            if action == "snooze":
                s["snooze"] = now.timestamp() + a["snooze"] * 60
        else:
            raise ValueError("No matching alarm")
        self.persist()
        self.checked = None
        self.update(now, links)

    def status(self):
        result = {"ring": None, "next": "", "sunrise": self.sunrise, "error": self.error}
        if self.upcoming:
            result["next"] = datetime.fromtimestamp(self.upcoming[0]).strftime("%a %H:%M")
        if self.ringing:
            due, a = self.ringing
            result["ring"] = {"name": a["name"], "time": datetime.fromtimestamp(due).strftime("%H:%M"),
                              "snooze": a["snooze"], "id": f'{a["id"]}/{due}'}
        return result
