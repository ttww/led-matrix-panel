"""Find sunrise and sunset in receiver-local civil days."""

from datetime import datetime, time, timedelta, timezone
from functools import lru_cache

from .modules.display import solar_elevation
from .weather import coordinates


def validate_sun(spec, event):
    options = ("sunrise", "sunset") if event else ("day", "night")
    if (not isinstance(spec, dict) or spec.keys() - {"phase", "location", "offset"}
            or spec.get("phase") not in options or not isinstance(spec.get("location"), str)
            or type(spec.get("offset", 0)) is not int or abs(spec.get("offset", 0)) > 720):
        raise ValueError("Choose a solar phase, coordinates and an offset of up to 720 minutes")
    coordinates(spec["location"])


@lru_cache(maxsize=256)
def crossings(day, location):
    start = int(datetime.combine(day, time()).timestamp())
    end = int(datetime.combine(day + timedelta(days=1), time()).timestamp())

    def above(stamp):
        return solar_elevation(datetime.fromtimestamp(stamp, timezone.utc), location) >= -0.833

    events = []
    left, before = start - 1, above(start - 1)
    while left < end - 1:
        right = min(end - 1, left + 600)
        after = above(right)
        if before != after:
            lo, hi = left, right
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if above(mid) == before:
                    lo = mid
                else:
                    hi = mid
            events.append(("sunrise" if after else "sunset", hi))
        left, before = right, after
    return tuple(events)


def latest_sun_event(spec, now):
    offset = spec.get("offset", 0) * 60
    stamp = now.timestamp() - offset
    day = datetime.fromtimestamp(stamp).date()
    for delta in range(3):
        for phase, instant in reversed(crossings(day - timedelta(days=delta), spec["location"])):
            if instant <= stamp and phase == spec["phase"]:
                return instant + offset
    return None


def sun_matches(spec, now):
    shifted = datetime.fromtimestamp(now.timestamp() - spec.get("offset", 0) * 60, timezone.utc)
    daylight = solar_elevation(shifted, spec["location"]) >= -0.833
    return daylight == (spec["phase"] == "day")
