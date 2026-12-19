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
from .modules.system_stats import SYSTEM_STATS
from .modules.tesseract import TESSERACT
from .modules.ticker import TICKER
from .modules.weather_layers import FORECAST, WEATHER

MODULES = {
    module.window.module: module
    for module in (PHOTO, CLOCK, WEATHER, DATE, FORECAST, ANALOG,
                   EYES, TESSERACT, LIFE, DISPLAY, TICKER, SEASONAL, ART, MANDELBROT, SYSTEM_STATS)
}

LAYER_NAMES = {
    "analog": "Clock-Analog",
    "art": "Art",
    "clock": "Clock-Digital",
    "date": "Date",
    "display": "Display",
    "eyes": "Eyes",
    "forecast": "Forecast",
    "life": "Game of Life",
    "mandelbrot": "Mandelbrot",
    "photo": "Photo",
    "seasonal": "Seasonal Scenes",
    "system": "Pi Status",
    "tesseract": "Tesseract",
    "ticker": "Text Ticker",
    "weather": "Weather",
}
