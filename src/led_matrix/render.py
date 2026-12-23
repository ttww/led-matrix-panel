"""Composite rendered layers into one logical RGB frame."""

from dataclasses import dataclass, replace
from functools import lru_cache

from PIL import Image

from .modules.date_layer import calendar_text
from .modules.eyes import eye_pose
from .modules.display import output_frame
from .modules.art import matching_variant
from .modules.gallery import gallery_slide
from .modules.ticker import CUSTOM, rendered_width
from .layer_types import RenderContext, paint_background, rgba_color
from .layout import SIZE, DragLayout, Window
from .registry import RENDER_MODULES as MODULES
from .settings import settings_for
from .typography import DOWNSCALE_FILTERS, custom_font, font_path
from .weather import coordinates


def widget_inputs(kind, settings, context):
    now = context.now
    if kind in ("alarm", "button"):
        return None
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


CACHED_WIDGETS = {"clock", "date", "analog", "weather", "forecast", "system", "button", "alarm"}


def file_stamp(path):
    try:
        info = path.stat()
        return path, info.st_size, info.st_mtime_ns, info.st_ctime_ns
    except OSError:
        return path, None


@dataclass
class Layer:
    window: Window
    position: tuple
    size: tuple
    settings: dict
    context: RenderContext
    key: object
    target_size: tuple

    def draw(self, frame=None):
        """Draw onto the panel backdrop or return a free-standing web tile."""
        w = self.window
        module = MODULES[w.module]
        color = "transparent" if module.draws_background else self.settings["background"]
        r, g, b, alpha = rgba_color(color)
        x, y = self.position
        box = (x, y, x + self.size[0], y + self.size[1])
        if alpha == 255:
            tile = Image.new("RGB", self.size, (r, g, b))
        elif frame is None:
            tile = Image.new("RGBA", self.size, (r, g, b, alpha))
        else:
            tile = frame.crop(box)
            paint_background(tile, (r, g, b), alpha)

        # Only the RGB path needs the underlying pixels in its widget key.
        slot = None
        if frame is not None and w.module in CACHED_WIDGETS:
            key = self.key, None if alpha == 255 else tile.tobytes()
            slot = widget_slot(w.module, w.id if self.context.scale == 1 else (w.id, "preview"))
            previous = slot.get("last")
            if previous and previous[0] == key:
                return previous[1]
        if module.render(tile, w, self.settings, self.context) is False:
            return None
        if slot is not None:
            slot["last"] = key, tile
        return tile


def layer_key(w, settings, context, size):
    """Exclude position and stack order. Never skip a simulation or overlay effect."""
    kind = w.module
    if kind in CACHED_WIDGETS:
        inputs = widget_inputs(kind, settings, context)
        if kind in ("weather", "forecast"):
            context = replace(context, weather_at=lambda _, value=inputs[0]: value,
                              forecast_at=lambda _, value=inputs[1]: value)
        if kind == "system" and inputs:
            inputs = inputs.copy()
        path = custom_font(settings)
        if path:
            inputs = inputs, file_stamp(context.directory / path)
    elif kind == "eyes" and settings["style"] != "Mordor":
        inputs = eye_pose(w.id, context.elapsed, settings["movement"], settings["blink"])
    elif kind == "ticker" and not hasattr(w, "effects") and settings["style"] == CUSTOM and settings["motion"] == "Center":
        path = font_path(settings, context.directory)
        height = settings["size"] or min(15 * context.scale, size[1])
        if rendered_width(w.content, height, path, context.samples) > size[0]:
            return None, context
        inputs = file_stamp(path) if path and custom_font(settings) else None
    elif kind == "gallery":
        slot = int(context.now.timestamp() // settings["interval"])
        item = gallery_slide(settings, slot)
        if isinstance(item, int):
            path = context.directory / settings["photos"][item]
        elif item and settings["mode"] == "auto":
            path = matching_variant(item, size)
        else:
            path = item
        inputs = item, file_stamp(path) if path else None, getattr(context.photo_cache, "generation", 0)
    elif kind == "photo":
        inputs = file_stamp(context.directory / w.content) if w.content else None
    elif kind in ("mandelbrot", "tesseract") and not settings["speed"]:
        inputs = None
    else:
        return None, context
    return (kind, size, w.content, settings, context.directory, context.scale, context.samples,
            context.resample, inputs), context


def placement(w, width, height):
    # Shared edges meet even at fractional scales.
    x, y = round(w.x * width / SIZE), round(w.y * height / SIZE)
    size = (round((w.x + w.width) * width / SIZE) - x, round((w.y + w.height) * height / SIZE) - y)
    return (x, y), size


def prepare_layers(layout, display, dimensions, now, elapsed, directory, weather_at, forecast_at,
                   layer_states, system_stats, frame_info, photo_cache):
    """Use exactly the same sizing, font choices and inputs for both drivers."""
    width, height = dimensions
    scale = max(1, min(width, height) // SIZE)
    resolution = int(display["render_resolution"])
    resample = DOWNSCALE_FILTERS[display["downscale_filter"]]
    # During a drag keep the original raster, asset variant and simulation size.
    source = layout.base if isinstance(layout, DragLayout) else layout
    for w, target in zip(source.windows, layout.windows):
        if not w.visible or w.module == "display":
            continue
        settings = settings_for(w.module, w.settings)
        smooth = settings.get("antialias") == "Smooth"
        samples = max(1, resolution // max(dimensions)) if smooth else 1
        if scale > 1 and smooth and settings.get("font_preset") in ("Press Start 2P", "Silkscreen"):
            settings["font_preset"] = "IBM Plex Mono" if w.module == "clock" else "Barlow Condensed"
        for field in ("size", "cell_size", "line_width"):
            if field in settings:
                settings[field] *= scale
        context = RenderContext(now, elapsed, directory, samples, resample,
                                weather_at, forecast_at, layer_states, scale, system_stats,
                                resolution // SIZE if smooth else 1, frame_info, photo_cache)
        position, target_size = placement(target, width, height)
        size = target_size if w is target else placement(w, width, height)[1]
        key, context = layer_key(w, settings, context, size)
        yield Layer(w, position, size, settings, context, key, target_size)


class PanelCache:
    """One receiver's last contiguous, reusable stack of native RGB composites."""

    def __init__(self):
        self.entries = []

    def compose(self, layers, frame_info):
        # Never expose a cached image to brightness, feedback or the output driver.
        frame = None
        keep = []
        for index, layer in enumerate(layers):
            w = layer.window
            reusable = layer.key is not None and index == len(keep) and index < 32
            key = w.id, layer.position, layer.target_size, w.opacity, layer.key
            if reusable and frame is None and index < len(self.entries) and self.entries[index][0] == key:
                keep.append(self.entries[index])
                continue
            if frame is None:
                frame = self.restore(keep, frame_info)
            paste_layer(frame, layer)
            if reusable:
                keep.append((key, frame.copy(), frame_info.copy()))
        self.entries = keep
        return frame if frame is not None else self.restore(keep, frame_info)

    @staticmethod
    def restore(entries, frame_info):
        if not entries:
            return Image.new("RGB", (SIZE, SIZE))
        _, image, info = entries[-1]
        frame_info.update(info)
        return image.copy()


def paste_layer(frame, layer):
    scaling = layer.size != layer.target_size
    tile = layer.draw(None if scaling else frame)
    if tile is None:
        return
    opacity = layer.window.opacity
    if scaling:
        tile = tile.resize(layer.target_size, Image.Resampling.BILINEAR)
        mask = tile.getchannel("A") if tile.mode == "RGBA" else Image.new("L", tile.size, 255)
        if opacity != 100:
            mask = mask.point(lambda alpha: round(alpha * opacity / 100))
        frame.paste(tile, layer.position, mask)
    elif opacity == 100:
        frame.paste(tile, layer.position)
    elif opacity:
        frame.paste(tile, layer.position, Image.new("L", tile.size, round(opacity * 255 / 100)))


def active_display(layout):
    base = layout.base if isinstance(layout, DragLayout) else layout
    if hasattr(base, "calibration"):
        return Window("@output", "display", 0, 0, SIZE, SIZE, settings=base.calibration)
    window = next((w for w in reversed(layout.windows) if w.visible and w.module == "display"), None)
    if window is None and layout.output:
        return Window("@output", "display", 0, 0, SIZE, SIZE, settings=layout.output)
    return window


def blank_frame(layout):
    display = active_display(layout)
    side = int(display.settings.get("preview_resolution", SIZE)) if display else SIZE
    return Image.new("RGB", (side, side))


def render(layout, now, elapsed, directory, weather_at=None, forecast_at=None, *,
           layer_states=None, life_states=None, ambient_lux=None, native=False, system_stats=None, backdrop=None,
           photo_cache=None, output_size=None, panel_cache=None):
    if layer_states is None:
        layer_states = life_states  # Compatibility with older render callers.
    display_window = active_display(layout)
    display = settings_for("display", display_window.settings if display_window else {})
    side = SIZE if native else int(display["preview_resolution"])
    width, height = output_size or (side, side)
    display_state = None
    if layer_states is not None:
        ids = {w.id for w in layout.windows if MODULES[w.module].stateful and w.module != "display"}
        if display_window and display["mode"] == "lux":
            key = ("display", display_window.id)
            ids.add(key)
            display_state = layer_states.setdefault(key, {})
        for removed in layer_states.keys() - ids:
            del layer_states[removed]
    if display_window and display["pattern"] != "layout":
        frame = Image.new("RGB", (width, height))
        return output_frame(frame, now, directory, display, ambient_lux, elapsed=elapsed, state=display_state)
    frame_info = {}
    layers = prepare_layers(layout, display, (width, height), now, elapsed, directory, weather_at,
                            forecast_at, layer_states, system_stats, frame_info, photo_cache)
    if panel_cache is not None and native and backdrop is None and (width, height) == (SIZE, SIZE):
        frame = panel_cache.compose(layers, frame_info)
    else:
        frame = backdrop.copy() if backdrop is not None else Image.new("RGB", (width, height))
        for layer in layers:
            paste_layer(frame, layer)
    if display_window:
        frame = output_frame(frame, now, directory, display, ambient_lux, elapsed=elapsed, state=display_state)
    # Display adjustments can replace the image and discard its metadata.
    frame.info.update(frame_info)
    return frame
