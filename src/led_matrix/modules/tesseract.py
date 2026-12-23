"""Animate a four-dimensional hypercube using two perspective projections."""

from itertools import product
from math import cos, radians, sin

from PIL import Image, ImageDraw

from ..layer_types import composite, ANTIALIAS, BACKGROUND, Field, Module, color_field, rgba_color
from ..layout import SIZE, Window
from ..typography import downsample

VERTICES = tuple(product((-1, 1), repeat=4))
EDGES = tuple(
    (index, index ^ (1 << bit), bit == 0)
    for index in range(len(VERTICES))
    for bit in range(4)
    if not index & (1 << bit)
)
PERSPECTIVE = 4.5


def project(angle):
    # W-plane rotations deform the projected cubes. The XZ rotation turns the view.
    rotations = [(a, b, cos(turn), sin(turn)) for a, b, turn in (
        (0, 3, angle), (1, 3, angle * 0.63 + 0.3),
        (0, 2, angle * 0.39 + 0.55), (1, 2, 0.32),
    )]
    points = []
    for vertex in VERTICES:
        point = list(vertex)
        for a, b, c, s in rotations:
            x, y = point[a], point[b]
            point[a], point[b] = x*c-y*s, x*s+y*c
        w_factor = PERSPECTIVE / (PERSPECTIVE-point[3])
        x, y, z = (axis*w_factor for axis in point[:3])
        z_factor = PERSPECTIVE / (PERSPECTIVE-z)
        points.append((x*z_factor, y*z_factor, z))
    return points


def tesseract(tile, window, settings, context):
    elapsed = context.elapsed
    samples = context.samples
    layer = Image.new("RGBA", (tile.width*samples, tile.height*samples))
    draw = ImageDraw.Draw(layer)
    center_x, center_y = (layer.width-1)/2, (layer.height-1)/2
    # The perspective distances bound the projected radius below 2.6 units.
    scale = max(0, min(center_x, center_y) - settings["line_width"]*samples/2) / 2.6
    points = project(elapsed * radians(settings["speed"]))
    xy = [(round(center_x+x*scale), round(center_y-y*scale)) for x, y, _ in points]
    colors = tuple(rgba_color(settings[key]) for key in ("color", "second_edge_color", "bridge_color"))

    def depth(edge):
        a, b, _ = edge
        return (points[a][2] + points[b][2]) / 2

    for a, b, bridge in sorted(EDGES, key=depth):
        color = colors[2 if bridge else int(VERTICES[a][3] > 0)]
        if color[3]:
            draw.line((xy[a], xy[b]), fill=color, width=settings["line_width"]*samples)
    layer = downsample(layer, tile.size, context.resample)
    composite(tile, layer)


TESSERACT = Module(
    Window("tesseract", "tesseract", 0, 0, SIZE, SIZE, visible=False),
    {
        "antialias": ANTIALIAS,
        "background": BACKGROUND,
        "color": color_field("First cube edges", "#54efd8"),
        "second_edge_color": color_field("Second cube edges", "#816eff"),
        "bridge_color": color_field("Connecting edges", "#ffd387"),
        "speed": Field("Rotation speed", 38, bounds=(0, 180), unit="°/s"),
        "line_width": Field("Line width", 1, bounds=(1, 4), unit="px"),
    },
    tesseract,
    alpha_colors=True,
)
