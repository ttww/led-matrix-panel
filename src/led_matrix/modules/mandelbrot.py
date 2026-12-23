"""Tour several boundary regions of the Mandelbrot set."""

from functools import lru_cache
from math import cos, log2, tau

from PIL import Image

from ..layer_types import composite, BACKGROUND, Field, Module
from ..layout import SIZE, Window


FPS = 12
CYCLE_FRAMES = 20 * FPS
HALF_CYCLE = CYCLE_FRAMES // 2
TARGETS = (
    (-0.743643887037, 0.131825904205, 4096),  # Seahorse Valley spiral
    (-0.101096363845, 0.956286510809, 8192),  # Branching filaments
    (-0.925, 0.266, 4096),                  # Winding tendrils
    (-0.761574, 0.0847596, 4096),            # Double spiral
)
ESCAPED = [0] + [255] * 255
COLOR_STOPS = (
    (24, 25, 82), (119, 43, 198), (244, 56, 121), (255, 139, 34),
    (255, 231, 109), (41, 211, 159), (30, 124, 234), (24, 25, 82),
)


@lru_cache(maxsize=9)
def escape_palette(iterations):
    palette = []
    for level in range(256):
        steps = level * (iterations - 1) / 255
        position = (1.7 * log2(1 + steps) - 2) % (len(COLOR_STOPS) - 1)
        stop = int(position)
        weight = position - stop
        brightness = min(1.0, steps / 7)
        palette.extend(round((a + (b - a) * weight) * brightness)
                       for a, b in zip(COLOR_STOPS[stop], COLOR_STOPS[stop + 1]))
    return bytes(palette)


@lru_cache(maxsize=HALF_CYCLE + 1)
def fractal_frame(size, target, step):
    progress = (1 - cos(tau * step / CYCLE_FRAMES)) / 2
    focus = 1 - (1 - progress) ** 12
    target_x, target_y, zoom = TARGETS[target]
    center_x = -0.6 + (target_x + 0.6) * focus
    center_y = target_y * focus
    width, height = size
    scale = 3.2 / (zoom ** progress * min(size))
    dx, dy = width * scale / 2, height * scale / 2
    # Spend more iterations near the boundary and sample the moving views at
    # reduced resolution. The overview and the deepest view retain fine detail.
    iterations = 48 + 16 * round(8 * progress)
    sample_limit = 128 if step == 0 else 88 + 8 * round(5 * progress**4)
    sample_scale = min(1, sample_limit / max(size))
    samples = tuple(max(2, round(axis * sample_scale)) for axis in size)
    field = Image.effect_mandelbrot(
        samples,
        (center_x - dx, center_y - dy, center_x + dx, center_y + dy),
        iterations,
    )
    mask = field.point(ESCAPED)
    field.putpalette(escape_palette(iterations))
    if field.size != size:
        field = field.convert("RGB").resize(size, Image.Resampling.BILINEAR)
        mask = mask.resize(size, Image.Resampling.BILINEAR)
    return field, mask


def mandelbrot(tile, window, settings, context):
    tour, frame = divmod(int(context.elapsed * FPS * settings["speed"] / 100), CYCLE_FRAMES)
    # The return trip reuses the same frames in reverse.
    step = min(frame, CYCLE_FRAMES - frame)
    target = tour % len(TARGETS) if step else 0
    # Cache the bounded simulation grid, never a full monitor-sized animation.
    colors, mask = fractal_frame((window.width, window.height), target, step)
    if colors.size != tile.size:
        colors = colors.convert("RGB").resize(tile.size, Image.Resampling.BILINEAR)
        mask = mask.resize(tile.size, Image.Resampling.BILINEAR)
    composite(tile, colors, mask=mask)


MANDELBROT = Module(
    Window("mandelbrot", "mandelbrot", 0, 0, SIZE, SIZE, visible=False),
    {
        "background": BACKGROUND,
        "speed": Field("Zoom speed", 100, bounds=(0, 200), unit="%"),
    },
    mandelbrot,
)
