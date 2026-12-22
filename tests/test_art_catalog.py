import hashlib
import unittest
from pathlib import Path

from led_matrix.art_catalog import IMAGES, load_catalog, markdown, verify
from led_matrix.modules.art import ART_STYLES, THEMES, image_title


class ArtCatalogTests(unittest.TestCase):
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
