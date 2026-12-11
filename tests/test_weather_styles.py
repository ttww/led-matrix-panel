import io
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import ImageChops

from led_matrix.layout import Layout, Window
from led_matrix.render import render
from led_matrix.weather import fetch


NOW = datetime(2026, 8, 15, 12, 47)
DAYS = [(NOW.date() + timedelta(days=index), 14 + index, 21 + index, code)
        for index, code in enumerate((0, 3, 61, 71, 95, 2))]


def frame(module, settings, days, width=128, height=60):
    layer = Window("weather-test", module, 0, 0, width, height, settings=settings)
    return render(Layout([layer]), NOW, 0, Path("."), weather_at=lambda _: (30, 0),
                  forecast_at=lambda _: days)


class WeatherStylesTests(unittest.TestCase):
    def test_dashboard_uses_today_high_and_low(self):
        settings = {"style": "Dashboard", "antialias": "Pixel"}
        ready = frame("weather", settings, DAYS)
        missing = frame("weather", settings, None)
        bounds = ImageChops.difference(ready, missing).getbbox()
        self.assertIsNotNone(bounds)
        self.assertGreaterEqual(bounds[1], 40)

    def test_dashboard_ignores_saved_bottom_divider_color(self):
        settings = {"style": "Dashboard", "background": "#123456", "divider_color": "#ff0000"}
        bottom_row = frame("weather", settings, DAYS).crop((0, 59, 128, 60))
        self.assertEqual(bottom_row.getcolors(), [(128, (18, 52, 86))])

    def test_four_day_style_uses_all_four_columns_from_selected_start_day(self):
        settings = {"style": "Four days", "day": "day after tomorrow", "antialias": "Pixel"}
        complete = frame("forecast", settings, DAYS)
        partial = frame("forecast", settings, DAYS[:-1])
        bounds = ImageChops.difference(complete, partial).getbbox()
        self.assertIsNotNone(bounds)
        self.assertGreaterEqual(bounds[0], 96)
        self.assertIsNotNone(frame("forecast", {}, DAYS[:1]).getbbox())
        for module, style in (("weather", "Dashboard"), ("forecast", "Four days")):
            frame(module, {"style": style}, None, width=1, height=1)

    def test_fetch_requests_enough_days_for_the_last_forecast_start(self):
        response = {"daily": {"time": [str(day) for day, low, high, code in DAYS],
                              "temperature_2m_min": [low for day, low, high, code in DAYS],
                              "temperature_2m_max": [high for day, low, high, code in DAYS],
                              "weather_code": [code for day, low, high, code in DAYS]}}
        with patch("led_matrix.weather.urlopen", return_value=io.BytesIO(json.dumps(response).encode())) as open_url:
            self.assertEqual(fetch((48.52, 9.06), daily=True), DAYS)
            self.assertIn("forecast_days=6", open_url.call_args.args[0])
