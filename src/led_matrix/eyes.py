"""Animated eyes with coordinated saccades and independent blink timing."""

import math
import random
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw

from .settings import rgba_color
from .typography import downsample

LOOK_INTERVAL = 2.4
BLINK_INTERVAL = 4.8


def ease(value):
    value = max(0, min(1, value))
    return value * value * (3 - 2*value)


@lru_cache(maxsize=128)
def look_target(key, cycle):
    if cycle < 0:
        return 0, 0
    rng = random.Random(f"{key}:look:{cycle}")
    return rng.uniform(-0.38, 0.38), rng.uniform(-0.15, 0.15)


@lru_cache(maxsize=128)
def blink_start(key, cycle):
    return random.Random(f"{key}:blink:{cycle}").uniform(1.0, BLINK_INTERVAL-0.7)


def eye_pose(key, elapsed, movement, blink):
    x = y = 0
    if movement:
        cycle = int(elapsed / LOOK_INTERVAL)
        phase = elapsed - cycle * LOOK_INTERVAL
        blend = ease(phase / 0.28)
        start_x, start_y = look_target(key, cycle-1)
        end_x, end_y = look_target(key, cycle)
        x = start_x + (end_x-start_x)*blend
        y = start_y + (end_y-start_y)*blend
    openness = 1
    if blink:
        cycle = int(elapsed / BLINK_INTERVAL)
        phase = elapsed - cycle * BLINK_INTERVAL - blink_start(key, cycle)
        if 0 <= phase < 0.30:
            openness = max(1-ease(phase/0.09), ease((phase-0.13)/0.17))
    return x, y, openness


def eye_image(size, style, look_x, look_y, openness, accent, height_percent):
    width, height = size
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    cx, cy = (width-1)/2, (height-1)/2
    unit = width / 2.08
    if unit < 1 or height < 2:
        draw.point((cx, cy), fill=accent)
        return image

    eye_height = (height - 1) * height_percent / 100
    vertical = eye_height / (.96 if style == "Echt" else 1.24)
    if style == "Echt":
        cy += .05 * vertical
    iris_vertical = min(vertical, 1.55 * unit)

    def xy(x, y):
        return round(cx+x*unit), round(cy+y*vertical)

    def iris_xy(x, y):
        return round(cx+x*unit), round(cy+look_y*vertical+(y-look_y)*iris_vertical)

    def disc(context, x, y, radius, fill, *, outline=None, thickness=0.03):
        context.ellipse((*iris_xy(x-radius, y-radius), *iris_xy(x+radius, y+radius)),
                        fill=fill, outline=outline, width=max(1, round(thickness*unit)))

    iris = Image.new("RGBA", size)
    detail = ImageDraw.Draw(iris)
    opening = Image.new("L", size)
    aperture = ImageDraw.Draw(opening)
    if style == "Echt":
        # Almond-shaped eyelids clip the iris as the eye closes.
        top = [(x/12, -0.53*(1-(x/12)**2)*openness) for x in range(-12, 13)]
        bottom = [(x/12, 0.43*(1-(x/12)**2)*openness) for x in range(12, -13, -1)]
        contour = [xy(x, y) for x, y in top+bottom]
        aperture.polygon(contour, fill=255)
        draw.polygon(contour, fill="#e7d8ca")
        draw.line([xy(x, y+0.07*openness) for x, y in top],
                  fill="#b79284", width=max(1, round(.10*unit)))
        disc(detail, look_x, look_y, .45, "#263544")
        disc(detail, look_x, look_y, .41, accent)
        for index in range(36):
            angle = math.tau * index/36
            start = .24 + .03*(index % 3)
            end = .38 - .015*(index % 4)
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            detail.line((iris_xy(look_x+start*cos_a, look_y+start*sin_a),
                         iris_xy(look_x+end*cos_a, look_y+end*sin_a)),
                        fill="#386362" if index % 2 else "#9be7cf")
        disc(detail, look_x, look_y, .22, "#0b1118")
        disc(detail, look_x-.13, look_y-.15, .09, "#fff9ec")
        disc(detail, look_x+.12, look_y+.10, .036, "#c8e8ec")

    else:
        draw.rounded_rectangle((*xy(-1, -.62), *xy(1, .62)), radius=max(1, round(.28*unit)),
                               fill="#101a30", outline="#334463", width=max(1, round(.04*unit)))
        draw.line((xy(-.77, .44), xy(.77, .44)), fill="#253b54", width=max(1, round(.025*unit)))
        aperture.rectangle((*xy(-.91, -.52*openness), *xy(.91, .52*openness)), fill=255)
        disc(detail, look_x, look_y, .45, "#142d46", outline="#39516d")
        disc(detail, look_x, look_y, .37, None, outline=accent, thickness=.055)
        disc(detail, look_x, look_y, .25, None, outline="#426d92")
        disc(detail, look_x, look_y, .13, accent)
        for angle in range(0, 360, 45):
            turn = math.radians(angle)
            x, y = math.cos(turn), math.sin(turn)
            detail.line((iris_xy(look_x+.35*x, look_y+.35*y), iris_xy(look_x+.45*x, look_y+.45*y)),
                        fill=accent, width=max(1, round(.03*unit)))

    if openness > 0:
        iris.putalpha(ImageChops.multiply(iris.getchannel("A"), opening))
        image.alpha_composite(iris)
    if style == "Echt":
        draw.line([xy(x, y) for x, y in top], fill="#62464c", width=max(1, round(.045*unit)))
    return image


def eyes(tile, window, now, elapsed, directory, settings):
    samples = settings["render_scale"]
    count = int(settings["count"])
    view_width = tile.width * samples
    view_height = tile.height * samples
    # Keep both eyes the same size, with a small gap in the middle.
    width = max(1, min(round(view_width / (2.12 if count == 2 else 1.08)),
                       round(view_height*1.52)))
    if count == 2 and view_width < 2:
        count = 1
    positions = (.5,) if count == 1 else (.25, .75)
    pose = eye_pose(window.id, elapsed, settings["movement"], settings["blink"])
    height_percent = settings["eye_height"] or (52 if count == 2 else 68)
    eye = eye_image((width, view_height), settings["style"], *pose,
                    rgba_color(settings["color"]), height_percent)
    layer = Image.new("RGBA", (view_width, view_height))
    for position in positions:
        layer.paste(eye, (round(position*view_width - width/2), 0))
    layer = downsample(layer, tile.size, settings["resample"])
    tile.paste(layer, (0, 0), layer)
