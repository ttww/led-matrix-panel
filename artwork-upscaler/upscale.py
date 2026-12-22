"""Resumable, full-frame x4plus inference from the lossless archive."""

import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark import HERE, MODELS, digest, evaluate, load_model, source, torch, upscale

ROOT = HERE.parent
ARCHIVE = ROOT / "archive/artwork-512"
OUTPUT = ROOT / "images"
RECORD = HERE / "results/migration.json"


def prepared_source(path, repair):
    if not repair:
        return source(path)
    if repair != "mirror-bottom-478":
        raise ValueError(f"Unknown source repair: {repair}")
    # The motif is centered at (256, 239). Take its square and blend a
    # reflection of the top edge into the last 28 rows, retaining the center.
    with TemporaryDirectory() as work:
        result = Path(work) / "input.png"
        subprocess.run([
            "magick", str(path), "-crop", "478x478+17+0", "+repage",
            "(", "+clone", "-flip", "(", "-size", "478x450", "xc:black",
            "-size", "478x18", "gradient:black-white", "-size", "478x10", "xc:white",
            "-append", ")", "-compose", "CopyOpacity", "-composite", ")",
            "-compose", "over", "-composite", "-resize", "512x512", "-depth", "8",
            "PNG24:" + str(result),
        ], check=True)
        return source(result)


def save(image, original, path, sha, repair=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".part")
    try:
        image.save(temp, format="PNG", compress_level=3)
        info = evaluate(original, temp)
        if image.getextrema() == ((0, 0),) * 3:
            raise ValueError(f"Empty output: {path}")
        info.update(source_sha256=sha, sha256=digest(temp), model_sha256=MODELS["x4plus"][2])
        if repair:
            info["repair"] = repair
        temp.replace(path)
        return info
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu", choices=["cpu", "mps"])
    args = parser.parse_args()
    start = time.monotonic()
    files = sorted(ARCHIVE.rglob("*.png"))
    if not files:
        raise SystemExit("Empty artwork archive")
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    records = json.loads(RECORD.read_text()) if RECORD.exists() else {}
    catalog = json.loads((OUTPUT / "catalog.json").read_text(encoding="utf-8"))
    published = {entry["file"]: entry for entry in catalog["images"]}
    model = None
    print(f"RealESRGAN_x4plus on {args.device}, {len(files)} inputs", flush=True)

    def commit(index, name, future):
        records[name] = future.result()
        temp = RECORD.with_suffix(".tmp")
        temp.write_text(json.dumps(records, indent=2) + "\n")
        temp.replace(RECORD)
        print(f"{index}/{len(files)} {time.monotonic()-start:.1f}s {name}", flush=True)

    pending = None
    with ThreadPoolExecutor(max_workers=1) as writer:
        for index, path in enumerate(files, 1):
            name = path.relative_to(ARCHIVE).as_posix()
            dest = OUTPUT / name
            sha = digest(path)
            item = published[name]
            origin = item["generation"]
            repair = origin.get("repair")
            if sha != origin["original_sha256"]:
                raise SystemExit(f"Archive hash mismatch: {path}")
            if dest.exists():
                entry = records.get(name, {})
                actual = digest(dest)
                recorded = (entry.get("source_sha256") == sha and entry.get("sha256") == actual
                            and entry.get("model_sha256") == MODELS["x4plus"][2]
                            and entry.get("repair") == repair)
                released = (origin.get("original_sha256") == sha and item.get("sha256") == actual
                            and origin.get("upscaler") == "RealESRGAN_x4plus")
                if recorded or released:
                    continue
                raise SystemExit(f"Refusing to overwrite an unverified master: {dest}")
            if model is None:
                model = load_model("x4plus", args.device, args.download)
            original = prepared_source(path, repair)
            result = upscale(model, original, args.device)
            if pending:
                commit(*pending)
            pending = index, name, writer.submit(save, result, original, dest, sha, repair)
        if pending:
            commit(*pending)


if __name__ == "__main__":
    main()
