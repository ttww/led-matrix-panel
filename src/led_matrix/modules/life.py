"""Conway's Game of Life with fading trails and periodic pattern seeding."""

from copy import copy
import random

from PIL import Image, ImageFilter, ImageOps

from ..layer_types import composite, BACKGROUND, Field, Module, color_field, rgba_color
from ..layout import SIZE, Window


# Each live cell contributes 10 to its own score and 1 to each neighbor.
SCORE = ImageFilter.Kernel((3, 3), (1, 1, 1, 1, 10, 1, 1, 1, 1), scale=1)
SURVIVES = [int(score in (3, 12, 13)) for score in range(256)]
DIED = [255 if score >= 10 and not SURVIVES[score] else 0 for score in range(256)]
AGE = [0, *range(2, 256), 0]
LIVE_MASK = [0] + [255] * 255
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
        self.alive = Image.new("L", size)
        self.trails = Image.new("L", size)
        self.deaths = []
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
        # Each step replaces the trail image and timestamp list together.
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
            new_cells = {cell for cell in cells if not self.alive.getpixel(cell)}
            if len(new_cells) > len(best):
                best = new_cells
            if len(best) == len(pattern):
                break
        for cell in best:
            self.alive.putpixel(cell, 1)

    def step(self, elapsed):
        # Pad with dead cells so border cells follow the same bounded rules.
        scores = ImageOps.expand(self.alive, 1).filter(SCORE)
        scores = scores.crop((1, 1, self.size[0] + 1, self.size[1] + 1))
        self.alive = scores.point(SURVIVES)
        # Trail values index generation timestamps. The longest glow spans
        # at most 250 generations (10 seconds at the 40 ms minimum interval).
        self.trails = self.trails.point(AGE)
        self.trails.paste(1, mask=scores.point(DIED))
        self.deaths = [elapsed, *self.deaths[:254]]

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
        if not self.alive.getbbox() or elapsed >= self.next_seed:
            self.seed_pattern()
            self.next_seed = elapsed + seed_interval
        glow = settings["glow_ms"] / 1000
        self.deaths = [death for death in self.deaths if elapsed - death < glow]
        self.last_frame = elapsed

    def draw(self, tile, elapsed, settings):
        cell_size = settings["cell_size"]
        offset_x = (tile.width - self.size[0] * cell_size) // 2
        offset_y = (tile.height - self.size[1] * cell_size) // 2
        red, green, blue, alpha = rgba_color(settings["trail_color"])
        glow = max(1, settings["glow_ms"]) / 1000
        opacity = [0] * 256
        for index, death in enumerate(self.deaths, 1):
            opacity[index] = round(alpha * (1 - (elapsed - death) / glow))
        layer = Image.new("RGBA", self.size, (red, green, blue, 0))
        layer.putalpha(self.trails.point(opacity))
        layer.paste(rgba_color(settings["color"]), mask=self.alive.point(LIVE_MASK))
        if cell_size > 1:
            layer = layer.resize((self.size[0]*cell_size, self.size[1]*cell_size), Image.Resampling.NEAREST)
        composite(tile, layer, (offset_x, offset_y))

def life(tile, window, settings, context):
    elapsed = context.elapsed
    states = context.states
    cell_size = min(settings["cell_size"], *tile.size)
    # All browser sizes show the same generation as the logical panel.
    logical_cell = min(settings["cell_size"] // context.scale, window.width, window.height)
    size = max(1, window.width // logical_cell), max(1, window.height // logical_cell)
    state = states.get(window.id) if states is not None else None
    if state is None or state.size != size or elapsed < state.last_frame:
        state = Life(size, elapsed, settings["step_ms"], settings["seed_interval"])
        if states is not None:
            states[window.id] = state
    if state.last_frame != elapsed:
        state.advance(elapsed, settings)
    grid = (window.width * context.scale, window.height * context.scale)
    if grid == tile.size:
        state.draw(tile, elapsed, {**settings, "cell_size": cell_size})
    else:
        layer = Image.new("RGBA", grid)
        state.draw(layer, elapsed, {**settings, "cell_size": min(settings["cell_size"], *grid)})
        layer = layer.resize(tile.size, Image.Resampling.NEAREST)
        composite(tile, layer)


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
