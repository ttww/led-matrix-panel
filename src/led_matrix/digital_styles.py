"""Segment and split-flap styling for numeric clock labels."""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

# Adjacent bevels leave a narrow diagonal gap around each joint.
SEGMENTS = (
    (2.1, 0, 13.9, 3), (13, 2.1, 16, 13.4), (13, 14.6, 16, 25.9),
    (2.1, 25, 13.9, 28), (0, 14.6, 3, 25.9), (0, 2.1, 3, 13.4),
    (2.1, 12.5, 13.9, 15.5),
)
DIGITS = ("012345", "12", "01643", "01236", "5612",
          "05623", "054326", "012", "0123456", "012356")
GLYPHS = "0123456789:"


def segment_face(label, color, size, inactive):
    width = sum(8 if char == ":" else 19 for char in label) - (3 if label[-1] != ":" else 0)
    sx = size[0] / width
    height = max(1, min(size[1], round(28 * sx)))
    # Draw subpixel tips, then average coverage without ringing at the edges.
    samples = 4
    image = Image.new("RGBA", (size[0] * samples, height * samples))
    draw = ImageDraw.Draw(image)
    sx *= samples
    sy = height * samples / 28

    def shape(points, fill):
        draw.polygon([(round(x * sx), round(y * sy)) for x, y in points], fill=fill)

    def bar(left, top, right, bottom, fill):
        if right-left > bottom-top:
            middle = (top+bottom)/2
            bevel = (bottom-top)/2
            points = ((left, middle), (left+bevel, top), (right-bevel, top),
                      (right, middle), (right-bevel, bottom), (left+bevel, bottom))
        else:
            middle = (left+right)/2
            bevel = (right-left)/2
            points = ((middle, top), (right, top+bevel), (right, bottom-bevel),
                      (middle, bottom), (left, bottom-bevel), (left, top+bevel))
        shape(points, fill)

    x = 0
    for char in label:
        if char == ":":
            for y in (8, 17):
                shape(((x+2, y), (x+5, y), (x+5, y+3), (x+2, y+3)), color)
            x += 8
            continue
        enabled = DIGITS[int(char)]
        for index, (left, top, right, bottom) in enumerate(SEGMENTS):
            fill = color if str(index) in enabled else inactive
            bar(x+left, top, x+right, bottom, fill)
        x += 19

    return image.resize((size[0], height), Image.Resampling.BOX)


@lru_cache(maxsize=64)
def flap_glyph(char, width, height):
    face = ImageFont.load_default(size=64)
    left, top, right, bottom = face.getbbox(char, stroke_width=2)
    mask = Image.new("L", (right-left, bottom-top))
    ImageDraw.Draw(mask).text((-left, -top), char, font=face, fill=255, stroke_width=2)
    return mask.resize((width, height), Image.Resampling.LANCZOS)


def flip_face(label, color, size, upper, lower, seam):
    width = sum(11 if char == ":" else 27 for char in label) - (3 if label[-1] != ":" else 0)
    sx = size[0] / width
    height = max(1, min(size[1], round(44 * sx)))
    image = Image.new("RGBA", (size[0], height))
    draw = ImageDraw.Draw(image)
    middle = height // 2

    x = 0
    for char in label:
        left = round(x * sx)
        if char == ":":
            dot = max(1, min(round(3*sx), round(3*height/44)))
            center = round((x+5) * sx)
            for y in (16, 28):
                top = round(y * height / 44) - dot // 2
                draw.rectangle((center-dot//2, top, center-dot//2+dot-1, top+dot-1), fill=color)
            x += 11
            continue

        right = round((x + 24) * sx)
        x += 27
        if right <= left:
            continue
        card_width = right - left
        radius = min(round(3*sx), card_width // 2, height // 2)
        card_mask = Image.new("L", (card_width, height))
        ImageDraw.Draw(card_mask).rounded_rectangle(
            (0, 0, card_width-1, height-1), radius=radius, fill=255
        )
        card = Image.new("RGBA", card_mask.size, upper)
        if middle:
            card.paste(lower, (0, middle, card_width, height))
            card.paste(seam, (0, middle, card_width, middle+1))
        card.paste((0, 0, 0, 0), (0, 0, card_width, height), card_mask.point(lambda v: 255-v))

        glyph_height = max(1, round(height * .70))
        glyph_width = max(1, min(round(card_width * .66), round(glyph_height * .8)))
        if char == "1":
            glyph_width = max(1, round(glyph_width * .65))
        glyph = Image.new("RGBA", (glyph_width, glyph_height), color)
        mask = flap_glyph(char, glyph_width, glyph_height)
        glyph.putalpha(mask.point(lambda value: value * color[3] // 255))
        card.alpha_composite(glyph, ((card_width-glyph_width)//2, (height-glyph_height)//2))
        image.paste(card, (left, 0))
    return image


@lru_cache(maxsize=64)
def digital_face(label, style, color, size, palette):
    if style == "Segment":
        return segment_face(label, color, size, *palette)
    return flip_face(label, color, size, *palette)
