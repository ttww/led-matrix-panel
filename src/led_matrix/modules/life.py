"""Conway's Game of Life with fading trails and periodic pattern seeding."""

from collections import Counter
from copy import copy
import random

from PIL import Image, ImageDraw

from ..layer_types import BACKGROUND, Field, Module, color_field, rgba_color
from ..layout import SIZE, Window


NEIGHBORS = tuple((dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dx or dy)
PATTERNS = (
    (".#.", "..#", "###"),                # Glider
    ("..#", "###", ".#."),                # R-pentomino
    (".#.....", "...#...", "##..###"),    # Acorn
)
SHAPES = tuple(
    tuple((x, y) for y, row in enumerate(pattern) for x, cell in enumerate(row) if cell == "#")
    for pattern in PATTERNS
)


class Life:
    def __init__(self, size, elapsed, steps_ms, seed_interval):
        self.size = size
        self.alive = set()
        self.trails = {}
        self.last_frame = elapsed
        self.next_step = elapsed + steps_ms / 1000
        self.next_seed = elapsed + seed_interval
        self.random = random.Random()
        for _ in range(max(1, min(18, size[0] * size[1] // 400))):
            self.seed_pattern()

    def snapshot(self):
        # A preview can draw this generation while the next one advances.
        state = copy(self)
        state.alive = self.alive.copy()
        state.trails = self.trails.copy()
        return state

    def seed_pattern(self):
        width, height = self.size
        # Rotate or flip the pattern so repeated seeds move in different directions.
        pattern = self.random.choice(SHAPES)
        if self.random.randrange(2):
            pattern = tuple((y, x) for x, y in pattern)
        span_x = max(x for x, _ in pattern)
        span_y = max(y for _, y in pattern)
        if span_x >= width or span_y >= height:
            pattern = ((0, 0),)
            span_x = span_y = 0
        if self.random.randrange(2):
            pattern = tuple((span_x - x, y) for x, y in pattern)
        if self.random.randrange(2):
            pattern = tuple((x, span_y - y) for x, y in pattern)

        best = set()
        for _ in range(6):
            left = self.random.randrange(width - span_x)
            top = self.random.randrange(height - span_y)
            cells = {(left+x, top+y) for x, y in pattern}
            new_cells = cells - self.alive
            if len(new_cells) > len(best):
                best = new_cells
            if len(best) == len(pattern):
                break
        self.alive.update(best)

    def step(self, elapsed):
        width, height = self.size
        counts = Counter()
        for x, y in self.alive:
            for dx, dy in NEIGHBORS:
                nx, ny = x+dx, y+dy
                if 0 <= nx < width and 0 <= ny < height:
                    counts[nx, ny] += 1
        next_alive = {cell for cell, count in counts.items()
                      if count == 3 or (count == 2 and cell in self.alive)}
        self.trails.update((cell, elapsed) for cell in self.alive - next_alive)
        self.alive = next_alive

    def advance(self, elapsed, settings):
        step_interval = settings["step_ms"] / 1000
        seed_interval = settings["seed_interval"]
        self.next_step = min(self.next_step, self.last_frame + step_interval)
        self.next_seed = min(self.next_seed, self.last_frame + seed_interval)
        # Bound catch-up work when a window is shown again after a pause.
        self.next_step = max(self.next_step, elapsed - 3 * step_interval)
        while self.next_step <= elapsed:
            self.step(self.next_step)
            self.next_step += step_interval
        if not self.alive or elapsed >= self.next_seed:
            self.seed_pattern()
            self.next_seed = elapsed + seed_interval
        glow = settings["glow_ms"] / 1000
        self.trails = {cell: death for cell, death in self.trails.items()
                       if cell not in self.alive and elapsed - death < glow}
        self.last_frame = elapsed

    def draw(self, tile, elapsed, settings):
        cell_size = settings["cell_size"]
        offset_x = (tile.width - self.size[0] * cell_size) // 2
        offset_y = (tile.height - self.size[1] * cell_size) // 2
        layer = Image.new("RGBA", tile.size)
        draw = ImageDraw.Draw(layer)
        live = rgba_color(settings["color"])
        red, green, blue, alpha = rgba_color(settings["trail_color"])
        glow = max(1, settings["glow_ms"]) / 1000

        def cell_at(cell, color):
            left, top = offset_x + cell[0]*cell_size, offset_y + cell[1]*cell_size
            draw.rectangle((left, top, left+cell_size-1, top+cell_size-1), fill=color)

        for cell, death in self.trails.items():
            opacity = round(alpha * (1 - (elapsed-death)/glow))
            cell_at(cell, (red, green, blue, opacity))
        for cell in self.alive:
            cell_at(cell, live)
        tile.paste(layer, (0, 0), layer)


def life(tile, window, settings, context):
    elapsed = context.elapsed
    states = context.states
    cell_size = min(settings["cell_size"], *tile.size)
    size = tile.width // cell_size, tile.height // cell_size
    state = states.get(window.id) if states is not None else None
    if state is None or state.size != size or elapsed < state.last_frame:
        state = Life(size, elapsed, settings["step_ms"], settings["seed_interval"])
        if states is not None:
            states[window.id] = state
    if state.last_frame != elapsed:
        state.advance(elapsed, settings)
    state.draw(tile, elapsed, {**settings, "cell_size": cell_size})


LIFE = Module(
    Window("life", "life", 0, 0, SIZE, SIZE, visible=False),
    {
        "background": BACKGROUND,
        "color": color_field("Live cells", "#66f5c2"),
        "trail_color": color_field("Afterglow", "#427ddd"),
        "cell_size": Field("Cell size", 1, bounds=(1, 8), unit="px"),
        "step_ms": Field("Generation interval", 110, bounds=(40, 2000), unit="ms"),
        "glow_ms": Field("Afterglow duration", 850, bounds=(0, 10000), unit="ms"),
        "seed_interval": Field("New pattern interval", 5, bounds=(1, 120), unit="s"),
    },
    life,
    alpha_colors=True,
    stateful=True,
)
