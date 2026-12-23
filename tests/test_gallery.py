import json
import unittest
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from led_matrix.layout import Layout, Window
from led_matrix.layout_sets import LayoutSets
from led_matrix.modules.art import COLLECTIONS, artwork_source, image_title, random_image
from led_matrix.modules.photo import resize_photo
from led_matrix.modules.gallery import (ALL, BY_COLLECTION, PHOTOS, RANDOM, SINGLE,
                                        STYLES, gallery_slide)
from led_matrix.registry import MODULES
from led_matrix.render import render
from led_matrix.settings import settings_for
from led_matrix.sync import Publisher


def gallery(**settings):
    return settings_for("gallery", settings)


def migrate(*windows):
    return Layout.from_dict(asdict(Layout(list(windows))), MODULES)


class GalleryTests(unittest.TestCase):
    def test_auto_fills_kiosk_from_wide_art_but_preserves_photos_and_missing_variants(self):
        size = (800, 480)
        now = datetime.fromtimestamp(0)
        master = COLLECTIONS["All"][0]
        wide = master.parent / "wide" / master.name
        layer = Window("g", "gallery", 0, 0, 128, 128,
                       settings={"playback": SINGLE, "image": image_title(master)})
        expected = resize_photo(wide, size, "fill", 100, Image.Resampling.LANCZOS)
        frame = render(Layout([layer]), now, 0, Path("."), output_size=size)
        self.assertEqual(frame.tobytes(), expected.convert("RGB").tobytes())
        self.assertEqual(frame.info["gallery"]["title"], image_title(master))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "photo.png"
            Image.new("RGB", (20, 20), "red").save(path)
            self.assertEqual(artwork_source(path, size, "auto"), (path, "fit"))
            layer.settings.update(collections=[PHOTOS], photos=[path.name], image="photo:0")
            frame = render(Layout([layer]), now, 0, path.parent, output_size=size)
            self.assertEqual(frame.getbbox(), (160, 0, 640, 480))

    def test_only_one_gallery_in_new_layouts_and_stock_pair(self):
        names = [w.module for w in Layout.demo().windows]
        self.assertEqual(names.count("gallery"), 1)
        self.assertFalse({"art", "photo"}.intersection(names))
        art = Window("Art", "art", 1, 2, 60, 62, settings={"image": RANDOM, "interval": 6})
        photo = Window("picture", "photo", 4, 33, 120, 71, visible=False, content="a.jpg")
        layout = migrate(photo, art)
        layer, = layout.windows
        self.assertEqual((layer.id, layer.module, layer.x, layer.width), ("Gallery", "gallery", 1, 60))
        self.assertEqual(layer.settings, {"playback": RANDOM, "collections": [ALL],
                                          "photos": ["a.jpg"], "interval": 6})
        self.assertEqual(migrate(layer), layout)
        for t in (0, 60, 1_800_000_000):
            now = datetime.fromtimestamp(t)
            self.assertEqual(render(Layout([photo, art]), now, 0, Path(".")),
                             render(layout, now, 0, Path(".")))

    def test_visible_layers_keep_their_order_settings_and_fixed_title(self):
        photo = Window("portrait", "photo", 3, 10, 50, 100, content="pic.jpg",
                       settings={"zoom": 130, "mode": "fill"})
        art = Window("sky", "art", 0, 0, 128, 128, settings={"image": "Orthanc", "style": "Space"})
        a, b = migrate(art, photo).windows
        self.assertEqual([a.id, b.id], ["sky", "portrait"])
        self.assertEqual([a.module, b.module], ["gallery", "gallery"])
        self.assertEqual(gallery_slide(gallery(**a.settings), 30).stem, "orthanc")
        self.assertEqual((b.x, b.y, b.width, b.height), (3, 10, 50, 100))
        self.assertEqual(b.settings, {"playback": SINGLE, "collections": [PHOTOS],
                                      "photos": ["pic.jpg"], "mode": "fill", "zoom": 130})

    def test_single_collection_preserves_legacy_random_sequence(self):
        for new, old in [(ALL, "All"), (STYLES, "Art"), ("Dali", "Dali")]:
            s = gallery(playback=RANDOM, collections=[new])
            self.assertEqual(gallery_slide(s, 168123004), random_image(old, 168123004))

    def test_ordered_and_random_mixed_sources_are_portable(self):
        s = gallery(collections=[PHOTOS, "Space", "Dali"], photos=["a.jpg", "b.jpg"])
        items = [0, 1, *COLLECTIONS["Space"], *COLLECTIONS["Dali"]]
        self.assertEqual([gallery_slide(s, i) for i in range(len(items) + 1)], items + [0])
        s["playback"] = RANDOM
        draws = [gallery_slide(s, i) for i in range(120)]
        self.assertEqual(set(draws), set(items))
        s["photos"] = ["assets/abc", "assets/def"]
        self.assertEqual([gallery_slide(s, i) for i in range(120)], draws)
        s["weighting"] = BY_COLLECTION
        groups = [PHOTOS if isinstance(i, int) else "Space" if i in COLLECTIONS["Space"] else "Dali"
                  for i in (gallery_slide(s, n) for n in range(120))]
        for start in range(0, len(groups), 3):
            self.assertCountEqual(groups[start:start+3], s["collections"])
        self.assertTrue(all(a != b for a, b in zip(groups, groups[1:])))

    def test_equal_collections_alternate_even_with_one_photo(self):
        s = gallery(playback=RANDOM, collections=[ALL, PHOTOS], photos=["a.png"], weighting=BY_COLLECTION)
        self.assertEqual(sum(gallery_slide(s, i) == 0 for i in range(9999, 10099)), 50)
        s["photos"] = []
        self.assertEqual(gallery_slide(s, 5), random_image("All", 5))
        s["collections"] = []
        self.assertIsNone(gallery_slide(s, 5))

    @patch("led_matrix.modules.gallery.prefetch")
    def test_slide_metadata_follows_actual_selection_and_display_adjustments(self, prefetch):
        layer = Window("g", "gallery", 0, 0, 128, 64, settings={"mode": "auto"})
        display = Window("d", "display", 0, 0, 128, 128, settings={"brightness": 55, "contrast": 130})
        layout = Layout([layer, display])

        def metadata(seconds=0):
            return render(layout, datetime.fromtimestamp(seconds), 0, Path(".")).info.get("gallery")

        self.assertEqual(metadata(), dict(title="Rose Arch", style="Waterhouse", theme=None))
        self.assertEqual(metadata(40), dict(title="Indigo Wave", style="Japan", theme=None))
        layer.settings.update(playback=RANDOM, collections=["Dali"])
        expected = image_title(random_image("Dali", 5))
        self.assertEqual(metadata(50), dict(title=expected, style="Dali", theme=None))
        layer.settings.update(playback=SINGLE, image="Orthanc", collections=[ALL])
        self.assertEqual(metadata(), dict(title="Orthanc", theme="Fantasy", style=None))
        display.settings.update(pattern="test")
        self.assertIsNone(metadata())
        display.visible = layer.visible = False
        self.assertIsNone(metadata())
        layer.visible = True
        layer.settings.update(collections=[])
        self.assertIsNone(metadata())

    @patch("led_matrix.modules.gallery.prefetch")
    def test_photo_rendering_and_scaled_prefetch(self, prefetch):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for color in ("red", "blue"):
                Image.new("RGB", (20, 40), color).save(directory / (color + ".png"))
            s = {"collections": [PHOTOS], "photos": ["red.png", "blue.png"], "mode": "fill", "zoom": 120}
            layout = Layout([Window("g", "gallery", 0, 0, 128, 128, settings=s)])
            for t, rgb in [(0, (255, 0, 0)), (10, (0, 0, 255))]:
                frame = render(layout, datetime.fromtimestamp(t), 0, directory)
                self.assertEqual(frame.getpixel((0, 0)), rgb)
                self.assertEqual(frame.info["gallery"], dict(title=f"Photo {t // 10 + 1}", style=None, theme=None))
            prefetch.assert_called_with(directory / "red.png", (128, 128), "fill", Image.Resampling.LANCZOS, 120)
            s.update(playback=SINGLE, image="photo:1")
            self.assertEqual(render(layout, datetime.fromtimestamp(0), 0, directory).getpixel((0, 0)), (0, 0, 255))

    def test_validation(self):
        for invalid in ({"collections": [ALL, "Space"]}, {"collections": [STYLES, "Klimt"]},
                        {"collections": ["Space", "Space"]}, {"collections": [[]]}, {"collections": "All"},
                        {"photos": [None]}, {"image": "photo:-1"}, {"image": "photo:0"}, {"image": "missing"}):
            with self.subTest(settings=invalid), self.assertRaises(ValueError):
                gallery(**invalid)

    def test_sync_uploads_each_photo_and_remaps_missing_inactive_references(self):
        window = Window("g", "gallery", 0, 0, 8, 8, visible=False,
                        settings={"photos": ["missing", "a", "b"], "image": "photo:2", "collections": [PHOTOS]})
        scenes = LayoutSets.single(Layout([window]))
        publisher = Publisher(Path("."), 8765)
        self.addCleanup(publisher.close)
        with patch.object(publisher, "upload", side_effect=[FileNotFoundError(), "assets/a", "assets/b"]), \
                patch.object(publisher, "request") as send:
            publisher.publish(scenes.to_dict())
        uploaded = json.loads(send.call_args.args[2])["windows"][0]["settings"]
        self.assertEqual(uploaded["photos"], ["assets/a", "assets/b"])
        self.assertEqual(uploaded["image"], "photo:1")
        self.assertEqual(window.settings["photos"], ["missing", "a", "b"])
