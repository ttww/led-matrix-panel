"""Segment and split-flap styling for numeric clock labels."""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

HORIZONTAL = ((3, 0), (17, 0), (20, 2), (17, 5), (3, 5), (0, 2))
VERTICAL = ((0, 3), (2, 0), (5, 3), (5, 13), (2, 16), (0, 13))
SEGMENTS = (
    (HORIZONTAL, 2, 0), (VERTICAL, 19, 3), (VERTICAL, 19, 23),
    (HORIZONTAL, 2, 37), (VERTICAL, 0, 23), (VERTICAL, 0, 3),
    (HORIZONTAL, 2, 19),
)
DIGITS = ("012345", "12", "01643", "01236", "5612",
          "05623", "054326", "012", "0123456", "012356")
GLYPHS = "0123456789:"


@lru_cache(maxsize=64)
def digital_face(label, style, color, size):
    width = sum(11 if char == ":" else 27 for char in label) - 2
    height = 50 if style == "Flip" else 43
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    face = ImageFont.load_default(size=34) if style == "Flip" else None
    x = 0

    for char in label:
        if char == ":":
            for y in (16, 29):
                draw.rectangle((x+3, y, x+6, y+3), fill=color)
            x += 11
            continue
        if style == "Segment":
            enabled = DIGITS[int(char)]
            for index, (shape, dx, dy) in enumerate(SEGMENTS):
                fill = color if str(index) in enabled else "#24130d"
                draw.polygon([(x+dx+px, dy+py) for px, py in shape], fill=fill)
        else:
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
