"""Segment and split-flap styling for numeric clock labels."""

from functools import lru_cache

from PIL import Image, ImageDraw

from ..typography import downsample, font, text_draw

# Adjacent bevels leave a narrow diagonal gap around each joint.
SEGMENTS = (
    (2.1, 0, 13.9, 3), (13, 2.1, 16, 13.4), (13, 14.6, 16, 25.9),
    (2.1, 25, 13.9, 28), (0, 14.6, 3, 25.9), (0, 2.1, 3, 13.4),
    (2.1, 12.5, 13.9, 15.5),
)
DIGITS = ("012345", "12", "01643", "01236", "5612",
          "05623", "054326", "012", "0123456", "012356")
GLYPHS = "0123456789:"


def segment_face(label, color, size, inactive, samples, resample, show_separators):
    width = sum(8 if char == ":" else 19 for char in label) - (3 if label[-1] != ":" else 0)
    sx = size[0] / width
    height = max(1, min(size[1], round(28 * sx)))
    # Draw subpixel tips, then average coverage without ringing at the edges.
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
            fill = color if show_separators else inactive
            for y in (8, 17):
                shape(((x+2, y), (x+5, y), (x+5, y+3), (x+2, y+3)), fill)
            x += 8
            continue
        enabled = DIGITS[int(char)]
        for index, (left, top, right, bottom) in enumerate(SEGMENTS):
            fill = color if str(index) in enabled else inactive
            bar(x+left, top, x+right, bottom, fill)
        x += 19

    return downsample(image, (size[0], height), resample)


@lru_cache(maxsize=64)
def flap_glyph(char, width, height, smooth, path):
    face = font(max(1, height), path)
    stroke = max(1, round(height * .025)) if smooth and path is None else 0
    left, top, right, bottom = face.getbbox(char, stroke_width=stroke)
    if right <= left or bottom <= top:
        return Image.new("L", (width, height))
    mask = Image.new("L", (right-left, bottom-top))
    text_draw(mask, smooth).text((-left, -top), char, font=face, fill=255, stroke_width=stroke)
    mask = mask.crop(mask.getbbox())
    return mask.resize((width, height), Image.Resampling.BICUBIC if smooth else Image.Resampling.NEAREST)


def flip_face(label, color, size, upper, lower, seam, samples, smooth, path, resample, show_separators):
    width = sum(11 if char == ":" else 27 for char in label) - (3 if label[-1] != ":" else 0)
    sx = size[0] / width
    height = max(1, min(size[1], round(44 * sx)))
    output_size = (size[0], height)
    height *= samples
    sx *= samples
    image = Image.new("RGBA", (size[0]*samples, height))
    draw = ImageDraw.Draw(image)
    middle = height // 2
    flaps = []

    x = 0
    for char in label:
        left = round(x * sx)
        if char == ":":
            if show_separators:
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
        card.paste((0, 0, 0, 0), (0, 0, card_width, height), card_mask.point(lambda v: 255-v))

        glyph_height = max(1, round(height * .79))
        glyph_width = max(1, min(round(card_width * .69), round(glyph_height * .8)))
        if char == "1":
            glyph_width = max(1, round(glyph_width * .65))
        glyph = Image.new("RGBA", (glyph_width, glyph_height), color)
        mask = flap_glyph(char, glyph_width, glyph_height, smooth, path)
        glyph.putalpha(mask.point(lambda value: value * color[3] // 255))
        card.alpha_composite(glyph, ((card_width-glyph_width)//2, (height-glyph_height)//2))
        image.paste(card, (left, 0))
        flaps.append((round(left / samples), round(right / samples)))

    # Draw the hinge at output resolution so nearest-neighbor sampling cannot skip it.
    image = downsample(image, output_size, resample)
    if image.height >= 5 and seam[3]:
        thickness = max(1, round(image.height / 80))
        hinge = (image.height - thickness + 1) // 2
        for left, right in flaps:
            if right > left:
                line = Image.new("RGBA", (right - left, thickness), seam)
                image.alpha_composite(line, (left, hinge))
    return image


@lru_cache(maxsize=64)
def digital_face(label, style, color, size, palette, samples, smooth, path, resample, show_separators=True):
    if style == "Segment":
        return segment_face(label, color, size, *palette, samples, resample, show_separators)
    return flip_face(label, color, size, *palette, samples, smooth, path, resample, show_separators)
