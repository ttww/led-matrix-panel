import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from led_matrix.art_catalog import IMAGES, load_catalog, markdown, verify
from led_matrix.modules.art import ART_STYLES, THEMES, image_title


class ArtCatalogTests(unittest.TestCase):
    def test_optional_wide_sibling_is_verified_without_adding_a_slide(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            master = root / "theme/test.png"
            wide = master.parent / "wide" / master.name
            wide.parent.mkdir(parents=True)
            Image.new("RGB", (2048, 2048)).save(master)
            item = {"file": "theme/test.png"}
            data = {"images": [item]}
            verify(root, data, refresh=True)
            self.assertNotIn("wide", item)
            Image.new("RGB", (3640, 2048)).save(wide)
            verify(root, data, refresh=True)
            self.assertEqual(item["wide"]["width"], 3640)
            self.assertEqual(len(data["images"]), 1)
            verify(root, data)
            Image.new("RGB", (3640, 2048), "blue").save(wide)
            with self.assertRaisesRegex(ValueError, "Stale landscape"):
                verify(root, data)
            Image.new("RGB", (1280, 720)).save(wide)
            with self.assertRaisesRegex(ValueError, "3640 × 2048"):
                verify(root, data, refresh=True)
            wide.rename(wide.with_name("unrelated.png"))
            with self.assertRaisesRegex(ValueError, "Catalog and files differ"):
                verify(root, data)

    def test_wide_versions_preserve_every_master_pixel(self):
        for item in load_catalog()["images"]:
            if "wide" not in item:
                continue
            master = IMAGES / item["file"]
            with self.subTest(file=item["file"]), Image.open(master) as square, \
                    Image.open(master.parent / "wide" / master.name) as wide:
                self.assertEqual(wide.size, (3640, 2048))
                self.assertEqual(wide.mode, square.mode)
                self.assertTrue(wide.crop((796, 0, 2844, 2048)).tobytes() == square.tobytes(),
                                "The landscape center differs from the original")

    def test_catalog_matches_deployed_masters_and_archive(self):
        data = load_catalog()
        verify(IMAGES, data)
        doc = IMAGES.parent / "docs/artwork-catalog.md"
        self.assertEqual(markdown(data), doc.read_text(encoding="utf-8"))
        archive = IMAGES.parent / "archive/artwork-512"
        expected = {item["file"]: item["generation"]["original_sha256"]
                    for item in data["images"] if "original_sha256" in item.get("generation", {})}
        listed = {name: digest for digest, name in
                  (line.split("  ", 1) for line in (archive / "SHA256SUMS").read_text().splitlines())}
        self.assertEqual(listed, expected)
        self.assertEqual(len(expected), 420)
        originals = {p.relative_to(archive).as_posix() for p in archive.rglob("*.png")}
        if not originals:
            return  # Fresh checkouts include only the checksum manifest.
        self.assertEqual(set(expected), originals)
        for name, digest in expected.items():
            self.assertEqual(hashlib.sha256((archive / name).read_bytes()).hexdigest(), digest, name)

    def test_every_image_has_one_description_in_its_category(self):
        catalog = Path(__file__).resolve().parents[1] / "docs" / "artwork-catalog.md"
        expected = [(category, image_title(path))
                    for category, paths in {**THEMES, **ART_STYLES}.items()
                    for path in paths]
        self.assertEqual(len(expected), len({title for _, title in expected}))
        entries = []
        for line in catalog.read_text(encoding="utf-8").splitlines():
            if line.startswith("| ") and not line.startswith(("| Category |", "| ---")):
                category, title, subject = line.strip("| ").split(" | ")
                self.assertTrue(subject.strip(), title)
                entries.append((category, title))
        self.assertCountEqual(entries, expected)
