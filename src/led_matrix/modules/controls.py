"""Touch controls with receiver-provided state and scalable labels."""

from PIL import Image, ImageDraw

from ..layer_types import composite, Field, Module, color_field, rgba_color
from ..layout import Window
from ..typography import font, font_path


def control(tile, window, settings, context):
    w, h = tile.size
    accent = settings["accent"]
    state = window.content
    label = settings["label"]
    if window.module == "alarm":
        label = (label + "  " + (state or "Off")).strip()
    elif settings["style"] == "Switch":
        label += "   " + (state.upper() if state in ("on", "off") else "—")
    edge = max(1, min(w, h) // 28)
    layer = Image.new("RGBA", tile.size)
    draw = ImageDraw.Draw(layer)
    draw.rounded_rectangle((0, 0, w-1, h-1), radius=min(w, h)//4, width=edge,
                           outline=accent, fill=accent if state == "on" else rgba_color(settings["background"]))
    composite(tile, layer)
    draw = ImageDraw.Draw(tile)
    if not label or min(w, h) < 4:
        return
    path = font_path({"font_preset": "IBM Plex Mono"}, context.directory)
    size = max(1, int(min(h * .44, w * 1.36 / len(label))))
    draw.text((w//2, h//2), label, font=font(size, path), anchor="mm",
              fill="#092625" if state == "on" else settings["color"])


COLORS = {
    "background": color_field("Background", "#10242b"),
    "color": color_field("Text color", "#e7f6fb"),
    "accent": color_field("Accent", "#62e3bd"),
}
BUTTON = Module(
    Window("button", "button", 6, 96, 54, 24, visible=False),
    {"style": Field("Style", "Button", ("Button", "Switch")),
     "label": Field("Label", "Light"), **COLORS}, control, draws_background=True)
ALARM = Module(
    Window("alarm", "alarm", 32, 63, 64, 21, visible=False),
    {"label": Field("Label", "Alarm"), **COLORS}, control, draws_background=True)
