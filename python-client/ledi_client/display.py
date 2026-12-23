"""Fullscreen SDL display and touch gestures. Only the main thread touches SDL."""

from datetime import datetime
import hashlib
import math
import os
import signal
import time

from PIL import Image, ImageDraw

from led_matrix.inputs import draw_feedback
from led_matrix.layout_sets import valid_name
from led_matrix.system_stats import SystemMonitor
from .link import Link, cache_directory
from .scene import Scene


def double_target(scene, point):
    if scene.ring or not scene.config or not scene.state["power"]:
        return None
    # Older receivers do not advertise hit boxes. Preserve their double taps.
    if "double_taps" not in scene.config:
        return -1
    x, y = point[0]/scene.size[0], point[1]/scene.size[1]
    for index, (left, top, right, bottom) in enumerate(scene.config["double_taps"]):
        if left <= x < right and top <= y < bottom:
            return index
    return None


class Gestures:
    def __init__(self):
        self.start = self.pending = None

    def down(self, point, tick, target=-1):
        self.start = point, tick, target
        if self.pending:
            deadline, first, previous = self.pending
            if tick > deadline or target != previous or math.dist(point, first) >= 28:
                self.pending = None
                return "tap", first

    def up(self, point, tick):
        if not self.start:
            return None
        (x, y), start, target = self.start
        self.start = None
        dx, dy = point[0]-x, point[1]-y
        distance = math.hypot(dx, dy)
        if distance > 36:
            direction = ("right" if dx > 0 else "left") if abs(dx) > abs(dy) else ("down" if dy > 0 else "up")
        elif distance >= 16:
            return None
        elif tick - start >= .6:
            direction = "hold"
        elif self.pending:
            direction = "double"
        elif target is None:
            direction = "tap"
        else:
            self.pending = tick+.28, (x, y), target
            return None
        self.pending = None
        return direction, (x, y)

    def poll(self, tick):
        if self.pending and not self.start and tick >= self.pending[0]:
            _, point, _ = self.pending
            self.pending = None
            return "tap", point
        return None


def touch(scene, link, gesture, point):
    x, y = point
    width, height = scene.size
    if scene.ring:
        accepted = y >= height*2//3 and gesture == "tap"
        if accepted:
            action = "snooze" if x < width//2 else "stop"
            link.send(action, {"id": scene.ring["id"]}, point)
            scene.alarms.command(action, datetime.now().astimezone(), {})
            scene.ring = None
        # Alarm controls work locally even while disconnected.
        now = time.monotonic()
        link.result = now, {"accepted": accepted}, point, now
        return
    if scene.config:
        event = {"gesture": gesture, "x": x/width, "y": y/height}
        data = {"scene": scene.config["scene"], "etag": scene.config["revision"], "event": event}
        if not link.send("touch", data, point):
            now = time.monotonic()
            link.result = now, {"error": "Offline", "accepted": False}, point, now


def touch_marker(press, reply, tick, held):
    if not press:
        return None
    started, point = press
    # Always present the contact first, even for a down/up pair in one frame.
    # Ignore responses to earlier touches, including taps at the same position.
    if tick <= started or held:
        return started, {"accepted": None}, point
    if reply and reply[3] >= started:
        return reply[:3] if tick - reply[0] <= .65 else None
    if tick - started < 2:
        return started, {"accepted": None}, point
    return None


def draw_touch_result(image, result):
    _, reply, (x, y) = result[:3]
    color = {None: "white", True: "#49ed94", False: "#ff6767"}[reply["accepted"]]
    draw = ImageDraw.Draw(image)
    draw.ellipse((x-14, y-14, x+14, y+14), fill="#202020")
    draw.ellipse((x-12, y-12, x+12, y+12), fill=color)
    if reply.get("error"):
        draw_feedback(image, reply["error"])


def logical_point(point, size, rotation):
    x, y = point
    w, h = size
    return {0: (x, y), 90: (y, w-1-x), 180: (w-1-x, h-1-y), 270: (h-1-y, x)}[rotation]


def present(pg, screen, image, regions):
    """Upload only changed strips when SDL and the client use the same resolution."""
    if regions and screen.get_size() == image.size:
        rects = []
        for box in regions:
            patch = image.crop(box)
            surface = pg.image.frombuffer(patch.tobytes(), patch.size, "RGB")
            rects.append(screen.blit(surface, box[:2]))
        pg.display.update(rects)
        return
    surface = pg.image.frombuffer(image.tobytes(), image.size, "RGB")
    if screen.get_size() != image.size:
        surface = pg.transform.scale(surface, screen.get_size())
    screen.blit(surface, (0, 0))
    pg.display.flip()


def run(url, name, size, fps, root):
    if not valid_name(name) or not 1 <= fps <= 30 or not all(128 <= n <= 2048 for n in size):
        raise ValueError("Check client ID, display dimensions (128–2048) and fps (1–30)")
    monitor = SystemMonitor()
    with monitor.watch():
        run_display(url, name, size, fps, root, monitor)


def run_display(url, name, size, fps, root, monitor):
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    os.environ.setdefault("SDL_TOUCH_MOUSE_EVENTS", "0")
    os.environ.setdefault("SDL_MOUSE_TOUCH_EVENTS", "0")
    ticker_fps = max(fps, min(30, int(os.environ.get("LEDI_TICKER_FPS", fps))))
    import pygame as pg
    # Keep alarms and cached data separate for each server and display identity.
    directory = cache_directory(root, url, name)
    directory.mkdir(parents=True, exist_ok=True)
    identity = hashlib.sha256(name.encode()).hexdigest()[:16]
    link = Link(url, name, size, directory, root / f"display-{identity}.json")
    pg.display.init()
    screen = pg.display.set_mode(size, pg.FULLSCREEN)
    pg.mouse.set_visible(False)
    print(f"Display {pg.display.get_driver()} {screen.get_size()} at {fps} fps, scrolling at {ticker_fps} fps", flush=True)
    pg.event.set_blocked([pg.MOUSEMOTION, pg.FINGERMOTION])
    deadline = last_frame = scroll = 0
    interval = 1/fps
    gestures = Gestures()
    update = last_result = finger = press = None
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    link.start()
    scene = Scene(link.directory, size)
    try:
        while running:
            # Wake on contact instead of sleeping through a full animation frame.
            wait = math.ceil((deadline - time.monotonic()) * 1000)
            events = [pg.event.wait(wait)] if wait > 0 else []
            events.extend(pg.event.get())
            tick = time.monotonic()
            # Keep a steady local timeline. A stall or a receiver clock correction
            # must not make the reader skip a chunk of text.
            scheduled = deadline if deadline <= tick < deadline + interval else tick
            scroll += min(scheduled - last_frame, interval * 1.25)
            last_frame = scheduled
            output = link.output
            if output and output[1] is not update:
                directory, update = output
                if directory != scene.directory:
                    scene.close()
                    scene = Scene(directory, size)
                    press = last_result = None
                    scroll = 0
                # Sensor changes must not interrupt a tap, hold or swipe.
                if scene.config != update[0]:
                    if gestures.start or gestures.pending:
                        press = None
                    gestures = Gestures()
                    finger = None
                scene.apply(update)
            for event in events:
                if event.type == pg.QUIT or event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                    running = False
                    continue
                elif event.type in (pg.FINGERDOWN, pg.FINGERUP):
                    point = tuple(min(n-1, max(0, int(v*n))) for v, n in zip((event.x, event.y), size))
                    if event.type == pg.FINGERDOWN and finger is None:
                        finger = event.finger_id
                        down = True
                    elif event.type == pg.FINGERUP and event.finger_id == finger:
                        finger = None
                        down = False
                    else:
                        continue
                elif event.type in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP) and event.button == 1 and not event.touch:
                    point = tuple(min(n-1, max(0, int(v*n/s))) for v, n, s in zip(event.pos, size, screen.get_size()))
                    down = event.type == pg.MOUSEBUTTONDOWN
                else:
                    continue
                point = logical_point(point, size, scene.rotation)
                if down:
                    command = gestures.down(point, tick, double_target(scene, point))
                else:
                    command = gestures.up(point, tick)
                    if not command and not gestures.pending:
                        press = None
                if command:
                    touch(scene, link, *command)
                if down:
                    press = time.monotonic(), point
            command = gestures.poll(tick)
            if command:
                touch(scene, link, *command)
            result = touch_marker(press, link.result, tick, gestures.start is not None)
            if update:
                image = scene.draw(datetime.now().astimezone(), max(0, tick-link.origin), result != last_result,
                                   scroll, system_stats=monitor.snapshot)
                link.telemetry = scene.telemetry
            else:
                image = Image.new("RGB", size)
                draw_feedback(image, "Connecting to LEDI...")
            interval = 1/(ticker_fps if scene.scrolling else fps if update else 3)
            deadline = scheduled + interval
            if gestures.pending and not gestures.start:
                deadline = min(deadline, gestures.pending[0])
            last_result = result
            if image is not None:
                if result:
                    draw_touch_result(image, result)
                if scene.rotation:
                    image = image.rotate(-scene.rotation, expand=True)
                present(pg, screen, image, None if scene.rotation else scene.regions)
    finally:
        link.closed.set()
        scene.close()
        pg.display.quit()
