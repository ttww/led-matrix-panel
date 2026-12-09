"""Segment and split-flap styling for numeric clock labels."""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

# Segment bounds are half-open so neighboring bars never share pixels.
SEGMENTS = (
    (4, 0, 12, 3), (13, 4, 16, 12), (13, 16, 16, 24),
    (4, 25, 12, 28), (0, 16, 3, 24), (0, 4, 3, 12),
    (4, 13, 12, 15),
)
DIGITS = ("012345", "12", "01643", "01236", "5612",
          "05623", "054326", "012", "0123456", "012356")
GLYPHS = "0123456789:"


def segment_face(label, color, size):
    width = sum(8 if char == ":" else 19 for char in label)
    if label[-1] != ":":
        width -= 3
    height = 28
    scale = min(size[0] / width, size[1] / height, 1.5)
    image = Image.new("RGBA", (max(1, round(width * scale)), max(1, round(height * scale))))
    draw = ImageDraw.Draw(image)

    def bar(x0, y0, x1, y1, fill):
        left, top, right, bottom = (round(edge * scale) for edge in (x0, y0, x1, y1))
        if left < right and top < bottom:
            draw.rectangle((left, top, right-1, bottom-1), fill=fill)

    x = 0
    for char in label:
        if char == ":":
            for y in (8, 17):
                bar(x+1, y, x+4, y+3, color)
            x += 8
            continue
        enabled = DIGITS[int(char)]
        for index, (left, top, right, bottom) in enumerate(SEGMENTS):
            fill = color if str(index) in enabled else "#18100c"
            bar(x+left, top, x+right, bottom, fill)
        x += 19

    return image


@lru_cache(maxsize=64)
def digital_face(label, style, color, size):
    if style == "Segment":
        return segment_face(label, color, size)

    width = sum(11 if char == ":" else 27 for char in label) - 2
    height = 50
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    face = ImageFont.load_default(size=34)
    x = 0

    for char in label:
        if char == ":":
            for y in (16, 29):
                draw.rectangle((x+3, y, x+6, y+3), fill=color)
            x += 11
            continue
        draw.rounded_rectangle((x, 0, x+24, 49), radius=3,
                               fill="#26313d", outline="#4a5564")
        draw.rounded_rectangle((x+1, 25, x+23, 48), radius=2, fill="#1b242e")
        left, top, right, bottom = face.getbbox(char, stroke_width=1)
        draw.text((x+12-(left+right)/2, 24.5-(top+bottom)/2), char,
                  font=face, fill=color, stroke_width=1)
        draw.line((x, 24, x+24, 24), fill="#05090d", width=2)
        for hinge in (x, x+22):
            draw.rectangle((hinge, 21, hinge+2, 27), fill="#5a6975")
        x += 27

    scale = min(size[0] / width, size[1] / height, 1)
    output_size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return image.resize(output_size, Image.Resampling.LANCZOS)
