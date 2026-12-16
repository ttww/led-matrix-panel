"""Current conditions from Open-Meteo, cached per location."""

import json
import math
import time
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import urlopen

FORECAST_DAYS = 6


def coordinates(text):
    lat, lon = map(float, text.split(","))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Expected latitude, longitude")
    return lat, lon


def fetch(location, daily=False):
    lat, lon = location
    params = dict(latitude=lat, longitude=lon)
    if daily:
        params.update(daily="weather_code,temperature_2m_min,temperature_2m_max",
                      forecast_days=FORECAST_DAYS, timezone="auto")
    else:
        params.update(current="temperature_2m,weather_code")
    query = urlencode(params)
    try:
        with urlopen("https://api.open-meteo.com/v1/forecast?" + query, timeout=5) as response:
            data = json.load(response)
        if daily:
            days = data["daily"]
            result = []
            daily_values = zip(days["time"], days["temperature_2m_min"],
                               days["temperature_2m_max"], days["weather_code"])
            for day, minimum, maximum, code in daily_values:
                try:
                    low, high = float(minimum), float(maximum)
                    if not all(map(math.isfinite, (low, high))):
                        break
                    result.append((date.fromisoformat(day), low, high, int(code)))
                except (TypeError, ValueError, OverflowError):
                    break
            return result or None
        current = data["current"]
        temperature = float(current["temperature_2m"])
        code = int(current["weather_code"])
        if math.isfinite(temperature):
            return temperature, code
    except (OSError, HTTPException, ValueError, TypeError, IndexError, KeyError, OverflowError):
        pass
    return None


@dataclass
class Entry:
    reading: object = None
    retry_at: float = 0


class WeatherCache:
    def __init__(self, daily=False):
        self.daily = daily
        self.entries = {}
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.location = None

    def get(self, location):
        now = time.monotonic()
        if self.pending and self.pending.done():
            value = self.pending.result()
            previous = self.entries[self.location]
            previous.reading = value if value is not None else previous.reading
            previous.retry_at = now + (900 if value is not None else 60)
            self.pending = None
        if location not in self.entries:
            # Wait briefly for coordinate edits to settle before fetching.
            self.entries[location] = Entry(retry_at=now + 0.8)
        entry = self.entries[location]
        if now >= entry.retry_at and self.pending is None:
            self.location = location
            self.pending = self.pool.submit(fetch, location, self.daily)
        return entry.reading

    def snapshot(self):
        return {key: entry.reading for key, entry in self.entries.items()}

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
