import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryFile

from PIL import Image

from led_matrix.layout import Layout, Window
from led_matrix.matrix_worker import FRAME_BYTES, HEADER, publish_frame
from led_matrix.modules.display import RESOLUTIONS
from led_matrix.render import blank_frame, render


class PreviewResolutionTests(unittest.TestCase):
    def setUp(self):
        self.display = Window("display", "display", 0, 0, 128, 128, settings={"render_resolution": "512"})
        self.layout = Layout([self.display])
        self.now = datetime(2026, 12, 15, 23, 58)

    def frame(self):
        return render(self.layout, self.now, 0, Path("."))

    def test_smoothing_alone_keeps_native_size(self):
        self.assertEqual(self.frame().size, (128, 128))
        self.display.settings["preview_resolution"] = "512"
        self.display.visible = False
        self.assertEqual(self.frame().size, (128, 128))

    def test_all_sizes_scale_rectangular_layer_and_power_off(self):
        self.layout.windows.append(Window("date", "date", 3, 5, 28, 12,
                                          settings={"background": "#ff0000", "format": ""}))
        for side in RESOLUTIONS:
            self.display.settings["preview_resolution"] = side
            scale = int(side) // 128
            frame = self.frame()
            self.assertEqual(frame.size, (int(side), int(side)))
            self.assertEqual(blank_frame(self.layout).size, frame.size)
            self.assertEqual(frame.getbbox(), (3*scale, 5*scale, 31*scale, 17*scale))

    def test_large_clock_renders_new_detail(self):
        self.layout.windows.append(Window("time", "clock", 0, 0, 128, 40))
        enlarged = self.frame().resize((512, 512), Image.Resampling.NEAREST)
        self.display.settings["preview_resolution"] = "512"
        self.assertNotEqual(self.frame(), enlarged)

    def test_panel_buffer_stays_native(self):
        self.display.settings.update(preview_resolution="2048", render_resolution="2048", pattern="test green", rotation="90")
        buffer = bytearray(FRAME_BYTES)
        with TemporaryFile() as shared, TemporaryFile() as notify:
            publish_frame(shared.fileno(), memoryview(buffer), notify.fileno(), self.frame(), self.layout)
        self.assertEqual(HEADER.unpack_from(buffer)[1], 1)
        self.assertEqual(buffer[HEADER.size:], bytes((0, 255, 0)) * 128 * 128)

    def test_weather_styles_switch_only_for_large_smooth_previews(self):
        from unittest.mock import patch
        from led_matrix.modules import weather_layers as weather

        for kind, style in (("forecast", "Four days"), ("weather", "Dashboard"),
                            ("forecast", "Single day"), ("weather", "Compact")):
            layer = Window(kind, kind, 0, 0, 128, 64,
                           settings={"style": style, "font_preset": "Press Start 2P"})
            self.layout.windows = [layer, self.display]
            for side, mode, smooth in (("128", "Smooth", False), ("512", "Smooth", True),
                                       ("512", "Pixel", False)):
                self.display.settings["preview_resolution"] = side
                layer.settings["antialias"] = mode
                with self.subTest(style=style, side=side, mode=mode), patch.object(
                        weather, "smooth_weather_icon", wraps=weather.smooth_weather_icon) as icon:
                    render(self.layout, self.now, 0, Path("."), lambda _: (5, 2),
                           lambda _: [(self.now, -2, 5, code) for code in (0, 45, 61, 71, 95)])
                    self.assertEqual(icon.called, smooth)
                    self.assertEqual(layer.settings["font_preset"], "Press Start 2P")

    def test_icon_edges_have_partial_coverage(self):
        from led_matrix.modules.weather_layers import smooth_weather_icon
        for code in (0, 1, 2, 3, 45, 61, 73, 95):
            alpha = smooth_weather_icon(code, 160, True).getchannel("A")
            self.assertGreater(len(alpha.getcolors()), 20)
