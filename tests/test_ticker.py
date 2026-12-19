import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from led_matrix.editor import editor_schema
from led_matrix.layout import Layout, Window
from led_matrix.modules.sayings import SAYINGS
from led_matrix.modules.ticker import CUSTOM, SPEED, WISE, saying_track
from led_matrix.registry import MODULES
from led_matrix.render import render
from led_matrix.settings import settings_for
from led_matrix.typography import font, font_path


class TickerTests(unittest.TestCase):
    def setUp(self):
        self.window = Window("news", "ticker", 0, 0, 128, 16, content="Saved message")
        self.layout = Layout([self.window])
        self.now = datetime(2026, 12, 19)
        self.path = font_path({"font_preset": "Barlow Condensed"}, Path("."))

    def frame(self, elapsed, **options):
        return render(self.layout, self.now, elapsed, Path("."), **options)

    def test_collection_size_credits_and_glyph_coverage(self):
        self.assertEqual(len(SAYINGS), 100)
        self.assertEqual(sum(s.author == "AI" for s in SAYINGS), 80)
        for language in ("de", "en"):
            lines = [s.line(language) for s in SAYINGS]
            self.assertEqual(len(set(lines)), 100)
            for saying, line in zip(SAYINGS, lines):
                self.assertTrue(saying.de and saying.en and saying.author)
                self.assertTrue(line.endswith("  -  " + saying.author))
                self.assertNotIn("\n", line)
            face = font(15, self.path)
            missing = bytes(face.getmask("\u0378"))
            for char in set("".join(lines)):
                self.assertNotEqual(bytes(face.getmask(char)), missing, char)

    def test_custom_default_and_mode_switch_keep_message(self):
        self.assertEqual(settings_for("ticker", {})["style"], CUSTOM)
        before = self.frame(1)
        self.window.settings.update(style=WISE, language="en")
        self.assertNotEqual(before, self.frame(1))
        self.window.settings["style"] = CUSTOM
        self.assertEqual(self.window.content, "Saved message")
        self.assertEqual(before, self.frame(1))
        with self.assertRaises(ValueError):
            settings_for("ticker", {"language": "unknown"})

    @patch("led_matrix.modules.ticker.draw_text")
    def test_all_lines_leave_before_next_and_loop(self, draw):
        for language in ("de", "en"):
            self.window.settings.update(style=WISE, language=language)
            lines, ends = saying_track(language, 128, 15, self.path)
            for index, end in enumerate(ends):
                elapsed = (end - 12) / SPEED
                self.frame(elapsed - 0.001)
                _, (x, _), text, size, path, _, _, context = draw.call_args.args
                self.assertEqual(text, SAYINGS[index].line(language))
                self.assertEqual(path, self.path)
                face = font(size * context.samples, path)
                self.assertLessEqual(x + face.getlength(text) / context.samples, 1)
                self.frame(elapsed + 0.001)
                self.assertEqual(draw.call_args.args[2], lines[(index + 1) % len(SAYINGS)])
                self.assertEqual(draw.call_args.args[1][0], 128)

    @patch("led_matrix.modules.ticker.draw_text")
    def test_language_change_and_high_resolution_preview(self, draw):
        self.window.settings.update(style=WISE, font_preset="Silkscreen")
        self.layout.windows.append(Window("display", "display", 0, 0, 128, 128,
                                          settings={"preview_resolution": "512"}))
        states = {}
        for language in ("de", "en"):
            self.window.settings["language"] = language
            self.frame(200, layer_states=states, native=True)
            self.assertEqual(draw.call_args.args[2], SAYINGS[0].line(language))
            self.frame(305, layer_states=states, native=True)
            current = draw.call_args.args[2]
            self.assertNotEqual(current, SAYINGS[0].line(language))
            self.frame(305, layer_states=states)
            self.assertEqual(draw.call_args.args[2], current)

    def test_editor_schema_and_layout_round_trip(self):
        definition = editor_schema(False)["modules"]["ticker"]
        self.assertEqual(definition["styles"][WISE], ["language"])
        self.assertEqual(definition["fields"]["language"]["choices"], ("de", "en"))
        window = definition["window"]
        window["settings"].update(style=WISE, language="en")
        loaded = Layout.from_dict({"windows": [window]}, MODULES).windows[0]
        self.assertEqual(loaded.settings, window["settings"])
        self.assertEqual(loaded.content, window["content"])
