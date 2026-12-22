"""Offline 4× comparison for the square 512 px artwork library."""

import argparse
import hashlib
import json
import shutil
import statistics
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image
import spandrel
import torch

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "archive/artwork-512"
OUT = HERE / "results"
MODELS = {
    "x4plus": ("v0.1.0", "RealESRGAN_x4plus.pth",
               "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1"),
    "anime": ("v0.2.2.4", "RealESRGAN_x4plus_anime_6B.pth",
              "f872d837d3c90ed2e05227bed711af5671a6fd1c9f7d7e91c911a61f155e99da"),
}
SAMPLES = (
    "styles/klimt/jeweled-peacock.png",
    "styles/van-gogh/starry-village.png",
    "styles/bauhaus/diagonal-rhythm.png",
    "wildlife/jungle-tiger.png",
    "retro-pixel-art/pixel-observatory.png",
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def weights(key, download):
    release, name, sha = MODELS[key]
    path = HERE / "models" / name
    if not path.exists() and download:
        path.parent.mkdir(exist_ok=True)
        url = f"https://github.com/xinntao/Real-ESRGAN/releases/download/{release}/{name}"
        temp = path.with_suffix(".part")
        try:
            urllib.request.urlretrieve(url, temp)
            if digest(temp) != sha:
                raise ValueError(f"Unexpected download for {name}")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    if not path.is_file() or digest(path) != sha:
        raise ValueError(f"Missing or invalid {path}. Remove invalid weights and run with --download.")
    return path


def load_model(key, device, download):
    state = torch.load(weights(key, download), map_location="cpu", weights_only=True)
    model = spandrel.ModelLoader().load_from_state_dict(state)
    if model.scale != 4 or model.input_channels != 3:
        raise ValueError("Expected an RGB 4× network")
    return model.eval().to(device)


def source(path):
    with Image.open(path) as im:
        if im.size != (512, 512) or im.mode != "RGB":
            raise ValueError(f"Expected an original 512 × 512 RGB image: {path}")
        return im.copy()


def evaluate(original, path):
    with Image.open(path) as image:
        if image.size != (2048, 2048) or image.mode != "RGB":
            raise ValueError(f"Unexpected output: {path}")
        # A round trip measures source consistency, not perceived quality.
        reduced = image.resize(original.size, Image.Resampling.BOX)
        error = np.asarray(reduced, dtype=np.float32) - np.asarray(original)
        return {"mae": round(float(np.abs(error).mean()), 3), "bytes": path.stat().st_size}


def sample_memory(stop, peaks):
    while not stop.wait(.05):
        peaks["tensor"] = max(peaks["tensor"], torch.mps.current_allocated_memory())
        peaks["driver"] = max(peaks["driver"], torch.mps.driver_allocated_memory())


@torch.inference_mode()
def upscale(model, image, device):
    rgb = torch.from_numpy(np.array(image)).permute(2, 0, 1).unsqueeze(0).float().div_(255)
    output = model(rgb.to(device))
    return Image.fromarray(output[0].clamp(0, 1).mul(255).round().byte().permute(1, 2, 0).cpu().numpy())


def destination(method, name):
    path = OUT / method / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Fetch missing weights from upstream")
    parser.add_argument("--device", choices=["cpu", "mps"], default="mps" if torch.backends.mps.is_available() else "cpu")
    args = parser.parse_args()
    start = time.perf_counter()
    report = {"device": args.device, "torch": torch.__version__, "inputs": {}, "models": {}, "images": {}}
    for name in SAMPLES:
        original = source(SOURCE / name)
        report["inputs"][name] = digest(SOURCE / name)
        shutil.copyfile(SOURCE / name, destination("original", name))
        target = destination("lanczos", name)
        subprocess.run(["magick", str(SOURCE / name), "-filter", "Lanczos", "-resize", "2048x2048",
                        "-depth", "8", str(target)], check=True)
        report["images"][name] = {"lanczos": evaluate(original, target)}
    for key in MODELS:
        print(f"Loading {key} on {args.device}", flush=True)
        model = load_model(key, args.device, args.download)
        peaks = {"driver": 0, "tensor": 0}
        stop = threading.Event()
        monitor = threading.Thread(target=sample_memory, args=(stop, peaks), daemon=True)
        if args.device == "mps":
            monitor.start()
        times = []
        try:
            for name in SAMPLES:
                t = time.perf_counter()
                original = source(SOURCE / name)
                result = upscale(model, original, args.device)
                inference = time.perf_counter() - t
                path = destination(key, name)
                result.save(path, compress_level=3)
                times.append(time.perf_counter() - t)
                metrics = evaluate(original, path)
                metrics.update(seconds=round(times[-1], 3), inference_seconds=round(inference, 3))
                report["images"][name][key] = metrics
                print(key, name, metrics, flush=True)
        finally:
            stop.set()
            if monitor.is_alive():
                monitor.join()
        summary = {"mean_seconds": statistics.mean(times), "sampled_mps_peak_bytes": peaks,
                   "minutes_for_420": sum(times) / len(times) * 420 / 60}
        report["models"][key] = summary
        print(summary, flush=True)
        del model
        if args.device == "mps":
            torch.mps.empty_cache()
    report["total_seconds"] = time.perf_counter() - start
    (OUT / "metrics.json").write_text(json.dumps(report, indent=2) + "\n")
    write_viewer(report)


def write_viewer(report):
    template = (HERE / "compare.html").read_text()
    (OUT / "index.html").write_text(template.replace("/*REPORT*/null", json.dumps(report)))


if __name__ == "__main__":
    main()
