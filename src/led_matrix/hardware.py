"""Output rendered frames to a hzeller/rpi-rgb-led-matrix device."""

import time

from PIL import Image

from .layout import Layout
from .render import MODULES, render
from .weather import WeatherCache


def serve(layout_path, directory, rows=64, cols=64, chain=2, parallel=2,
          hardware_mapping="regular", brightness=100):
    try:
        from rgbmatrix import RGBMatrix, RGBMatrixOptions
    except ImportError as exc:
        raise RuntimeError("Hardware output requires the rgbmatrix Python binding") from exc

    options = RGBMatrixOptions()
    options.rows = rows
    options.cols = cols
    options.chain_length = chain
    options.parallel = parallel
    options.hardware_mapping = hardware_mapping
    options.brightness = brightness
    matrix = RGBMatrix(options=options)
    weather = WeatherCache()
    forecast = WeatherCache(daily=True)
    layout = Layout.load(layout_path, MODULES) if layout_path.exists() else Layout.demo()
    start = time.monotonic()
    try:
        while True:
            frame = render(layout, __import__("datetime").datetime.now().astimezone(),
                           time.monotonic() - start, directory, weather.get, forecast.get)
            if frame.size != (cols * chain, rows * parallel):
                frame = frame.resize((cols * chain, rows * parallel), Image.Resampling.NEAREST)
            matrix.SetImage(frame)
            time.sleep(0.04)
    except KeyboardInterrupt:
        pass
    finally:
        weather.close()
        forecast.close()
        matrix.Clear()
