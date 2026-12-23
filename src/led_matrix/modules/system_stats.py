"""A compact dashboard for the local display's system readings."""

from PIL import ImageDraw

from ..layer_types import Module, color_field
from ..layout import SIZE, Window
from ..system_stats import format_reading, throttle_label
from ..typography import font, font_path


def draw_stats(tile, window, settings, context):
    stats = context.system_stats or {}
    flags = stats.get("throttle_flags")
    rows = (
        ("TEMP", format_reading(stats.get("temperature_c"), "{:.1f}°C")),
        ("CORE", format_reading(stats.get("core_voltage_v"), "{:.3f} V")),
        ("CPU", format_reading(stats.get("cpu_percent"), "{:.0f}%")),
        ("RAM", format_reading(stats.get("ram_percent"), "{:.0f}%")),
        ("FREE", format_reading(stats.get("disk_free_gb"), "{:.2f} GB")),
        ("POWER", throttle_label(flags)),
    )
    draw = ImageDraw.Draw(tile)
    path = font_path({"font_preset": "IBM Plex Mono"}, context.directory)
    width, height = tile.size
    margin = max(1, width // 16)
    row_height = height / 7
    size = int(min(row_height * 0.72, (width - 2 * margin) / 12))
    if size < 1:
        return
    face = font(size, path)
    draw.text((margin, row_height / 2), "PI STATUS", font=face,
              fill=settings["accent"], anchor="lm")
    draw.line((margin, round(row_height), width - margin - 1, round(row_height)),
              fill=settings["accent"], width=context.scale)
    for index, (label, value) in enumerate(rows):
        y = (index + 1.5) * row_height
        draw.text((margin, y), label, font=face, fill=settings["accent"], anchor="lm")
        color = "#ffb46b" if label == "POWER" and flags else settings["color"]
        draw.text((width - margin, y), value, font=face, fill=color, anchor="rm")


SYSTEM_STATS = Module(
    Window("system", "system", 0, 0, SIZE, SIZE, visible=False),
    {
        "background": color_field("Background", "#101a22"),
        "color": color_field("Value color", "#f0f8ff"),
        "accent": color_field("Label color", "#77d9cf"),
    },
    draw_stats,
)
