"""Optional WebSocket transport for local renderers on a trusted LAN."""

import hashlib
import json
import os
import time
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import asdict
from functools import lru_cache
from threading import Lock, Thread

from .displays import LOCAL, combined
from .layout import DragLayout
from .modules.display import brightness_level
from .layout_sets import valid_name
from .modules.art import artwork_source
from .modules.gallery import PHOTOS, SINGLE, gallery_slide
from .settings import settings_for
from .sync import MAX_ASSET, assets
from .touch import targets
from .typography import custom_font
from .weather import coordinates


@lru_cache(maxsize=256)
def file_hash(path, stamp):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


class AssetStore:
    """Only serve files referenced by exported scenes. Never accept a path from a peer."""

    def __init__(self):
        self.paths = OrderedDict()
        self.lock = Lock()

    def register(self, path):
        stat = path.stat()
        if stat.st_size > MAX_ASSET:
            raise ValueError("Asset too large")
        token = file_hash(path, (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
        with self.lock:
            self.paths[token] = path
            self.paths.move_to_end(token)
            if len(self.paths) > 1024:
                self.paths.popitem(last=False)
        return token

    def read(self, token):
        with self.lock:
            path = self.paths.get(token)
        if path is None or self.register(path) != token:
            raise FileNotFoundError
        return path.read_bytes()


def export_window(window, directory, store, size, now):
    item = asdict(window)
    # Touch actions, including MQTT payloads, stay on the receiver.
    item.pop("events")
    settings = item["settings"]
    settings.pop("lux_file", None)
    if not custom_font(settings):
        settings.pop("font", None)
    if window.module == "gallery":
        # Resolve one slide, avoiding a multi-gigabyte catalog install on each client.
        config = settings_for("gallery", settings)
        slide = gallery_slide(config, int(now.timestamp() // config["interval"]))
        if isinstance(slide, int):
            slide = directory / config["photos"][slide]
        elif slide and config["mode"] == "auto":
            dimensions = window.width * size[0], window.height * size[1]
            slide, settings["mode"] = artwork_source(slide, dimensions, config["mode"])
        settings.update(playback=SINGLE, collections=[PHOTOS], photos=[str(slide)] if slide else [],
                        image="photo:0" if slide else "")
    for owner, key in assets(item):
        owner[key] = "assets/" + store.register(directory / owner[key])
    return item


class NativeServer:
    def __init__(self, receiver, room):
        self.receiver = receiver
        self.room = room
        self.assets = AssetStore()
        self.frame = None

    def messages(self, size, record, modern, feedback=None):
        layout, scene, revision, directory, now, elapsed, weather, forecast, brightness = self.frame
        drag = None
        if isinstance(layout, DragLayout):
            drag, layout = layout.geometry, layout.base
        windows, effects, locations, values = [], {}, set(), {}
        device = record["settings"]
        follow = record["follow"] and not self.room
        if int(device.get("rotation", 0)) % 180 and modern:
            size = size[::-1]
        if not follow:
            brightness = 100
            if not modern:
                # A legacy renderer cannot sample a sensor on the client.
                settings = settings_for("display", combined(layout.output, device))
                if settings["mode"] == "lux":
                    settings["mode"] = "solar"
                brightness, _ = brightness_level(settings, now, directory)
                brightness = round(brightness, 1)
        for w in layout.windows:
            if not w.visible or w.module == "display":
                continue
            item = export_window(w, directory, self.assets, size, now)
            if hasattr(w, "effects"):
                effects[w.id] = w.effects
            if w.module in ("weather", "forecast"):
                locations.add(coordinates(settings_for(w.module, w.settings)["location"]))
            if w.module in ("alarm", "button"):
                values[w.id] = item.pop("content")
            windows.append(item)
        config = dict(type="CONFIG", scene=scene, revision=revision, windows=windows,
                      double_taps=[box for box, _ in targets(layout, "double")],
                      http=self.receiver.server_port, room=bool(self.room))
        state = dict(type="STATE", power=record["power"], brightness=brightness, feedback=feedback, values=values,
                     effects=effects, weather=[[p, weather.get(p), forecast.get(p)] for p in sorted(locations)])
        if modern:
            config.update(device=device, output=layout.output, follow=record["follow"])
        if self.room and getattr(layout, "override", None) is not None:
            state["override"] = layout.override
        if drag and any(w["id"] == drag["id"] for w in windows):
            state["drag"] = drag
        if self.room:
            with self.receiver.layout_lock:
                audio = self.receiver.sounds
                alarms = self.receiver.alarms
                items = [dict(a, light="") for a in alarms.items]
                files = {a["sound"]: audio.uploads[a["sound"]] for a in items if a["sound"] in audio.uploads}
                config.update(alarms=items, audio=dict(audio.config, device="auto"))
                state["alarm_state"] = {k: v.copy() for k, v in alarms.state.items()}
            config["sounds"] = {key: [name, self.assets.register(audio.folder / (key + ".wav"))]
                                for key, name in files.items()}
        return config, state, dict(type="HEARTBEAT", elapsed=elapsed, timestamp=now.timestamp())

    def report(self, name, source, scene, event):
        level, lux = event.get("brightness"), event.get("lux")
        target = event.get("target")
        mode = event.get("brightness_source", "client")
        if (type(level) not in (float, int) or not 0 <= level <= 100
                or target is not None and (type(target) not in (float, int) or not 0 <= target <= 100)
                or lux is not None and (type(lux) not in (float, int) or not 0 <= lux <= 1_000_000)
                or mode not in ("manual", "solar", "lux", "matrix", "automation", "off", "client")):
            return
        displays = self.receiver.displays
        if not displays.read()[name]["power"]:
            level = target = 0
            mode = "off"
        displays.report(name, source, scene, level, lux, self.receiver.server_port,
                        target=target, brightness_source=mode, system=event.get("system"))

    def handle(self, ws):
        from websockets.exceptions import ConnectionClosed
        try:
            hello = json.loads(ws.recv(timeout=5))
            if (not isinstance(hello, dict) or hello.get("type") != "HELLO" or hello.get("version") != 1
                    or not valid_name(hello.get("id")) or hello["id"] == LOCAL or self.room and hello["id"] != self.room
                    or any(type(hello.get(k)) is not int or not 128 <= hello[k] <= 2048 for k in ("width", "height"))):
                ws.close(1008, "Invalid client or dimensions")
                return
            size = hello["width"], hello["height"]
            name = hello["id"]
            modern = hello.get("device") is True
            displays = self.receiver.displays
            source = "Room" if self.room else "Mirror"
            switching = hello.get("switch") is True
            displays.update(name, size=size, connected=source if switching else None)
            next_report = 0
            previous = last_state = None
            heartbeat = 0
            print(f"Native display connected: {hello['id']} {size}", flush=True)
            while not self.receiver.closing.is_set():
                if self.frame:
                    records = displays.read()
                    record = records[name]
                    if switching and record.get("source") != source:
                        port = displays.sources(records, name).get(record.get("source"))
                        if port:
                            ws.send(json.dumps(dict(type="SOURCE", port=port)))
                            return
                    config, state, clock = self.messages(size, record, modern, self.receiver.feedback_for(name))
                    if not modern and time.monotonic() >= next_report:
                        level = state["brightness"] if state["power"] else 0
                        displays.report(name, source, config["scene"], level, None, self.receiver.server_port,
                                        modern=False, brightness_source="estimated")
                        next_report = time.monotonic() + 1
                    if config != previous:
                        ws.send(json.dumps(config))
                        previous, last_state, heartbeat = config, None, 0
                    if time.monotonic() >= heartbeat:
                        ws.send(json.dumps(clock))
                        heartbeat = time.monotonic() + 10
                    if state != last_state:
                        ws.send(json.dumps(state, default=str))
                        last_state = state
                # Notice the first drag promptly without exporting idle scenes at 20 Hz.
                event = None
                for _ in range(5):
                    try:
                        event = ws.recv(timeout=.05)
                        break
                    except TimeoutError:
                        if (last_state and "drag" in last_state) or (self.frame and isinstance(self.frame[0], DragLayout)):
                            break
                if event is None:
                    continue
                try:
                    event = json.loads(event)
                    if isinstance(event, dict) and event.get("type") == "DISPLAY":
                        if modern and previous and time.monotonic() >= next_report:
                            self.report(name, source, previous["scene"], event)
                            next_report = time.monotonic() + .25
                        continue
                    if not isinstance(event, dict) or event.get("type") != "EVENT":
                        raise ValueError("Expected an event")
                    action = event.get("action")
                    if action not in ("touch", "snooze", "stop") or not isinstance(event.get("data"), dict):
                        raise ValueError("Invalid event")
                    with self.receiver.layout_lock:
                        accepted = self.receiver.interact(action, event["data"], device=name,
                                                         level=(displays.status(name) or {}).get("brightness"))
                    ws.send(json.dumps(dict(type="RESULT", accepted=accepted)))
                except (ValueError, KeyError) as exc:
                    ws.send(json.dumps(dict(type="RESULT", accepted=False, error=str(exc))))
        except (ConnectionClosed, TimeoutError):
            return
        except (ValueError, OSError) as exc:
            print(f"Native display: {exc}", flush=True)
            ws.close(1011, "Cannot synchronize scene")


@contextmanager
def native_service(receiver, bind):
    port = os.environ.get("LEDI_WS_PORT")
    if not port:
        yield
        return
    from websockets.sync.server import serve
    room = os.environ.get("LEDI_ROOM_ID")
    if room and not valid_name(room):
        raise ValueError("Invalid LEDI_ROOM_ID")
    receiver.native = NativeServer(receiver, room)
    if room:
        receiver.alarms.local_audio = False
    with serve(receiver.native.handle, bind, int(port), origins=[None], max_size=8192,
               compression=None, close_timeout=2) as server:
        receiver.displays.update(receiver.displays.local, ws_port=server.socket.getsockname()[1],
                                 http_port=receiver.server_port)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(f"Native displays: ws://{bind}:{port}", flush=True)
        try:
            yield
        finally:
            receiver.closing.set()
            server.shutdown()
            thread.join(timeout=3)
