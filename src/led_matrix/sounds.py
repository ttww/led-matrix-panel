"""Local sound library, ALSA playback and event scheduling."""

import io
import json
import math
import os
import re
import select
import shutil
import subprocess
import time
import wave
from array import array
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from threading import Condition, Event, Thread
from uuid import uuid4

from .layout import write_layout
from .layout_sets import valid_name

RATE = 44100
MAX_WAV = RATE * 2 * 30 + 44
TONES = {
    "click": ("Click", [(1350, .024)]),
    "chime": ("Door chime", [(784, .34), (659, .65)]),
    "ding": ("Notification", [(1047, .33)]),
    "confirm": ("Confirmation", [(523, .14), (784, .27)]),
    "gong": ("Gong", [(392, 1.4)]),
    "alert": ("Warning", [(880, .17), (0, .08), (880, .17), (0, .08), (880, .27)]),
    "hohohoho": ("Santa – Ho Ho Ho Ho", Path(__file__).with_name("audio") / "hohohoho.wav"),
    "test": ("Test tone", [(440, .45)]),
}
DEFAULTS = {"device": "auto", "volume": 30, "mute": False, "quiet": False,
            "from": "22:00", "to": "07:00", "quiet_volume": 10}
CARD = re.compile(r"[A-Za-z0-9_-]{1,32}:[0-9]{1,3}")
CUSTOM = re.compile(r"[a-f0-9]{32}")
MODES = ("once", "repeat", "active", "loop")


def devices(root=Path("/proc/asound")):
    """Resolve card numbers anew on every playback and use ALSA card IDs in settings."""
    result = {}
    try:
        lines = (root / "pcm").read_text().splitlines()
    except OSError:
        return result
    for line in lines:
        match = re.match(r"(\d+)-(\d+): (.*?) :.*playback", line)
        if not match:
            continue
        card, port = map(int, match.groups()[:2])
        try:
            identifier = (root / f"card{card}" / "id").read_text().strip()
        except OSError:
            continue
        key = f"{identifier}:{port}"
        if CARD.fullmatch(key):
            result[key] = f"{match[3]} · {key}"
    return result


def output(config, available):
    key = config["device"]
    if key == "auto":
        return next((k for k in available if k.startswith("Headphones:")),
                    next((k for k in available if "hdmi" not in k.lower()), None))
    return key if key in available else None


def bounded(value, low, high):
    return type(value) is int and low <= value <= high


def validate_config(config):
    if (not isinstance(config, dict) or config.keys() != DEFAULTS.keys()
            or any(type(config[k]) is not type(v) for k, v in DEFAULTS.items())
            or config["device"] != "auto" and not CARD.fullmatch(config["device"])
            or not all(bounded(config[k], 0, 100) for k in ("volume", "quiet_volume"))
            or not all(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", config[k]) for k in ("from", "to"))
            or config["quiet"] and config["from"] == config["to"]):
        raise ValueError("Check audio output, volume and quiet hours")


def validate_sound(action):
    if action == {"stop_sound": True} and action["stop_sound"] is True:
        return
    if not isinstance(action, dict) or action.keys() - {
        "sound", "mode", "volume", "count", "interval", "priority", "cooldown", "respect_quiet"
    }:
        raise ValueError("Invalid sound action")
    key = action.get("sound")
    if (not isinstance(key, str) or key not in TONES and not CUSTOM.fullmatch(key)
            or action.get("mode", "once") not in MODES
            or type(action.get("respect_quiet", True)) is not bool):
        raise ValueError("Choose a sound and playback mode")
    for k, lo, hi in (("volume", 0, 100), ("count", 1, 50), ("interval", 0, 3600),
                      ("priority", 0, 100), ("cooldown", 0, 86400)):
        if k in action and not bounded(action[k], lo, hi):
            raise ValueError(f"Sound {k} must be {lo}–{hi}")


def quiet(config, now):
    start, end = config["from"], config["to"]
    current = now.strftime("%H:%M")
    return config["quiet"] and (start <= current < end if start < end else current >= start or current < end)


def gain(config, action, now):
    volume = 0 if config["mute"] else config["volume"]
    if action.get("respect_quiet", True) and quiet(config, now):
        volume = min(volume, config["quiet_volume"])
    return volume * action.get("volume", 70) / 10000


@lru_cache(maxsize=len(TONES))
def tone(key):
    source = TONES[key][1]
    if isinstance(source, Path):
        return pcm(source.read_bytes())
    samples = array("h")
    for frequency, duration in source:
        n = round(duration * RATE)
        attack = 12 if key == "click" else 220
        for i in range(n):
            angle = math.tau * frequency * i / RATE
            envelope = min(1, i / attack, (n-i) / 440) * math.exp(-3.5 * i / n)
            samples.append(round(21000 * envelope * (math.sin(angle) + .21 * math.sin(angle * 2.01))))
    return samples.tobytes()


def pcm(data):
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            n = wav.getnframes()
            if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (RATE, 1, 2) or not 0 < n <= RATE*30:
                raise ValueError("Expected up to 30 seconds of 44.1 kHz PCM mono")
            samples = wav.readframes(n)
            if len(samples) != n * 2:
                raise ValueError("Incomplete audio file")
            return samples
    except (wave.Error, EOFError) as exc:
        raise ValueError("Invalid WAV file") from exc


@dataclass
class Job:
    owner: tuple
    action: dict
    remaining: int
    due: float
    cancelled: Event = field(default_factory=Event)

    @property
    def priority(self):
        return self.action.get("priority", 50)

    @property
    def continuous(self):
        return self.action.get("mode") in ("active", "loop")


class Sounds:
    """Only the playback worker starts processes or waits for audio hardware."""

    def __init__(self, directory):
        self.path = directory / "sounds.json"
        self.folder = directory / "sounds"
        self.config = DEFAULTS.copy()
        self.uploads = {}
        self.error = ""
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text())
                if not isinstance(data, dict):
                    raise ValueError("Invalid sound settings")
                validate_config(data.get("config"))
                uploads = data.get("uploads")
                if not isinstance(uploads, dict) or not all(CUSTOM.fullmatch(k) and valid_name(v)
                                                            for k, v in uploads.items()):
                    raise ValueError("Invalid sound library")
                self.config, self.uploads = data["config"], uploads
            except (OSError, ValueError) as exc:
                self.error = str(exc)
                self.config["mute"] = True
        self.cv = Condition()
        self.pending = []
        self.current = None
        self.worker = None
        self.closed = False
        self.active = {}
        self.cooldowns = {}
        self.completed = 0

    def library(self):
        return {**{k: v[0] for k, v in TONES.items()}, **self.uploads}

    def status(self):
        available = devices()
        with self.cv:
            return {"config": self.config, "devices": available, "output": output(self.config, available),
                    "library": self.library(), "uploads": list(self.uploads), "quiet": quiet(self.config, datetime.now()),
                    "playing": self.current.action["sound"] if self.current else None, "pending": len(self.pending),
                    "completed": self.completed, "error": self.error, "player": bool(shutil.which("aplay"))}

    def save(self, config, uploads):
        write_layout(self.path, {"config": config, "uploads": uploads})
        self.config, self.uploads = config, uploads

    def configure(self, config):
        validate_config(config)
        with self.cv:
            changed = config["device"] != self.config["device"]
            self.save(config, self.uploads)
            self.error = ""
            if config["mute"] or changed:
                self.stop()

    def upload(self, name, data):
        if not valid_name(name):
            raise ValueError("Choose a name up to 64 characters")
        pcm(data)
        with self.cv:
            if len(self.uploads) >= 64 or name in self.library().values():
                raise ValueError("Choose a unique name. The library holds 64 uploads.")
            key = uuid4().hex
            self.folder.mkdir(exist_ok=True)
            path = self.folder / (key + ".wav")
            path.write_bytes(data)
            try:
                self.save(self.config, {**self.uploads, key: name})
            except OSError:
                path.unlink(missing_ok=True)
                raise
            return key

    def edit(self, key, name, rules):
        with self.cv:
            if not isinstance(key, str) or key not in self.uploads:
                raise ValueError("Choose an uploaded sound")
            uploads = self.uploads.copy()
            del uploads[key]
            if name is None:
                if any(a.get("sound") == key for r in rules for a in r["actions"]):
                    raise ValueError("Remove this sound from saved rules first")
                if any(job and job.action["sound"] == key for job in [self.current, *self.pending]):
                    raise ValueError("Stop playback first")
            else:
                if not valid_name(name) or name in uploads.values() or name in [v[0] for v in TONES.values()]:
                    raise ValueError("Choose a unique name up to 64 characters")
                uploads[key] = name
            self.save(self.config, uploads)
            if name is None:
                (self.folder / (key + ".wav")).unlink(missing_ok=True)

    def check_rules(self, rules):
        library = self.library()
        if any(a["sound"] not in library for r in rules for a in r["actions"] if "sound" in a):
            raise ValueError("Unknown sound. Reopen Automations and select an available sound.")

    def stop(self, owner=None, continuous=False):
        with self.cv:
            def matches(job):
                return (owner is None or job.owner == owner) and (not continuous or job.continuous)
            if self.current and matches(self.current):
                self.current.cancelled.set()
            self.pending = [j for j in self.pending if not matches(j)]
            self.cv.notify_all()

    def sync(self, active, sounds, tick, testing):
        """Use event deadlines as activation IDs so repeated frames never replay a sound."""
        with self.cv:
            next_active = {key: value for key, value in self.active.items() if key[0] in testing}
            for owner, action in sounds:
                if owner[0] in testing:
                    continue
                token = (active[owner[0]], action)
                next_active[owner] = token
                if self.active.get(owner) == token:
                    continue
                if "stop_sound" in action:
                    self.stop()
                elif tick >= self.cooldowns.get(owner, 0):
                    self.enqueue(owner, action, tick)
                    self.cooldowns[owner] = tick + action.get("cooldown", 0)
            for owner in self.active.keys() - next_active.keys():
                self.stop(owner, continuous=True)
            self.active = next_active
            self.cooldowns = {k: v for k, v in self.cooldowns.items() if v > tick}

    def ir_click(self):
        # Skip stale feedback rather than interrupting alerts or queuing clicks behind them.
        with self.cv:
            now = time.monotonic()
            if self.current or any(job.due <= now for job in self.pending):
                return
            self.enqueue(("ir",), {"sound": "click", "volume": 22, "priority": 0}, now)

    def preview(self, action):
        validate_sound(action)
        with self.cv:
            if action.get("sound") not in self.library():
                raise ValueError("Choose a sound from the library")
            if not gain(self.config, action, datetime.now()):
                raise ValueError("Playback muted by the volume or quiet hours")
            self.enqueue((), dict(action, mode="once", priority=101), time.monotonic())

    def enqueue(self, owner, action, tick):
        if self.closed or not gain(self.config, action, datetime.now()):
            return
        self.stop(owner)
        count = action.get("count", 2) if action.get("mode") == "repeat" else 1
        job = Job(owner, action, count, tick)
        if len(self.pending) >= 32:
            lowest = min(self.pending, key=lambda x: x.priority)
            if lowest.priority >= job.priority:
                self.error = "Sound queue full"
                return
            self.pending.remove(lowest)
        if self.current and not self.current.cancelled.is_set() and self.current.priority < job.priority:
            self.current.cancelled.set()
            if self.current.continuous and len(self.pending) < 31:
                self.pending.append(Job(self.current.owner, self.current.action, 1, tick))
        self.pending.append(job)
        if self.worker is None:
            self.worker = Thread(target=self.run, name="audio", daemon=True)
            self.worker.start()
        self.cv.notify_all()

    def run(self):
        while True:
            with self.cv:
                if self.closed:
                    return
                now = time.monotonic()
                job = max((j for j in self.pending if j.due <= now), key=lambda j: j.priority, default=None)
                if job is None:
                    self.cv.wait(min((j.due - now for j in self.pending), default=None))
                    continue
                self.pending.remove(job)
                self.current = job
                self.error = ""
            error = ""
            try:
                self.play(job)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                error = str(exc)
            with self.cv:
                self.current = None
                if not job.cancelled.is_set():
                    self.error = error
                    if not error:
                        self.completed += 1
                    job.remaining -= 1
                    if len(self.pending) < 32 and (job.continuous or job.remaining > 0):
                        pause = 0 if job.action["mode"] == "loop" else job.action.get("interval", 1)
                        job.due = time.monotonic() + (max(3, pause) if self.error else pause)
                        self.pending.append(job)

    def play(self, job):
        config, action = self.config, job.action
        if not gain(config, action, datetime.now()):
            raise ValueError("Playback muted by the volume or quiet hours")
        card = output(config, devices())
        if not card:
            raise ValueError("Audio output unavailable. Check the selected ALSA device.")
        key = action["sound"]
        data = tone(key) if key in TONES else pcm((self.folder / (key + ".wav")).read_bytes())
        device, port = card.split(":")
        cmd = ["aplay", "-q", "-D", f"plughw:CARD={device},DEV={port}", "-t", "raw",
               "-f", "S16_LE", "-c", "1", "-r", str(RATE)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0) as proc:
            try:
                os.set_blocking(proc.stdin.fileno(), False)
                offset, chunk = 0, b""
                last = time.monotonic()
                while not job.cancelled.is_set():
                    # A high-priority repeat can become due while a loop is playing.
                    with self.cv:
                        if any(j.priority > job.priority and j.due <= time.monotonic() for j in self.pending):
                            job.cancelled.set()
                            if job.continuous and len(self.pending) < 32:
                                self.pending.append(Job(job.owner, action, 1, time.monotonic()))
                            break
                    if proc.poll() is not None:
                        raise ValueError(proc.stderr.read(512).decode(errors="replace") or "Player exited early")
                    if not chunk:
                        if offset >= len(data):
                            if action.get("mode") != "loop":
                                break
                            offset = 0
                        level = gain(self.config, action, datetime.now())
                        if not level:
                            raise ValueError("Playback muted by the volume or quiet hours")
                        if action.get("fade"):
                            progress = (time.monotonic() - job.due) / action["fade"]
                            level *= min(1, .1 + .9 * max(0, progress))
                        samples = array("h", data[offset:offset+8820])
                        chunk = array("h", (int(x * level) for x in samples)).tobytes()
                        offset += len(chunk)
                    if select.select([], [proc.stdin], [], .05)[1]:
                        sent = proc.stdin.write(chunk)
                        if sent:
                            chunk = chunk[sent:]
                            last = time.monotonic()
                    if time.monotonic() - last > 3:
                        raise ValueError("ALSA output stalled")
                proc.stdin.close()
                deadline = time.monotonic() + 3
                while proc.poll() is None and not job.cancelled.wait(.025):
                    if time.monotonic() > deadline:
                        raise ValueError("ALSA playback timed out")
                if proc.returncode and not job.cancelled.is_set():
                    raise ValueError(proc.stderr.read(512).decode(errors="replace") or "Playback failed")
            finally:
                if proc.poll() is None:
                    proc.kill()

    def close(self):
        with self.cv:
            self.closed = True
            self.stop()
        if self.worker:
            self.worker.join(timeout=3)
