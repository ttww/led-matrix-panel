"""Illustrated seasonal scenes with independently animated details."""

from functools import lru_cache
from math import cos, sin, tau
from pathlib import Path
from random import Random

from PIL import Image, ImageColor, ImageDraw

from ..layer_types import BACKGROUND, Field, Module
from ..layout import SIZE, Window
from .retro_runner import RUNNER_STYLE, retro_runner, runner_sky


def sky(top, horizon, seed=None):
    image = Image.new("RGB", (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    start, end = ImageColor.getrgb(top), ImageColor.getrgb(horizon)
    for y in range(SIZE):
        color = tuple(a + (b - a) * (y // 4) * 4 // SIZE for a, b in zip(start, end))
        draw.line((0, y, SIZE - 1, y), fill=color)
    if seed is not None:
        rng = Random(seed)
        for _ in range(52):
            draw.point((rng.randrange(SIZE), rng.randrange(78)),
                       fill=rng.choice(("#575d85", "#969ac0", "#e7d4be")))
    return image, draw


def sparkle(draw, x, y, radius, color):
    draw.polygon(((x, y-radius), (x+1, y-1), (x+radius, y), (x+1, y+1),
                  (x, y+radius), (x-1, y+1), (x-radius, y), (x-1, y-1)), fill=color)


def fir(draw, x, y, height, snow=False, color="#143e44"):
    width = height // 4
    draw.rectangle((x-1, y+height-5, x+2, y+height+2), fill="#392f47")
    for offset in (0, height//5, height*2//5):
        top = y + offset
        draw.polygon(((x, top), (x-width-offset//5, top+height//2),
                      (x, top+height//2-3), (x+width+offset//5, top+height//2)), fill=color)
        if snow:
            draw.polygon(((x, top+2), (x-width+3-offset//5, top+height//2-3),
                          (x-2, top+height//2-9), (x+3, top+height//2-7)), fill="#8fc8d5")


def christmas_art():
    image, draw = sky("#0d1639", "#3b7d99", 13)
    draw.ellipse((87, 11, 104, 28), fill="#f3e7d2")
    draw.polygon(((0, 68), (29, 34), (46, 55), (63, 43), (100, 79), (127, 58),
                  (127, 102), (0, 102)), fill="#395984")
    draw.polygon(((16, 49), (29, 34), (43, 52), (33, 48), (28, 54), (25, 45)), fill="#8db7ce")
    for x, y, height in ((7, 62, 33), (17, 74, 22), (103, 60, 33), (121, 51, 48), (113, 75, 23)):
        fir(draw, x, y, height, color="#24536c")
    draw.polygon(((0, 95), (24, 90), (50, 93), (89, 85), (127, 95), (127, 127),
                  (0, 127)), fill="#a2c9dc")
    draw.polygon(((0, 109), (36, 112), (75, 99), (105, 97), (83, 112), (127, 116),
                  (127, 127), (0, 127)), fill="#d2e8e9")
    draw.polygon(((75, 98), (83, 98), (75, 107), (70, 114), (87, 127), (58, 127),
                  (59, 118)), fill="#edd4b3")
    draw.rectangle((65, 78, 105, 99), fill="#713f4a")
    draw.rectangle((94, 62, 99, 76), fill="#955852")
    draw.rectangle((92, 61, 100, 63), fill="#bddae5")
    for y in (83, 88, 93, 98):
        draw.line((66, y, 104, y), fill="#9d6057")
    draw.polygon(((58, 80), (82, 57), (111, 80), (105, 83), (60, 83)), fill="#392f4c")
    draw.polygon(((56, 78), (81, 55), (113, 78), (109, 81), (83, 63), (61, 81)), fill="#e1eeec")
    draw.rectangle((76, 86, 85, 100), fill="#4a3246")
    draw.rectangle((78, 89, 83, 94), fill="#eeb578")
    draw.rectangle((92, 85, 101, 94), fill="#402b45")
    fir(draw, 31, 48, 62, snow=True)
    sparkle(draw, 31, 47, 5, "#ffda85")
    draw.polygon(((14, 108), (36, 105), (56, 110), (27, 115)), fill="#92bbd7")
    return image


def snowflakes():
    rng = Random(53)
    return tuple((rng.randrange(SIZE), rng.randrange(SIZE), rng.randint(4, 12),
                  2 if index % 5 == 0 else 1) for index in range(42))


SNOW = snowflakes()


def christmas(draw, time):
    for index, (x, y) in enumerate(((26, 68), (37, 73), (22, 82), (41, 88), (30, 93), (18, 98), (45, 99))):
        color = ("#d55979", "#ffcb75", "#63cebb")[index % 3]
        draw.rectangle((x, y, x+1, y+1), fill=color)
        if sin(time * 2.8 + index * 1.8) > 0.1:
            draw.point((x, y), fill="#fff1ba")
    draw.rectangle((93, 86, 100, 93), fill="#ffc676" if sin(time * 2.1) > -0.5 else "#e89a5f")
    draw.line((96, 86, 96, 93), fill="#8d554a")
    draw.line((93, 89, 100, 89), fill="#8d554a")
    for x, y, velocity, size in SNOW:
        x = round((x + 3 * sin(time * 0.8 + y)) % SIZE)
        y = round((y + time * velocity) % SIZE)
        draw.rectangle((x, y, x+size-1, y+size-1), fill="#ecf1f1" if size > 1 else "#a5c9dd")


def flower(draw, x, y, petal, center, size=1):
    draw.rectangle((x-size, y-2*size, x+size, y+2*size), fill=petal)
    draw.rectangle((x-2*size, y-size, x+2*size, y+size), fill=petal)
    draw.rectangle((x, y, x+size-1, y+size-1), fill=center)


def easter_art():
    image, draw = sky("#5594c0", "#ffccad")
    draw.ellipse((87, 14, 112, 39), fill="#ffe5ae")
    for x, y in ((14, 32), (56, 19), (100, 46)):
        draw.polygon(((x-12, y+3), (x-6, y+3), (x-3, y), (x+4, y),
                      (x+9, y+3), (x+17, y+4), (x+17, y+6), (x-12, y+6)), fill="#ffe6cb")
    draw.polygon(((0, 67), (24, 56), (48, 57), (78, 68), (107, 54), (127, 55),
                  (127, 127), (0, 127)), fill="#69a47c")
    draw.polygon(((0, 82), (29, 75), (59, 79), (94, 71), (127, 75), (127, 127),
                  (0, 127)), fill="#3c785d")
    draw.ellipse((15, 105, 119, 124), fill="#31574d")
    # Large shapes keep the rabbit and painted eggs legible on a physical panel.
    draw.ellipse((31, 71, 79, 116), fill="#936c83")
    draw.ellipse((35, 73, 78, 113), fill="#eadace")
    draw.ellipse((46, 88, 75, 111), fill="#faf0db")
    draw.ellipse((18, 86, 39, 105), fill="#fff1da")
    draw.ellipse((33, 103, 59, 116), fill="#cfa8a7")
    draw.ellipse((54, 105, 81, 116), fill="#d7b4af")
    for x, y, width, height in ((37, 25, 19, 43), (55, 18, 18, 50)):
        draw.ellipse((x, y, x+width, y+height), fill="#fae8d1")
        draw.ellipse((x+5, y+5, x+width-4, y+height-5), fill="#d68b99")
    draw.ellipse((33, 48, 82, 91), fill="#f7e5d4")
    draw.ellipse((36, 54, 80, 90), fill="#ffefdb")
    draw.ellipse((42, 75, 49, 79), fill="#eda3a7")
    draw.ellipse((67, 75, 74, 79), fill="#eda3a7")
    draw.polygon(((54, 73), (61, 73), (58, 77)), fill="#a95075")
    draw.line(((54, 79), (58, 81), (62, 79)), fill="#906378")
    for x, y, color, stripe in ((15, 95, "#a17bd1", "#ebafd8"),
                                (94, 85, "#ee958d", "#ffe4a3"),
                                (108, 99, "#67c7c1", "#eff0b9"),
                                (85, 102, "#e5ba60", "#fff0bc")):
        draw.ellipse((x, y, x+16, y+21), fill=color)
        draw.line(((x+2, y+10), (x+5, y+7), (x+8, y+10), (x+11, y+7), (x+14, y+10)),
                  fill=stripe, width=2)
        for dx in (4, 8, 12):
            draw.point((x+dx, y+15), fill=stripe)
    for x, y in ((8, 92), (30, 85), (89, 77), (121, 88), (7, 119), (119, 121), (52, 121)):
        flower(draw, x, y, "#f5b5bb", "#ffe295")
    return image


def butterfly(draw, x, y, time, wings, edge):
    width = 2 + round(5 * abs(sin(time * 9)))
    for side in (-1, 1):
        draw.polygon(((x, y), (x+side*width, y-5), (x+side*(width+1), y-3),
                      (x+side*width, y+2), (x+side*(width-1), y+4)),
                     fill=wings, outline=edge)
        draw.point((x+side*(width-1), y-2), fill="#fff2b6")
    draw.line((x, y-3, x, y+4), fill=edge)


def easter(draw, time):
    for x in (47, 65):
        if (time + 0.8) % 4.7 < 0.19:
            draw.line((x-2, 68, x+2, 68), fill="#583e60")
        else:
            draw.ellipse((x-2, 65, x+2, 72), fill="#493549")
            draw.point((x-1, 66), fill="#ffffff")
    butterfly(draw, round(102 + 13*cos(time*0.9)), round(54 + 8*sin(time*1.6)),
              time, "#fff095", "#975b85")


def spring_art():
    image, draw = sky("#48728e", "#f0acac")
    draw.ellipse((84, 23, 105, 44), fill="#ffdeae")
    draw.polygon(((0, 65), (23, 47), (46, 66), (64, 56), (91, 67),
                  (113, 53), (127, 58), (127, 95), (0, 95)), fill="#55798a")
    draw.polygon(((0, 74), (127, 73), (127, 127), (0, 127)), fill="#27616b")
    draw.polygon(((0, 78), (25, 74), (57, 78), (36, 90), (22, 105), (0, 114)), fill="#426d55")
    draw.polygon(((127, 75), (91, 77), (78, 81), (99, 88), (103, 101),
                  (115, 113), (127, 116)), fill="#577c57")
    draw.polygon(((79, 86), (96, 86), (91, 91), (85, 94), (73, 92)), fill="#508685")
    # The stone footbridge spans the stream below the blossom canopy.
    draw.line(((28, 92), (42, 82), (54, 77), (67, 77), (83, 83), (100, 92)),
              fill="#324c56", width=8)
    draw.line(((28, 89), (42, 79), (54, 74), (67, 74), (83, 80), (100, 89)),
              fill="#cda494", width=3)
    for x, y in ((37, 84), (47, 77), (60, 75), (74, 78), (87, 84)):
        draw.line((x, y, x, y+4), fill="#8d6a71")
    draw.polygon(((0, 105), (7, 79), (8, 50), (22, 30), (39, 19), (63, 8),
                  (70, 10), (39, 25), (25, 40), (17, 57), (16, 84), (21, 100)), fill="#3f354c")
    draw.line(((11, 74), (12, 49), (21, 39), (46, 31), (73, 31), (95, 21)),
              fill="#654456", width=4)
    draw.line(((28, 31), (22, 20), (12, 11)), fill="#624458", width=4)
    for x, y, radius in ((9, 14, 18), (30, 12, 16), (54, 12, 14), (74, 10, 13),
                         (19, 29, 13), (47, 27, 15), (69, 24, 12), (91, 19, 13)):
        draw.ellipse((x-radius, y-radius//2, x+radius, y+radius//2), fill="#a64d78")
        rng = Random(x)
        for _ in range(17):
            dx, dy = rng.randrange(-radius, radius+1), rng.randrange(-radius//2, radius//2+1)
            if dx*dx + 4*dy*dy <= radius*radius:
                flower(draw, x+dx, y+dy, rng.choice(("#ed9ba8", "#db779e", "#ffc9be")), "#ffe1aa")
    for x, y in ((4, 95), (24, 95), (15, 103), (108, 90), (118, 98), (124, 81)):
        flower(draw, x, y, "#d99ab3", "#f6d991")
    return image


def spring(draw, time):
    for index in range(15):
        y = round((index * 17 + time * (6 + index % 4)) % 103) + 10
        x = round((index * 37 + time * 6 + 6*sin(time*2 + index)) % SIZE)
        draw.line((x, y, x+2, y+round(sin(time*4 + index))),
                  fill=("#f7b7bd", "#ffddc6", "#d584a6")[index % 3], width=1)
    for x, y, length in ((56, 96, 12), (38, 107, 10), (68, 109, 15), (27, 120, 21), (83, 121, 12)):
        offset = round(3 * sin(time*1.7 + x))
        draw.line((x+offset, y, x+offset+length, y), fill="#65aaa2")
    butterfly(draw, round(93 + 16*cos(time*0.7)), round(54 + 7*sin(time*1.5)),
              time, "#ffe8a3", "#84496e")


def new_year_art():
    image, draw = sky("#090f2f", "#3a3b72", 21)
    draw.rectangle((0, 96, 127, 127), fill="#161f48")
    for x, y, width in ((0, 82, 12), (13, 74, 11), (25, 83, 12), (38, 64, 14),
                        (53, 78, 10), (64, 84, 11), (76, 70, 15), (92, 78, 11),
                        (104, 65, 9), (114, 81, 14)):
        draw.rectangle((x, y, x+width-1, 96), fill="#12162e")
        draw.line((x, y, x+width-1, y), fill="#656187")
        for wy in range(y+5, 95, 5):
            for wx in range(x+2, x+width-1, 4):
                if (wx*3 + wy) % 7 > 2:
                    draw.rectangle((wx, wy, wx+1, wy+1), fill="#f2bc78" if wx % 3 else "#6dc4cb")
    draw.line((45, 57, 45, 65), fill="#776685")
    draw.line((108, 58, 108, 66), fill="#776685")
    draw.line((0, 97, 127, 97), fill="#705b82")
    return image


FIREWORKS = ((32, 33, 0.65, 28, "#ffbf78", "#fa708d", 18),
             (92, 29, 1.8, 26, "#81f1dc", "#7888ee", 20),
             (62, 47, 3.0, 24, "#f3a5ff", "#c06bd8", 15),
             (102, 52, 4.05, 18, "#ffae91", "#d85978", 14))


def new_year(draw, time):
    for index, (x, y, offset, radius, bright, dim, spokes) in enumerate(FIREWORKS):
        age = (time - offset) % 5.2
        if age > 4.55:
            position = (age - 4.55) / 0.65
            height = round(79 - (79-y) * position)
            draw.line((x, height, x, height+4), fill=dim)
            draw.point((x, height), fill="#fff3cd")
        elif age < 1.72:
            progress = age / 1.72
            distance = radius * (1 - (1-progress)**2)
            for spoke in range(spokes):
                angle = tau*spoke/spokes + index
                length = distance * (0.74 + 0.26 * (spoke % 3)/2)
                dx, dy = cos(angle)*length, sin(angle)*length
                fall = 7 * progress**2
                draw.line(((round(x+dx*0.76), round(y+dy*0.76+fall)),
                           (round(x+dx), round(y+dy+fall))), fill=dim)
                if progress < 0.83 or spoke % 3 == 0:
                    draw.point((round(x+dx), round(y+dy+fall)), fill=bright)
            if age < 0.28:
                sparkle(draw, x, y, 4, "#fff3cd")
            for row in range(5):
                rx = x + round(6*sin(time*6 + row*2))
                ry = 101 + row * 5 + index % 3
                width = round(2 + distance * (0.24 if row % 2 else 0.43))
                draw.line((rx-width, ry, rx+width, ry), fill=dim if row < 2 else "#504475")


def halloween_art():
    image, draw = sky("#1c1438", "#694274", 8)
    draw.ellipse((12, 11, 52, 51), fill="#9b6887")
    draw.ellipse((15, 13, 48, 46), fill="#f5cf9f")
    draw.ellipse((21, 21, 28, 25), fill="#e7ae94")
    draw.ellipse((35, 32, 42, 35), fill="#e7ae94")
    draw.polygon(((0, 91), (27, 80), (54, 88), (84, 76), (127, 82), (127, 127),
                  (0, 127)), fill="#352344")
    draw.polygon(((107, 90), (110, 63), (104, 46), (89, 35), (86, 25), (94, 33),
                  (108, 39), (115, 49), (121, 34), (127, 27), (124, 44), (118, 59),
                  (121, 90)), fill="#272039")
    draw.line(((109, 49), (115, 24), (109, 15)), fill="#272039", width=3)
    draw.line(((92, 35), (78, 37), (72, 32)), fill="#272039", width=2)
    draw.line(((116, 87), (115, 70), (117, 61)), fill="#765068", width=2)
    draw.ellipse((10, 102, 118, 123), fill="#271c38")
    for x, y, width, height in ((7, 98, 21, 17), (101, 101, 21, 17)):
        draw.line((x+width//2, y-4, x+width//2, y+2), fill="#b39863", width=2)
        draw.ellipse((x, y, x+width, y+height), fill="#a64a59")
        draw.ellipse((x+5, y+1, x+width-6, y+height-2), fill="#e47852")
    draw.polygon(((57, 62), (60, 49), (68, 45), (75, 48), (66, 53), (65, 65)),
                 fill="#94704d")
    draw.line(((62, 60), (64, 50), (70, 48)), fill="#d5aa60", width=2)
    draw.ellipse((26, 58, 102, 116), fill="#8e3b57")
    for box, color in (((28, 58, 81, 113), "#d95447"), ((51, 58, 101, 113), "#e06443"),
                       ((36, 56, 72, 114), "#f18545"), ((55, 56, 91, 114), "#f49049"),
                       ((46, 57, 81, 115), "#ffad58")):
        draw.ellipse(box, fill=color)
    draw.arc((31, 62, 58, 108), 96, 246, fill="#ffbb65", width=2)
    draw.arc((49, 59, 82, 109), 189, 271, fill="#ffdb83", width=2)
    return image


PUMPKIN_CARVING = (
    ((37, 80), (49, 68), (57, 82)),
    ((71, 82), (80, 68), (92, 80)),
    ((60, 87), (64, 81), (69, 87)),
    ((37, 88), (48, 94), (55, 93), (55, 99), (62, 99), (62, 94), (74, 94),
     (74, 99), (81, 98), (81, 93), (92, 88), (87, 100), (77, 106), (65, 108),
     (51, 104), (43, 98)),
)


def halloween(draw, time):
    glow = 0.55 + 0.26*sin(time*8) + 0.16*sin(time*13)
    color = (255, round(137+91*glow), round(62+51*glow))
    for carving in PUMPKIN_CARVING:
        draw.polygon(carving, fill=color, outline="#893b4f", width=2)
    for index in range(3):
        x = round((time * (15 + index*4) + 45*index) % 154) - 13
        y = round(20 + index*8 + 5*sin(time*3 + index))
        lift = 4 + round(4*sin(time*14 + index))
        draw.polygon(((x-8, y-lift), (x-4, y-3), (x-1, y-2), (x-1, y-4),
                      (x+1, y-2), (x+3, y-4), (x+3, y-2), (x+7, y-4),
                      (x+9, y-lift), (x+6, y+1), (x+2, y+2), (x, y+4),
                      (x-3, y+1), (x-6, y+2)), fill="#2a203a")


IMAGE_SCENES = {
    "Weihnachtsmannschlitten": "santa-sleigh.png",
    "Weihnachtszimmer": "christmas-room.png",
}


def image_art(style):
    path = Path(__file__).resolve().parents[1] / "artwork" / IMAGE_SCENES[style]
    with Image.open(path) as image:
        return image.convert("RGB").resize((SIZE, SIZE), Image.Resampling.BOX)


def sleigh_snow(draw, time):
    for x, y, velocity, size in SNOW:
        x = round((x + time * 2 + 2*sin(time + y)) % SIZE)
        y = round((y + time * velocity) % SIZE)
        draw.rectangle((x, y, x+size-1, y+size-1), fill="#dceaff")


@lru_cache(maxsize=1)
def tree_lights():
    """Cache the small, soft halo around each bulb in the native 128 px artwork."""
    image = artwork("Weihnachtszimmer")
    centers = ((102, 23), (95, 26), (90, 29), (89, 42), (110, 42),
               (95, 46), (102, 46), (113, 59), (105, 63), (82, 68),
               (92, 68), (72, 76), (121, 79), (117, 82), (98, 84),
               (108, 87), (91, 88), (83, 91))
    return tuple(
        tuple((x+dx, y+dy, image.getpixel((x+dx, y+dy)), (1-distance/9)**2)
              for dx in range(-2, 3) for dy in range(-2, 3)
              if (distance := dx*dx + dy*dy) < 9)
        for x, y in centers
    )


@lru_cache(maxsize=1)
def window_glass():
    """Trace the exposed glass inside the curtains on the 128 px room artwork."""
    mask = Image.new("1", (SIZE, SIZE))
    draw = ImageDraw.Draw(mask)
    for pane in (
        ((43, 13), (53, 13), (53, 29), (40, 29), (42, 21)),
        ((58, 14), (64, 14), (65, 21), (67, 29), (58, 29)),
        ((39, 34), (53, 34), (53, 61), (39, 61), (36, 44)),
        ((58, 34), (68, 34), (71, 45), (68, 61), (58, 61)),
    ):
        draw.polygon(pane, fill=1)
    return mask


def christmas_room(draw, time):
    # Animate the bulbs individually and leave the room lighting in the artwork.
    for index, halo in enumerate(tree_lights()):
        pulse = -0.12 + 0.23*sin(time * 2.4 + index * 2.4)
        for x, y, color, weight in halo:
            brightness = 1 + pulse * weight
            draw.point((x, y), fill=tuple(min(255, round(value * brightness)) for value in color))
    glass = window_glass()
    for x, y, velocity, size in SNOW[:20]:
        x = 43 + round((x + 2*sin(time + y)) % 29)
        y = 13 + round((y + time * velocity * 0.45) % 49)
        if glass.getpixel((x, y)):
            draw.point((x, y), fill="#c7dbef")


SCENES = {
    "Weihnachten": (christmas_art, christmas),
    "Ostern": (easter_art, easter),
    "Frühling": (spring_art, spring),
    "Silvester": (new_year_art, new_year),
    "Halloween": (halloween_art, halloween),
    "Weihnachtsmannschlitten": (lambda: image_art("Weihnachtsmannschlitten"), sleigh_snow),
    "Weihnachtszimmer": (lambda: image_art("Weihnachtszimmer"), christmas_room),
    RUNNER_STYLE: (runner_sky, retro_runner),
}


@lru_cache(maxsize=len(SCENES))
def artwork(style):
    return SCENES[style][0]()


def contrast_curve():
    # Deepen shadows and lift midtones while keeping detail near the extremes.
    stops = ((0, 0), (24, 10), (64, 37), (110, 95), (150, 164),
             (195, 221), (230, 246), (255, 255))
    return tuple(round(low + (high-low) * (value-start)/(end-start))
                 for (start, low), (end, high) in zip(stops, stops[1:])
                 for value in range(start, end)) + (255,)


SCENE_CONTRAST = contrast_curve() * 3


def seasonal(tile, window, settings, context):
    style = settings["style"]
    time = context.elapsed * settings["speed"] / 100 if settings["animate"] else 0
    scene = artwork(style).copy()
    SCENES[style][1](ImageDraw.Draw(scene), time)
    if style not in IMAGE_SCENES:
        scene = scene.point(SCENE_CONTRAST)
    side = min(tile.size)
    if side != SIZE:
        scene = scene.resize((side, side), Image.Resampling.NEAREST)
    tile.paste(scene, ((tile.width-side)//2, (tile.height-side)//2))


SEASONAL = Module(
    Window("saisonmotive", "seasonal", 0, 0, SIZE, SIZE, visible=False),
    {
        "style": Field("Style", "Weihnachten", tuple(SCENES)),
        "animate": Field("Animation", True),
        "speed": Field("Animation speed", 100, bounds=(25, 200), unit="%"),
        "background": BACKGROUND,
    },
    seasonal,
)
