"""Composite rendered layers into one logical RGB frame."""

from dataclasses import replace
from functools import lru_cache

from PIL import Image

from .modules.date_layer import calendar_text
from .modules.display import output_frame
from .layer_types import RenderContext, paint_background, rgba_color
from .layout import SIZE
from .registry import RENDER_MODULES as MODULES
from .settings import settings_for
from .typography import DOWNSCALE_FILTERS
from .weather import coordinates


def widget_inputs(kind, settings, context):
    now = context.now
    if kind == "system":
        return context.system_stats
    if kind == "analog":
        return (now.hour, now.minute, now.second)
    if kind in ("clock", "date"):
        label = calendar_text(now, settings["format"], settings["language"])
        blink = settings.get("blink_separators") == "on" and now.microsecond < 500_000
        return label, blink
    location = coordinates(settings["location"])
    current = daily = None
    if kind == "weather" and context.weather_at:
        current = tuple(context.weather_at(location) or ()) or None
    if (kind == "forecast" or settings["style"] == "Dashboard") and context.forecast_at:
        daily = tuple(tuple(row) for row in context.forecast_at(location) or ())
    return current, daily


@lru_cache(maxsize=32)
def widget_slot(kind, identifier):
    return {}


def render_widget(tile, window, settings, context, opaque):
    kind = window.module
    if kind not in ("clock", "date", "analog", "weather", "forecast", "system"):
        if MODULES[kind].render(tile, window, settings, context) is False:
            return None
        return tile
    inputs = widget_inputs(kind, settings, context)
    # Include the underlying pixels when a transparent layer overlaps animation.
    key = (tile.size, settings, context.directory, context.scale, context.samples, context.resample,
           inputs, None if opaque else tile.tobytes())
    slot = widget_slot(kind, window.id if context.scale == 1 else (window.id, "preview"))
    previous = slot.get("last")
    if previous and previous[0] == key:
        return previous[1]
    if kind in ("weather", "forecast"):
        context = replace(context, weather_at=lambda _: inputs[0], forecast_at=lambda _: inputs[1])
    if MODULES[kind].render(tile, window, settings, context) is False:
        return None
    slot["last"] = key, tile
    return tile


def active_display(layout):
    return next((window for window in reversed(layout.windows)
                 if window.visible and window.module == "display"), None)


def blank_frame(layout):
    display = active_display(layout)
    side = int(display.settings.get("preview_resolution", SIZE)) if display else SIZE
    return Image.new("RGB", (side, side))


def render(layout, now, elapsed, directory, weather_at=None, forecast_at=None, *,
           layer_states=None, life_states=None, ambient_lux=None, native=False, system_stats=None, backdrop=None,
           photo_cache=None):
    if layer_states is None:
        layer_states = life_states  # Compatibility with older render callers.
    display_window = active_display(layout)
    display = settings_for("display", display_window.settings if display_window else {})
    side = SIZE if native else int(display["preview_resolution"])
    scale = side // SIZE
    frame = backdrop.copy() if backdrop is not None else Image.new("RGB", (side, side))
    display_state = None
    resample = DOWNSCALE_FILTERS[display["downscale_filter"]]
    resolution = int(display["render_resolution"])
    if layer_states is not None:
        ids = {w.id for w in layout.windows if MODULES[w.module].stateful and w.module != "display"}
        if display_window and display["mode"] == "lux":
            ids.add(display_window.id)
            display_state = layer_states.setdefault(display_window.id, {})
        for removed in layer_states.keys() - ids:
            del layer_states[removed]
    if display_window and display["pattern"] != "layout":
        return output_frame(frame, now, directory, display, ambient_lux, elapsed=elapsed, state=display_state)
    frame_info = {}
    for window in layout.windows:
        if window.visible and window.module != "display":
            settings = settings_for(window.module, window.settings)
            # Geometry stays in layout units. Only rasterization uses preview pixels.
            samples = max(1, resolution // side) if settings.get("antialias") == "Smooth" else 1
            if scale > 1 and settings.get("antialias") == "Smooth":
                if settings.get("font_preset") in ("Press Start 2P", "Silkscreen"):
                    settings["font_preset"] = "IBM Plex Mono" if window.module == "clock" else "Barlow Condensed"
            for key in ("size", "cell_size", "line_width"):
                if key in settings:
                    settings[key] *= scale
            context = RenderContext(now, elapsed, directory, samples, resample,
                                    weather_at, forecast_at, layer_states, scale, system_stats,
                                    resolution // SIZE if settings.get("antialias") == "Smooth" else 1,
                                    frame_info=frame_info, photo_cache=photo_cache)
            x, y = window.x * scale, window.y * scale
            size = (window.width * scale, window.height * scale)
            background = "transparent" if MODULES[window.module].draws_background else settings["background"]
            red, green, blue, alpha = rgba_color(background)
            if alpha == 255:
                tile = Image.new("RGB", size, (red, green, blue))
            else:
                tile = frame.crop((x, y, x + size[0], y + size[1]))
                paint_background(tile, (red, green, blue), alpha)
            tile = render_widget(tile, window, settings, context, alpha == 255)
            if tile is not None:
                frame.paste(tile, (x, y))
    if display_window:
        frame = output_frame(frame, now, directory, display, ambient_lux, elapsed=elapsed, state=display_state)
    # Display adjustments can replace the image and discard its metadata.
    frame.info.update(frame_info)
    return frame
