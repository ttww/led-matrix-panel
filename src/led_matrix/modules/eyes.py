"""Animated eyes with coordinated saccades and independent blink timing."""

import math
import random
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw

from ..layer_types import composite, ANTIALIAS, BACKGROUND, Field, Module, color_field, rgba_color
from ..layout import SIZE, Window
from ..typography import downsample

LOOK_INTERVAL = 2.4
BLINK_INTERVAL = 4.8


def eye_color(settings):
    color = settings["color"]
    if color == "auto":
        color = {
            "Katzenaugen": "#e9c15a",
            "Roboter": "#62deff",
            "Lady-Like": "#b88ee9",
            "Mordor": "#ff9d29",
            "Schneckenaugen": "#8bd463",
        }.get(settings["style"], "#59c8b7")
    return rgba_color(color)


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


def snail_eye(size, look_x, look_y, openness, accent, height_percent, facing):
    """Draw a curved stalk and a mobile eye at its tip."""
    width, height = size
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    cx, cy = (width-1)/2, (height-1)/2
    extent = (height-1)*height_percent/100
    radius = min(width*.31, extent*.23)
    if radius < 1:
        draw.point((cx, cy), fill=accent)
        return image

    head_x = cx + width*(.10*facing + .23*look_x)
    head_y = cy - extent/2 + radius + (look_y+.15)*radius
    root_x = cx - width*.20*facing
    root_y = cy + extent/2 - max(1, radius*.20)
    bend_x = root_x + width*(.32*facing + .42*look_x)
    bend_y = root_y - (root_y-head_y)*.53
    thickness = max(1, round(radius*.37))
    curve = []
    for step in range(13):
        t = step/12
        u = 1-t
        curve.append((round(u*u*root_x + 2*u*t*bend_x + t*t*head_x),
                      round(u*u*root_y + 2*u*t*bend_y + t*t*head_y)))

    draw.line(curve, fill="#344b24", width=thickness+max(1, round(radius*.17)), joint="curve")
    draw.line(curve, fill="#91aa51", width=thickness, joint="curve")
    draw.line([(x-thickness//4, y) for x, y in curve],
              fill="#c6d57c", width=max(1, thickness//4))

    def disc(x, y, rx, ry, fill):
        bbox = (round(x-rx), round(y-ry), round(x+rx), round(y+ry))
        draw.ellipse(bbox, fill=fill)

    disc(root_x, root_y, thickness*.55, thickness*.41, "#91aa51")
    disc(head_x, head_y, radius, radius, "#48632c")
    disc(head_x, head_y, .89*radius, .89*radius, "#a8bc63")
    if openness > .08:
        eye_y = head_y - radius*.06
        pupil_x = head_x + look_x*.85*radius
        pupil_y = eye_y + look_y*.7*radius*openness
        disc(head_x, eye_y, .75*radius, .77*radius*openness, "#fcf4d0")
        disc(pupil_x, pupil_y, .43*radius, .46*radius*openness, "#375333")
        disc(pupil_x, pupil_y, .36*radius, .39*radius*openness, accent)
        disc(pupil_x, pupil_y, .24*radius, .26*radius*openness, "#172624")
        disc(pupil_x-.10*radius, pupil_y-.13*radius*openness,
             .11*radius, .11*radius*openness, "#fffdeb")
    else:
        draw.arc((round(head_x-radius*.64), round(head_y-radius*.15),
                  round(head_x+radius*.64), round(head_y+radius*.26)),
                 10, 170, fill="#334521", width=max(1, round(radius*.12)))
    return image


def eye_image(size, style, look_x, look_y, openness, accent, height_percent, facing=1, elapsed=0):
    if style == "Schneckenaugen":
        return snail_eye(size, look_x, look_y, openness, accent, height_percent, facing)

    width, height = size
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    cx, cy = (width-1)/2, (height-1)/2
    lady = style == "Lady-Like"
    unit = width / (2.46 if lady else 2.08)
    if unit < 1 or height < 2:
        draw.point((cx, cy), fill=accent)
        return image

    mordor = style == "Mordor"
    cat = style == "Katzenaugen"
    slit_pupil = cat or mordor
    organic = slit_pupil or lady or style == "Echt"
    eye_height = (height - 1) * height_percent / 100
    vertical = eye_height / (1.24 if mordor else 1.13 if lady else .96 if organic else 1.24)
    if organic:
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
    if organic:
        # Almond-shaped eyelids clip the iris as the eye closes.
        profile = [(x/12, (1-(x/12)**2)**(.72 if slit_pupil else 1)) for x in range(-12, 13)]
        lift = .12 if lady else 0
        top = [(x, (-.53-lift*facing*x)*curve*openness) for x, curve in profile]
        bottom = [(x, (.43-lift*facing*x)*curve*openness) for x, curve in reversed(profile)]
        contour = [xy(x, y) for x, y in top+bottom]
        aperture.polygon(contour, fill=255)
        draw.polygon(contour, fill="#481008" if mordor else "#867436" if cat else "#fff0ed" if lady else "#e7d8ca")
        draw.line([xy(x, y+0.07*openness) for x, y in top],
                  fill="#bf3420" if mordor else "#c6a657" if cat else "#d69aa9" if lady else "#b79284",
                  width=max(1, round(.10*unit)))
        outer_iris = "#961808" if mordor else "#5a441e" if cat else "#263544"
        disc(detail, look_x, look_y, .53 if slit_pupil else .45, outer_iris)
        disc(detail, look_x, look_y, .49 if slit_pupil else .41, accent)
        for index in range(36):
            angle = math.tau * index/36
            start = .24 + .03*(index % 3)
            end = (.46 if slit_pupil else .38) - .015*(index % 4)
            if mordor:
                end += .023 * math.sin(9*elapsed + index*1.7)
                filament = "#ffdd71" if index % 2 else "#ef4e10"
            elif cat:
                filament = "#8c6127" if index % 2 else "#fff29c"
            elif lady:
                filament = "#714e9b" if index % 2 else "#e4c9ff"
            else:
                filament = "#386362" if index % 2 else "#9be7cf"
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            detail.line((iris_xy(look_x+start*cos_a, look_y+start*sin_a),
                         iris_xy(look_x+end*cos_a, look_y+end*sin_a)),
                        fill=filament)
        if slit_pupil:
            slit = ((0, -.45), (.064, -.24), (.085, 0), (.064, .24),
                    (0, .45), (-.064, .24), (-.085, 0), (-.064, -.24))
            detail.polygon([iris_xy(look_x+x, look_y+y) for x, y in slit], fill="#0c1012")
        else:
            disc(detail, look_x, look_y, .22, "#0b1118")
        if not mordor:
            disc(detail, look_x-.13, look_y-.15, .09, "#fff9ec")
            disc(detail, look_x+.12, look_y+.10, .036, "#c8e8ec")

    elif style == "Roboter":
        housing = ((-.96, -.31), (-.65, -.62), (.65, -.62), (.96, -.31),
                   (.96, .31), (.65, .62), (-.65, .62), (-.96, .31))
        draw.polygon([xy(x, y) for x, y in housing], fill="#142137", outline="#426078")
        for x in (-.77, .77):
            draw.line((xy(x, -.12), xy(x, .12)), fill="#66869e",
                      width=max(1, round(.045*unit)))
        # Mechanical shutters close the opening around a moving LED matrix.
        visor = ((-.68, -.42), (.68, -.42), (.83, -.23), (.83, .23),
                 (.68, .42), (-.68, .42), (-.83, .23), (-.83, -.23))
        slot = [xy(x, y*openness) for x, y in visor]
        draw.polygon(slot, fill="#080f21")
        aperture.polygon(slot, fill=255)
        for row in range(-1, 2):
            for col in range(-2, 3):
                x, y = look_x + col*.16, look_y + row*.17
                inset = .048
                detail.rectangle((*iris_xy(x-inset, y-inset), *iris_xy(x+inset, y+inset)),
                                 fill=accent if row == 0 or abs(col) < 2 else "#286783")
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
    if mordor:
        # Flickering tongues follow the upper lid as it closes.
        for index in range(2, len(top)-2, 2):
            x, y = top[index]
            _, curve = profile[index]
            rise = curve * openness * (.08 + .08 * (1 + math.sin(7*elapsed + index*1.2))/2)
            draw.polygon([xy(x-.10, y+.018), xy(x+.055, y-rise), xy(x+.09, y+.025)],
                         fill="#ab260b" if index % 4 else "#e75310")
        draw.line([xy(x, y) for x, y in top], fill="#ff721b", width=max(1, round(.044*unit)))
    elif lady:
        ink = "#452039"
        upper = [xy(x, y) for x, y in top]
        liner = max(1, round(.085*unit))
        draw.line(upper, fill=ink, width=liner)
        # The outer corner and lashes are mirrored for paired eyes.
        draw.polygon([xy(facing*x, y) for x, y in (
            (.81, -.12*openness), (1.18, -.19), (1.01, .025), (.83, .035)
        )], fill=ink)
        for x, length in ((.42, .16), (.59, .20), (.74, .22), (.87, .21)):
            y = (-.53-lift*x)*(1-x*x)*openness
            draw.line((xy(facing*x, y), xy(facing*(x+.10), y-length)),
                      fill=ink, width=max(1, round(.05*unit)))
    elif organic:
        draw.line([xy(x, y) for x, y in top], fill="#674928" if cat else "#62464c",
                  width=max(1, round(.045*unit)))
    return image


def eyes(tile, window, settings, context):
    elapsed = context.elapsed
    samples = context.samples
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
    style = settings["style"]
    color = eye_color(settings)
    eye = eye_image((width, view_height), style, *pose, color, height_percent,
                    facing=0 if count == 1 and style == "Schneckenaugen" else 1, elapsed=elapsed)
    layer = Image.new("RGBA", (view_width, view_height))
    for position in positions:
        if style in ("Lady-Like", "Schneckenaugen") and position < .5:
            fitted_eye = eye_image((width, view_height), style, *pose, color, height_percent, facing=-1)
        else:
            fitted_eye = eye
        layer.paste(fitted_eye, (round(position*view_width - width/2), 0))
    layer = downsample(layer, tile.size, context.resample)
    composite(tile, layer)


EYES = Module(
    Window("eyes", "eyes", 0, 0, SIZE, SIZE, visible=False),
    {
        "style": Field("Style", "Echt", ("Echt", "Künstlich", "Katzenaugen", "Roboter", "Lady-Like", "Mordor", "Schneckenaugen")),
        "count": Field("Eye count", "2", ("1", "2")),
        "eye_height": Field("Eye height (0 = automatic)", 0, bounds=(0, 100), unit="%"),
        "blink": Field("Blink", True),
        "movement": Field("Random gaze", True),
        "antialias": ANTIALIAS,
        "color": color_field("Iris / accent", "auto"),
        "background": BACKGROUND,
    },
    eyes,
    alpha_colors=True,
    editor_color=lambda settings, key: eye_color(settings) if key == "color" else rgba_color(settings[key]),
)
