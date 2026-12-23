"""ART metadata shared by the renderer, deployment checks and catalog generator."""

import argparse
import hashlib
import json
import re
import shutil
import struct
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
# Wheels bundle the external image tree as package data.
IMAGES = PACKAGE / "images"
if not (IMAGES / "catalog.json").is_file():
    IMAGES = PACKAGE.parents[1] / "images"

HEADER = """# Art widget catalog

Generated from [images/catalog.json](../images/catalog.json). Edit the JSON and
run `python3 src/led_matrix/art_catalog.py --refresh` to update this list.

Create new masters at **2048 × 2048 pixels (1:1)** in PNG format.
Store **3640 × 2048** monitor versions under `wide/` next to each master
using the same filename. Keep the master pixel-identical in the center
and extend the scene by 796 pixels on each side.

Search across categories for the main subject and setting before adding a motif.
Titles match the Image menu. Artist names indicate inspiration.

| Category | Title | Subject |
| --- | --- | --- |
"""


def load_catalog(root=IMAGES):
    data = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
    if data["version"] != 1 or not data["images"]:
        raise ValueError("Empty or unsupported ART catalog")
    titles, files = set(), set()
    for item in data["images"]:
        name = item["file"]
        if (not re.fullmatch(r"[a-z0-9-]+(?:/[a-z0-9-]+)+\.png", name)
                or "wide" in Path(name).parts[:-1]
                or item["id"] != name[:-4] or name in files or name.startswith("seasonal/")):
            raise ValueError(f"Invalid or duplicate artwork path or ID: {name}")
        title = item["title"]
        group = item.get("style") or item["category"]
        if (title.casefold() in titles or (item["category"] == "Art") != bool(item.get("style"))
                or any(not text.strip() or "|" in text or not text.isprintable()
                       for text in (title, group, item["description"]))):
            raise ValueError(f"Invalid or duplicate artwork metadata: {title}")
        titles.add(title.casefold())
        files.add(name)
    return data


def markdown(data):
    entries = [(i.get("style") or i["category"], i["title"], i["description"]) for i in data["images"]]
    return HEADER + "".join(f"| {category} | {title} | {subject} |\n"
                            for category, title, subject in sorted(entries))


def metadata(path, *, wide=False):
    content = path.read_bytes()
    if content[:8] != b"\x89PNG\r\n\x1a\n" or content[12:16] != b"IHDR":
        raise ValueError(f"Not a PNG: {path}")
    width, height = struct.unpack(">II", content[16:24])
    expected_width = 3640 if wide else 2048
    if (width, height) != (expected_width, 2048):
        raise ValueError(f"Expected {expected_width} × 2048: {path}")
    return {"width": width, "height": height, "sha256": hashlib.sha256(content).hexdigest()}


def verify(root, data, refresh=False):
    names = {p for p in root.rglob("*.png")
             if p.relative_to(root).parts[0] != "seasonal"}
    expected = set()
    for item in data["images"]:
        master = root / item["file"]
        expected.add(master)
        variant = master.parent / "wide" / master.name
        if "wide" in item or (refresh and variant in names):
            expected.add(variant)
    diff = names.symmetric_difference(expected)
    if diff:
        raise ValueError(f"Catalog and files differ: {sorted(p.relative_to(root).as_posix() for p in diff)}")
    for item in data["images"]:
        master = root / item["file"]
        actual = metadata(master)
        if refresh:
            item.update(actual)
        elif any(item.get(k) != v for k, v in actual.items()):
            raise ValueError(f"Stale image metadata: {item['file']}")
        variant = master.parent / "wide" / master.name
        if variant in names:
            actual = metadata(variant, wide=True)
            if refresh:
                item["wide"] = actual
            elif item.get("wide") != actual:
                raise ValueError(f"Stale landscape metadata: {variant}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Update dimensions, hashes and Markdown")
    parser.add_argument("--export", type=Path, help="Copy verified masters into this directory")
    args = parser.parse_args()
    data = load_catalog()
    verify(IMAGES, data, args.refresh)
    doc = IMAGES.parent / "docs/artwork-catalog.md"
    if args.refresh:
        (IMAGES / "catalog.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        doc.write_text(markdown(data), encoding="utf-8")
    elif doc.is_file() and doc.read_text(encoding="utf-8") != markdown(data):
        raise ValueError("Refresh docs/artwork-catalog.md from images/catalog.json")
    if args.export:
        for item in data["images"]:
            target = args.export / item["file"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(IMAGES / item["file"], target)
    wide_count = sum("wide" in item for item in data["images"])
    print(f"Verified {len(data['images'])} ART masters and {wide_count} landscape variants.")


if __name__ == "__main__":
    main()
