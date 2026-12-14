"""Composite rendered layers into one logical RGB frame."""

from PIL import Image

from .modules.display import output_frame
from .layer_types import RenderContext, rgba_color
from .layout import SIZE
from .registry import MODULES
from .settings import settings_for
from .typography import DOWNSCALE_FILTERS


def render(layout, now, elapsed, directory, weather_at=None, forecast_at=None, *,
           layer_states=None, life_states=None, ambient_lux=None):
    if layer_states is None:
        layer_states = life_states  # Compatibility with older render callers.
    frame = Image.new("RGB", (SIZE, SIZE))
    display_window = next((window for window in reversed(layout.windows)
                           if window.visible and window.module == "display"), None)
    display = settings_for("display", display_window.settings) if display_window else None
    display_state = None
    resample = DOWNSCALE_FILTERS[display["downscale_filter"] if display else "BOX"]
    resolution = int(display["render_resolution"]) if display else 512
    if layer_states is not None:
        ids = {w.id for w in layout.windows if MODULES[w.module].stateful and w.module != "display"}
        if display and display["mode"] == "lux":
            ids.add(display_window.id)
            display_state = layer_states.setdefault(display_window.id, {})
        for removed in layer_states.keys() - ids:
            del layer_states[removed]
    if display and display["pattern"] != "layout":
        return output_frame(frame, now, directory, display, ambient_lux, elapsed=elapsed, state=display_state)
    for window in layout.windows:
        if window.visible and window.module != "display":
            settings = settings_for(window.module, window.settings)
            samples = resolution // SIZE if settings.get("antialias") == "Smooth" else 1
            context = RenderContext(now, elapsed, directory, samples, resample,
                                    weather_at, forecast_at, layer_states)
            size = (window.width, window.height)
            red, green, blue, alpha = rgba_color(settings["background"])
            if alpha == 255:
                tile = Image.new("RGB", size, (red, green, blue))
            else:
                tile = frame.crop((window.x, window.y, window.x + size[0], window.y + size[1]))
                if alpha:
                    tile.paste((red, green, blue), (0, 0, *size), Image.new("L", size, alpha))
            MODULES[window.module].render(tile, window, settings, context)
            frame.paste(tile, (window.x, window.y))
    return output_frame(frame, now, directory, display, ambient_lux, elapsed=elapsed, state=display_state) if display else frame
