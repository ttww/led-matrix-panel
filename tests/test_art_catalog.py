import unittest
from pathlib import Path

from led_matrix.modules.art import ART_STYLES, THEMES, image_title


class ArtCatalogTests(unittest.TestCase):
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
