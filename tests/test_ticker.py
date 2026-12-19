import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from led_matrix.editor import editor_schema
from led_matrix.layout import Layout, Window
from led_matrix.modules.sayings import CATALOGS, LANGUAGES, lines_for, load_catalogs
from led_matrix.modules.ticker import (CUSTOM, SPEED, WISE, line_at, line_for_slot, rendered_width,
                                       saying_index, saying_schedule)
from led_matrix.receiver import FRAME_INTERVAL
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
        face = font(15, self.path)
        missing = bytes(face.getmask("\u0378"))
        self.assertTrue({"de", "en", "es", "fr", "it"} <= LANGUAGES.keys())
        for code in ("de", "en", "es", "fr", "it"):
            lines = [CATALOGS[code][str(i)] for i in range(1, 281)]
            self.assertEqual(sum(line.endswith("  -  AI") for line in lines), 130)
            for char in set("".join(lines)):
                self.assertNotEqual(bytes(face.getmask(char)), missing, (code, char))

    def test_text_files_allow_comments_standalone_lines_and_partial_translations(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / "nl.txt"
            content = "Nederlands\n# Comment\n1 | Author | Eén.\n\nAI | Twee.\n"
            path.write_text(content, encoding="utf-8")
            (directory / "fr.txt").write_text("Français\n1 | Author | Un.\n", encoding="utf-8")
            labels, catalogs = load_catalogs(directory)
            self.assertEqual(labels["nl"], "Nederlands")
            with patch("led_matrix.modules.sayings.CATALOGS", catalogs):
                groups = lines_for.__wrapped__(("nl", "fr"))
                self.assertEqual(groups, (("Eén.  -  Author", "Un.  -  Author"), ("Twee.  -  AI",)))
            for invalid in ("1 | Author | Duplicate", "AI | Twee.", "No credit", "AI | "):
                path.write_text(content + invalid, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "nl.txt:6"):
                    load_catalogs(directory)

    def test_language_selection_and_legacy_layout(self):
        self.assertEqual(settings_for("ticker", {})["languages"], ["de"])
        for invalid in ([], ["de", "de"], ["xx"], "en", [42], [[]]):
            with self.assertRaises(ValueError):
                settings_for("ticker", {"languages": invalid})
        old = dict(vars(self.window), settings={"language": "en", "style": WISE})
        w = Layout.from_dict({"windows": [old]}, MODULES).windows[0]
        self.assertEqual(w.settings, {"languages": ["en"], "style": WISE})
        self.assertEqual(old["settings"]["language"], "en")

    def test_each_saying_once_per_round_rotates_selected_translations(self):
        codes = ("fr", "it", "es")
        groups = lines_for(codes)
        size = len(groups)
        draws = [line_for_slot(groups, i) for i in range(size * len(codes))]
        self.assertCountEqual(draws, [line for code in codes for line in CATALOGS[code].values()])
        index = {line: i for i, group in enumerate(groups) for line in group}
        for start in range(0, len(draws), size):
            self.assertCountEqual((index[line] for line in draws[start:start+size]), range(size))

    def test_time_jump_across_unequal_translation_lengths(self):
        groups = (("Short", "A longer translation"), ("Just one",), ("One", "Two", "Three"))
        duration = sum((128 + rendered_width(line_for_slot(groups, slot), 15, self.path, 2)) * 2 + 25
                       for slot in range(18))
        slot, offset, _ = line_at(groups, 0, duration * 5000 + 7, 128, 15, self.path, 2, 2, 25)
        self.assertEqual((slot, offset), (90000, 7))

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

    def test_shuffled_rounds_are_complete_and_do_not_repeat_at_boundaries(self):
        size = len(lines_for(("de",)))
        boundary = len(saying_schedule(size)[1])
        self.assertEqual(boundary % size, 0)
        for start in (0, boundary - size, boundary * 1234 - size):
            first = [saying_index(start + i, size) for i in range(size)]
            second = [saying_index(start + size + i, size) for i in range(size)]
            self.assertCountEqual(first, range(size))
            self.assertCountEqual(second, range(size))
            self.assertNotEqual(first, second)
            queue = first.copy()
            for item in second:
                self.assertIn(item, queue[:10])
                queue.remove(item)
                queue.append(item)

    @patch("led_matrix.modules.ticker.draw_ticker")
    def test_pause_follows_credit_and_keeps_preview_on_the_same_line(self, draw):
        self.window.settings.update(style=WISE, pause=3)
        self.layout.windows.append(Window("display", "display", 0, 0, 128, 128,
                                          settings={"preview_resolution": "512"}))
        states = {}
        self.frame(10, layer_states=states, native=True)
        first = draw.call_args.args[2]
        slot = states["news"]["slot"]
        end = 10 + (128 + rendered_width(first, 15, self.path, 2) - 12) / SPEED
        self.frame(end - FRAME_INTERVAL, layer_states=states, native=True)
        self.assertEqual(draw.call_args.args[2], first)
        draw.reset_mock()
        for delta in (0, 1, 3 - FRAME_INTERVAL):
            self.frame(end + delta, layer_states=states, native=True)
            self.frame(end + delta, layer_states=states)
        draw.assert_not_called()
        for frame in range(20):
            self.frame(end + 3 + frame * FRAME_INTERVAL, layer_states=states, native=True)
            self.assertEqual(draw.call_args.args[2], line_for_slot(lines_for(("de",)), slot + 1))
            self.assertEqual(draw.call_args.args[1], 128 - frame)

    @patch("led_matrix.modules.ticker._worker.submit")
    @patch("led_matrix.modules.ticker.draw_ticker")
    def test_three_full_passes_then_one_pause_and_next_draw(self, draw, submit):
        self.window.settings.update(style=WISE, languages=["it", "fr"], plays=3, pause=5)
        states = {}
        self.frame(0, layer_states=states)
        first = draw.call_args.args[2]
        slot = states["news"]["slot"]
        span = 128 + rendered_width(first, 15, self.path, 2)
        for i in range(1, 4):
            end = (i * span - 12) / SPEED
            self.frame(end - FRAME_INTERVAL, layer_states=states)
            self.assertEqual(draw.call_args.args[1:3], (129 - span, first))
            if i < 3:
                submit.assert_not_called()
                self.frame(end, layer_states=states)
                self.assertEqual(draw.call_args.args[1:3], (128, first))
                self.assertEqual(states["news"]["slot"], slot)
        submit.assert_called_once()
        draw.reset_mock()
        self.frame(end, layer_states=states)
        self.frame(end + 5 - FRAME_INTERVAL, layer_states=states)
        draw.assert_not_called()
        self.frame(end + 5, layer_states=states)
        following = line_for_slot(lines_for(("it", "fr")), slot + 1)
        self.assertNotEqual(first, following)
        self.assertEqual(draw.call_args.args[1:3], (128, following))
        self.assertEqual(submit.call_args.args[1][0], following)

    def test_play_count_validation_and_default(self):
        self.assertEqual(settings_for("ticker", {})["plays"], 1)
        self.assertEqual(settings_for("ticker", {"plays": 10})["plays"], 10)
        for invalid in (0, 11, 1.5, True):
            with self.assertRaises(ValueError):
                settings_for("ticker", {"plays": invalid})

    def test_pause_validation_and_default(self):
        self.assertEqual(settings_for("ticker", {"style": WISE})["pause"], 0)
        self.assertEqual(settings_for("ticker", {"pause": 600})["pause"], 600)
        for invalid in (-1, 601, 0.5, True):
            with self.assertRaises(ValueError):
                settings_for("ticker", {"pause": invalid})

    def test_background_fades_once_across_repeats_without_dimming_text(self):
        base = Window("base", "ticker", 0, 0, 128, 16, settings={"background": "#0000ff"})
        display = Window("display", "display", 0, 0, 128, 128, settings={"preview_resolution": "512"})
        self.layout.windows = [base, self.window, display]
        self.window.settings.update(style=WISE, plays=2, pause=3, background_fade=2,
                                    color="#00ff00", background="#ff000080")
        states = {}

        def sample(ticks, native=True):
            return self.frame(10 + ticks / SPEED, native=native, layer_states=states)

        sample(0)
        first = line_for_slot(lines_for(("de",)), states["news"]["slot"])
        span = 128 + rendered_width(first, 15, self.path, 2)
        end = 2 * span - 12
        for ticks, alpha in ((0, 0), (SPEED, 64), (2 * SPEED, 128), (span - 12, 128),
                             (end - 2 * SPEED, 128), (end - SPEED, 64), (end, 0),
                             (end + 3 * SPEED, 0), (end + 4 * SPEED, 64)):
            for native in (True, False):
                frame = sample(ticks, native)
                self.assertEqual(frame.getchannel("R").getextrema()[1], alpha)
                self.assertEqual(frame.getchannel("B").getextrema()[1], 255 - alpha)
                if alpha == 64:
                    self.window.settings["background"] = "transparent"
                    text = sample(ticks, native).getchannel("G")
                    self.assertIsNotNone(text.getbbox())
                    self.assertEqual(frame.getchannel("G"), text)
                    self.window.settings["background"] = "#ff000080"

    def test_background_fade_default_and_off(self):
        self.assertEqual(settings_for("ticker", {})["background_fade"], 1)
        self.window.settings.update(style=WISE, background="#ff0000", color="#00ff00")
        levels = [self.frame(t / SPEED).getpixel((0, 0))[0] for t in range(SPEED + 1)]
        self.assertEqual((levels[0], levels[-1]), (0, 255))
        self.assertTrue(all(a < b for a, b in zip(levels, levels[1:])))
        self.window.settings["background_fade"] = 0
        self.assertEqual(self.frame(0).getpixel((0, 0)), (255, 0, 0))
        self.window.settings.update(style=CUSTOM, background_fade=5)
        self.assertEqual(self.frame(0).getchannel("R").getextrema()[1], 255)

    def test_long_pause_reveals_underlying_layer_in_panel_and_preview(self):
        base = Window("base", "ticker", 0, 0, 128, 16, content="Moving background",
                      settings={"background": "#123456"})
        display = Window("display", "display", 0, 0, 128, 128, settings={"preview_resolution": "512"})
        self.layout.windows = [base, self.window, display]
        self.window.settings.update(style=WISE, pause=600)
        states = {}
        self.frame(0, layer_states=states, native=True)
        slot = states["news"]["slot"]
        first = line_for_slot(lines_for(("de",)), slot)
        end = (128 + rendered_width(first, 15, self.path, 2) - 12) / SPEED
        for elapsed in (0, end, end + 300, end + 600 - FRAME_INTERVAL, end + 601):
            for native in (True, False):
                expected = render(Layout([base, display]), self.now, elapsed, Path("."), native=native)
                for background in ("#ff0000", "#ff000080"):
                    self.window.settings["background"] = background
                    actual = self.frame(elapsed, layer_states=states, native=native)
                    if end <= elapsed < end + 600:
                        self.assertEqual(actual, expected)
                    else:
                        self.assertNotEqual(actual, expected)
        self.assertEqual(states["news"]["slot"], slot + 1)

    @patch("led_matrix.modules.ticker.draw_ticker")
    def test_all_lines_leave_before_next_and_loop(self, draw):
        for languages in (["de"], ["en"], ["es", "fr", "it"]):
            self.window.settings.update(style=WISE, languages=languages)
            groups = lines_for(tuple(languages))
            lines = [line_for_slot(groups, i) for i in range(len(groups) + 1)]
            end = 0
            for index, line in enumerate(lines[:-1]):
                end += 128 + rendered_width(line, 15, self.path, 2)
                elapsed = (end - 12) / SPEED
                self.frame(elapsed - FRAME_INTERVAL)
                _, x, text, size, path, _, context = draw.call_args.args
                self.assertEqual(text, line)
                self.assertEqual(path, self.path)
                face = font(size * context.samples, path)
                self.assertLessEqual(x + face.getlength(text) / context.samples, 1)
                self.frame(elapsed + 0.001)
                self.assertEqual(draw.call_args.args[2], lines[index + 1])
                self.assertEqual(draw.call_args.args[1], 128)

    @patch("led_matrix.modules.ticker.draw_ticker")
    def test_language_change_and_high_resolution_preview(self, draw):
        self.window.settings.update(style=WISE, font_preset="Silkscreen")
        self.layout.windows.append(Window("display", "display", 0, 0, 128, 128,
                                          settings={"preview_resolution": "512"}))
        states = {}
        for languages in (["de"], ["en"], ["es", "fr", "it"]):
            self.window.settings["languages"] = languages
            self.frame(200, layer_states=states, native=True)
            first = line_for_slot(lines_for(tuple(languages)), states["news"]["slot"])
            self.assertEqual(draw.call_args.args[2], first)
            self.frame(305, layer_states=states, native=True)
            current = draw.call_args.args[2]
            self.assertNotEqual(current, first)
            self.frame(305, layer_states=states)
            self.assertEqual(draw.call_args.args[2], current)

    @patch("led_matrix.modules.ticker.draw_ticker")
    def test_one_pixel_per_frame_with_scheduler_jitter(self, draw):
        self.window.content *= 10
        for mode in (CUSTOM, WISE):
            self.window.settings.update(style=mode)
            states = {}
            positions = []
            for frame in range(250):
                jitter = (frame % 5) * 0.001
                self.frame(frame * FRAME_INTERVAL + jitter, layer_states=states)
                positions.append(draw.call_args.args[1])
            self.assertEqual(positions, [positions[0] - i for i in range(len(positions))])

    @patch("led_matrix.modules.ticker._worker.submit")
    def test_prepares_next_line_once_and_reuses_it(self, submit):
        self.window.settings.update(style=WISE, opacity=73)
        states = {}
        self.frame(0, layer_states=states)
        slot = states["news"]["slot"]
        first = line_for_slot(lines_for(("de",)), slot)
        end = (128 + rendered_width(first, 15, self.path, 2) - 12) / SPEED
        self.frame(end - 2, layer_states=states)
        self.frame(end - 1, layer_states=states)
        submit.assert_called_once()
        prepare, key = submit.call_args.args
        self.assertEqual(key[0], line_for_slot(lines_for(("de",)), slot + 1))
        prepare(key)
        with patch("led_matrix.modules.ticker.text_draw", side_effect=AssertionError):
            self.frame(end, layer_states=states)

    def test_long_text_uses_viewport_fallback(self):
        self.window.content *= 1000
        with patch("led_matrix.modules.ticker.draw_uncached") as draw:
            self.frame(0)
            draw.assert_called_once()

    def test_cached_mask_scrolls_over_changing_background(self):
        self.window.settings.update(background="#000000", color="#ffffff", opacity=80)
        self.window.content = "Moving text over a changing background"
        before = self.frame(0)
        with patch("led_matrix.modules.ticker.text_draw", side_effect=AssertionError):
            after = self.frame(FRAME_INTERVAL)
            self.assertEqual(before.crop((1, 0, 128, 16)), after.crop((0, 0, 127, 16)))
            self.window.settings.update(background="#00ff00", color="#ff0000")
            changed = self.frame(FRAME_INTERVAL)
            self.assertEqual(changed.getchannel("R"), after.getchannel("R"))
            self.assertNotEqual(changed.getchannel("G"), after.getchannel("G"))
        self.window.settings["opacity"] = 0
        self.assertIsNone(self.frame(FRAME_INTERVAL).getchannel("R").getbbox())

    def test_editor_schema_and_layout_round_trip(self):
        definition = editor_schema(False)["modules"]["ticker"]
        self.assertEqual(definition["styles"][WISE], ["languages", "plays", "pause", "background_fade"])
        self.assertEqual(definition["fields"]["background_fade"]["bounds"], (0, 5))
        self.assertEqual(definition["languages"], LANGUAGES)
        self.assertEqual(definition["fields"]["pause"]["bounds"], (0, 600))
        window = definition["window"]
        window["settings"].update(style=WISE, languages=["en", "it"], plays=3, pause=600, background_fade=5)
        loaded = Layout.from_dict({"windows": [window]}, MODULES).windows[0]
        self.assertEqual(loaded.settings, window["settings"])
        self.assertEqual(loaded.content, window["content"])
