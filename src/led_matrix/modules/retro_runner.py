"""Looping pixel-art runner with an original fox and parallax scenery."""

from math import cos, sin, tau

from PIL import Image, ImageDraw

from ..layout import SIZE

LOOP_SECONDS = 8
GROUND = 104
RUNNER_STYLE = "Retro Runner"


def runner_sky():
    image = Image.new("RGB", (SIZE, SIZE), "#164481")
    draw = ImageDraw.Draw(image)
    for y, color in ((24, "#235b98"), (42, "#3284ab"), (62, "#59b6bd"),
                     (79, "#85d1ba")):
        draw.rectangle((0, y, 127, 127), fill=color)
    draw.ellipse((91, 13, 114, 36), fill="#ffce88")
    draw.rectangle((92, 29, 113, 30), fill="#235b98")
    draw.rectangle((95, 34, 110, 34), fill="#235b98")
    return image


def hills(draw, offset):
    for x, peak in ((12, 65), (53, 56), (100, 68), (125, 62)):
        x += offset
        draw.polygon(((x-36, 100), (x-16, peak+8), (x-7, peak), (x+7, peak),
                      (x+17, peak+8), (x+36, 100)), fill="#427ba1")
        draw.polygon(((x-24, 99), (x-9, peak+9), (x-4, peak+4), (x+3, peak+4),
                      (x+12, peak+10), (x+19, 99)), fill="#579fba")
    for x, y, width in ((9, 28, 20), (75, 43, 26)):
        x += offset
        draw.polygon(((x, y+5), (x+4, y+3), (x+8, y+3), (x+11, y),
                      (x+17, y), (x+20, y+4), (x+width+4, y+4),
                      (x+width+4, y+7), (x, y+7)), fill="#c6e8df")


def pipe(draw, x, top, color, light, shade):
    draw.rectangle((x+3, top+6, x+16, GROUND-1), fill=shade)
    draw.rectangle((x+4, top+6, x+13, GROUND-1), fill=color)
    draw.rectangle((x+5, top+7, x+6, GROUND-1), fill=light)
    draw.rounded_rectangle((x, top, x+19, top+7), radius=3, fill=color, outline=shade)
    draw.line((x+3, top+2, x+15, top+2), fill=light)
    draw.line((x+6, top+11, x+13, top+11), fill=shade)


def garden(draw, offset):
    for x, height in ((3, 10), (29, 14), (75, 13), (127, 12), (202, 15), (238, 9)):
        x += offset
        draw.ellipse((x-19, GROUND-height, x+20, GROUND+height), fill="#226b72")
        draw.ellipse((x-12, GROUND-height, x+8, GROUND+height), fill="#318f80")
    for x, top, colors in (
        (82, 77, ("#54c398", "#aff5b0", "#245779")),
        (144, 85, ("#a574bd", "#e7abe0", "#583770")),
        (214, 72, ("#d18356", "#ffd182", "#744e66")),
    ):
        pipe(draw, x+offset, top, *colors)
    for x, y in ((57, 92), (118, 97), (182, 91), (244, 94)):
        x += offset
        draw.line((x, y, x, GROUND), fill="#c3e8ad")
        draw.ellipse((x-4, y-3, x+4, y+3), fill="#e2a2a3")
        draw.point((x, y), fill="#fff1a7")


def scroll(draw, painter, period, offset):
    x = -(offset % period)
    for origin in range(x-period, SIZE+32, period):
        painter(draw, origin)


def fox(draw, time):
    phase = tau * 2.5 * time
    hop = max(0, 1 - abs((time % 4) - 2.6) / 0.38)
    y = 81 - round((1 - (1-hop)**2)*15 + abs(sin(phase))*2)
    x = 33
    ink = "#222847"
    draw.ellipse((x-10, 102, x+13, 105), fill="#20595f")
    tip = round(3*sin(phase))
    draw.polygon(((x-1, y+16), (x-10, y+18), (x-18, y+13+tip),
                  (x-20, y+6+tip), (x-12, y+7+tip), (x-5, y+12), (x+1, y+10)),
                 fill="#dd8243", outline=ink)
    draw.polygon(((x-18, y+7+tip), (x-12, y+8+tip), (x-13, y+14+tip),
                  (x-16, y+13+tip)), fill="#ffebae")

    stride = round(8*cos(phase))
    for reach, lift, color in ((-stride, max(0, -round(5*sin(phase))), "#477695"),
                               (stride, max(0, round(5*sin(phase))), "#70c5c6")):
        foot_x, foot_y = x+reach, y+21-lift
        draw.line(((x+2, y+13), (x+reach//2, y+17), (foot_x, foot_y)), fill=ink, width=5)
        draw.line(((x+2, y+13), (x+reach//2, y+17), (foot_x, foot_y)), fill=color, width=3)
        draw.rounded_rectangle((foot_x-2, foot_y-1, foot_x+5, foot_y+1), radius=1, fill=ink)
        draw.line((foot_x+1, foot_y, foot_x+4, foot_y), fill="#ffdc9a")

    draw.ellipse((x-6, y+5, x+9, y+16), fill="#278c99", outline=ink)
    draw.line(((x-2, y+10), (x-8, y+8), (x-15, y+10+tip)), fill="#9d518c", width=4)
    draw.line(((x-2, y+10), (x-8, y+9), (x-15, y+10+tip)), fill="#ec92c4", width=2)
    draw.polygon(((x-6, y+4), (x-4, y-7), (x+2, y-3), (x+8, y-4),
                  (x+12, y-7), (x+13, y+2), (x+18, y+6), (x+12, y+11),
                  (x+4, y+12), (x-2, y+9)), fill="#ffab58", outline=ink)
    draw.polygon(((x+4, y+7), (x+12, y+5), (x+16, y+6), (x+11, y+10),
                  (x+5, y+11)), fill="#fff0bd")
    draw.line((x+10, y+1, x+10, y+4), fill=ink, width=2)
    draw.point((x+16, y+6), fill=ink)
    draw.line((x-2, y+10, x+5, y+11), fill="#d86daf", width=2)
    arm = x+6-stride//2
    draw.line(((x+4, y+12), (arm, y+15)), fill=ink, width=4)
    draw.point((arm, y+15), fill="#ffe2a1")


def retro_runner(draw, time):
    time %= LOOP_SECONDS
    scroll(draw, hills, SIZE, int(time*16))
    scroll(draw, garden, 2*SIZE, int(time*32))
    draw.rectangle((0, GROUND, 127, 127), fill="#744b61")
    draw.rectangle((0, GROUND, 127, 107), fill="#3ba980")
    draw.line((0, GROUND, 127, GROUND), fill="#9ee6ad")
    for x in range(-int(time*32)%16-16, SIZE, 16):
        draw.polygon(((x, 112), (x+11, 112), (x+8, 118), (x-3, 118)), fill="#ab705a")
        draw.line((x-2, 120, x+9, 120), fill="#523b59")
    fox(draw, time)
