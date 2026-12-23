"""Sample local system health without blocking the display render loop."""

import re
import subprocess
from contextlib import contextmanager
from pathlib import Path
from shutil import disk_usage
from threading import Event, Thread


FIELDS = {
    "temperature_c": (-273.15, 1000),
    "core_voltage_v": (0, 100),
    "cpu_percent": (0, 100),
    "ram_percent": (0, 100),
    "disk_free_gb": (0, 1_000_000_000),
    "throttle_flags": (0, 0xFFFFFFFF),
}


def client_readings(data):
    """Keep only known numeric readings. Missing or invalid fields render as dashes."""
    readings = dict.fromkeys(FIELDS)
    if isinstance(data, dict):
        for key, (low, high) in FIELDS.items():
            value = data.get(key)
            if type(value) in (int, float) and low <= value <= high:
                if key != "throttle_flags" or type(value) is int:
                    readings[key] = value
    return readings


def read_temperature():
    return round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000, 1)


def read_ram():
    fields = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        name, _, value = line.partition(":")
        if name in ("MemTotal", "MemAvailable"):
            fields[name] = int(value.split()[0])
    return round(100 * (1 - fields["MemAvailable"] / fields["MemTotal"]), 1)


def read_cpu():
    with Path("/proc/stat").open() as source:
        label, *counters = source.readline().split()
    if label != "cpu" or len(counters) < 4:
        raise ValueError("Missing aggregate CPU counters")
    # Guest time is already included in user and nice. I/O wait counts as idle.
    times = list(map(int, counters[:8]))
    return sum(times), sum(times[3:5])


def firmware_read(args, pattern, convert):
    result = subprocess.run(["vcgencmd", *args], capture_output=True, text=True,
                            timeout=0.25, check=True)
    match = re.fullmatch(pattern, result.stdout.strip())
    return convert(match[1]) if match else None


def available(read):
    try:
        return read()
    except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError, subprocess.SubprocessError):
        return None


def format_reading(value, template):
    return "—" if value is None else template.format(value)


def throttle_label(flags):
    if flags is None:
        return "—"
    if flags & 0x1:
        return "Undervoltage"
    if flags & 0xE:
        return "Limited"
    if flags & 0x10000:
        return "Low V before"
    if flags & 0xE0000:
        return "Limited before"
    return "OK"


class SystemMonitor:
    def __init__(self):
        self.snapshot = dict.fromkeys(FIELDS)
        self.previous_cpu = None

    def cpu_percent(self):
        previous, self.previous_cpu = self.previous_cpu, available(read_cpu)
        if previous is None or self.previous_cpu is None:
            return None
        total, idle = (current - last for current, last in zip(self.previous_cpu, previous))
        if total > 0 and 0 <= idle <= total:
            return round(100 * (total - idle) / total, 1)
        return None

    def sample(self):
        self.snapshot = {
            "temperature_c": available(read_temperature),
            "core_voltage_v": available(lambda: firmware_read(
                ["measure_volts", "core"], r"volt=([0-9.]+)V", float)),
            "cpu_percent": self.cpu_percent(),
            "ram_percent": available(read_ram),
            "disk_free_gb": available(lambda: round(disk_usage("/").free / 1_000_000_000, 2)),
            "throttle_flags": available(lambda: firmware_read(
                ["get_throttled"], r"throttled=(0x[0-9a-fA-F]+)", lambda value: int(value, 16))),
        }

    @contextmanager
    def watch(self):
        stop = Event()

        def run():
            while not stop.is_set():
                self.sample()
                stop.wait(2)

        worker = Thread(target=run, daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join()
