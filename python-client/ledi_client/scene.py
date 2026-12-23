"""Render transparent layers locally. Keep a single decoded tile per visible widget."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from PIL import Image, ImageDraw

from led_matrix.alarms import Alarms
from led_matrix.displays import combined
from led_matrix.inputs import draw_feedback
from led_matrix.layout import DragLayout, Layout
from led_matrix.modules.display import brightness_level, output_frame, read_lux
from led_matrix.render import display_settings, prepare_layers
from led_matrix.settings import settings_for
from led_matrix.sounds import Sounds
from led_matrix.typography import font, font_path
from .composite import Composite, Tile


_slides = ThreadPoolExecutor(max_workers=1, thread_name_prefix="native-slide")


class Scene:
    def __init__(self, directory, size):
        self.directory, self.size = directory, size
        self.physical_size = size
        self.rotation = 0
        self.light_state = {}
        self.telemetry = None
        self.states, self.tiles = {}, {}
        self.composite = Composite(size)
        self.scrolling = False
        self.regions = None
        self.slides = {}
        self.config = self.state = self.previous = None
        self.audio = Sounds(directory)
        self.alarms = Alarms(directory, self.audio)
        self.ring = None
        self.remote_alarm = None
        self.current = self.forecast = {}

    def close(self):
        for _, future in self.slides.values():
            future.cancel()
        self.audio.close()

    def apply(self, update):
        config, layout, state, self.current, self.forecast = update
        if self.config != config:
            for _, future in self.slides.values():
                future.cancel()
            self.slides.clear()
            rotation = int(config.get("device", {}).get("rotation", 0))
            resized = rotation != self.rotation
            self.rotation = rotation
            self.size = self.physical_size[::-1] if rotation % 180 else self.physical_size
            if resized or not self.config or self.config["scene"] != config["scene"]:
                self.states.clear()
                self.tiles.clear()
                self.composite = Composite(self.size)
            else:
                ids = {w.id for w in layout.windows}
                self.states = {k: v for k, v in self.states.items() if k in ids}
            if config["room"]:
                uploads = {key: pair[0] for key, pair in config["sounds"].items()}
                if self.audio.config != config["audio"] or self.audio.uploads != uploads:
                    self.audio.save(config["audio"], uploads)
                if self.alarms.items != config["alarms"]:
                    self.alarms.save(config["alarms"])
            print(f"Scene {config['scene']} ({len(layout.windows)} layers)", flush=True)
        self.config, self.state = config, state
        if config["room"] and self.remote_alarm != state["alarm_state"]:
            # A local dismissal must survive a disconnected interval.
            for key, value in state["alarm_state"].items():
                local = self.alarms.state.get(key, {})
                if value.get("last", "") > local.get("last", "") or (
                        self.remote_alarm and self.remote_alarm.get(key) == local):
                    self.alarms.state[key] = value.copy()
                    self.alarms.persist()
                    self.alarms.checked = None
            self.remote_alarm = state["alarm_state"]
        windows = []
        for w in layout.windows:
            item = replace(w, content=state["values"].get(w.id, w.content))
            if w.id in state["effects"]:
                item.effects = state["effects"][w.id]
            windows.append(item)
        self.layout = Layout(windows)
        if "drag" in state:
            self.layout = DragLayout(self.layout, state["drag"])
        self.previous = None

    def alarm_frame(self):
        width, height = self.size
        frame = Image.new("RGB", self.size, "#10171e")
        draw = ImageDraw.Draw(frame)
        path = font_path({"font_preset": "IBM Plex Mono"}, self.directory)
        for text, y, scale in ((self.ring["name"][:26], .15, .06), (self.ring["time"], .41, .21)):
            draw.text((width//2, round(height*y)), text, font=font(round(height*scale), path),
                      anchor="mm", fill="white")
        for i, label in enumerate((f"Snooze {self.ring['snooze']} min", "Stop")):
            x = i * width//2
            draw.rounded_rectangle((x+8, height*2//3, x+width//2-8, height-8), radius=12,
                                   fill=("#197861", "#954444")[i])
            draw.text((x+width//4, height*5//6), label, font=font(max(8, min(height//14, width//18)), path),
                      anchor="mm", fill="white")
        return frame

    def draw(self, now, elapsed, force=False, scroll_seconds=None, *, system_stats=None):
        self.scrolling = False
        self.regions = None
        if "device" in self.config:
            settings = settings_for("display", combined(self.config.get("output", {}), self.config["device"]))
            lux = read_lux(self.directory.parent / settings["lux_file"], int(now.timestamp()))
            if "override" in self.state:
                level = target = self.state["override"]
                source = "automation"
            elif self.config.get("follow") and not self.config["room"]:
                level = target = self.state["brightness"]
                source = "matrix"
            else:
                level, info = brightness_level(settings, now, self.directory.parent, lux,
                                               elapsed=elapsed, state=self.light_state)
                source, target = info["source"], info["target"]
            settings.update(mode="manual", brightness=round(level, 1), factor=100)
            if not self.state["power"]:
                level = target = 0
                source = "off"
            self.telemetry = dict(brightness=round(level, 1), target=target, brightness_source=source, lux=lux,
                                  system=system_stats)
        else:
            settings = settings_for("display", display_settings(self.layout))
            settings.update(mode="manual", brightness=self.state["brightness"])
        if self.config["room"]:
            self.alarms.update(now, {})
            info = self.alarms.status()
            self.ring = info["ring"]
            for w in self.layout.windows:
                if w.module == "alarm":
                    w.content = info["next"]
            if self.ring:
                if not force and self.previous == self.ring:
                    return None
                self.previous = self.ring
                return self.alarm_frame()
        feedback = self.state["feedback"]
        sunrise = self.alarms.sunrise if self.config["room"] else 0
        tiles = {}
        changed = []
        layout_mode = self.state["power"] and settings["pattern"] == "layout"
        if layout_mode:
            layers = prepare_layers(self.layout, settings, self.size, now, elapsed, self.directory,
                                    self.current.get, self.forecast.get, self.states, system_stats, {}, None)
            for layer in layers:
                w = layer.window
                if w.module == "ticker":
                    seconds = elapsed if scroll_seconds is None else scroll_seconds
                    layer.context = replace(layer.context, scroll_seconds=seconds)
                x, y = layer.position
                box = x, y, x+layer.target_size[0], y+layer.target_size[1]
                cached = self.tiles.get(w.id)
                if cached and layer.key is not None and cached.key == layer.key:
                    image = cached.image
                else:
                    if (w.module == "gallery" and cached and cached.box == box
                            and cached.key and cached.key[0] == "gallery"):
                        # Keep scrolling on the previous slide during PNG decode and scaling.
                        pending = self.slides.get(w.id)
                        if not pending or pending[0] != layer.key:
                            if pending:
                                pending[1].cancel()
                            pending = self.slides[w.id] = (layer.key, _slides.submit(layer.draw))
                        if not pending[1].done():
                            tiles[w.id] = cached
                            continue
                        image = pending[1].result()
                        del self.slides[w.id]
                    else:
                        image = layer.draw()
                    if image is not None or (cached and cached.image is not None):
                        changed.append(box)
                tiles[w.id] = Tile(layer.key, image, box, w.opacity)
                if w.module == "ticker" and layer.key is None and image is not None and w.opacity:
                    self.scrolling = True
        if not changed and not force and self.previous == (sunrise, feedback, settings["brightness"]):
            return None
        self.tiles = tiles
        overlays = force or self.previous != (sunrise, feedback, settings["brightness"]) or sunrise or feedback
        self.previous = sunrise, feedback, settings["brightness"]
        if layout_mode:
            frame = self.composite.render(tiles, changed, settings)
            if not overlays:
                self.regions = self.composite.regions
        else:
            self.composite = Composite(self.size)
            frame = Image.new("RGB", self.size)
            if self.state["power"]:
                frame = output_frame(frame, now, self.directory, settings)
        if feedback:
            draw_feedback(frame, feedback)
        if sunrise:
            frame = Image.blend(frame, Image.new("RGB", self.size, "#ffd89a"), sunrise*.85)
        return frame
