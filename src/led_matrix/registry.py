"""Built-in display modules, in demo layer order."""

from .modules.analog_styles import ANALOG
from .modules.art import ART
from .modules.clock import CLOCK
from .modules.date_layer import DATE
from .modules.display import DISPLAY
from .modules.eyes import EYES
from .modules.life import LIFE
from .modules.mandelbrot import MANDELBROT
from .modules.photo import PHOTO
from .modules.seasonal import SEASONAL
from .modules.tesseract import TESSERACT
from .modules.ticker import TICKER
from .modules.weather_layers import FORECAST, WEATHER

MODULES = {
    module.window.module: module
    for module in (PHOTO, CLOCK, WEATHER, DATE, FORECAST, ANALOG,
                   EYES, TESSERACT, LIFE, DISPLAY, TICKER, SEASONAL, ART, MANDELBROT)
}
