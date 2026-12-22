# Artwork upscaler

Local Real-ESRGAN migration and five-image comparison. This standalone
project reads original RGB PNGs from `../archive/artwork-512`.
The LED renderer, package and deployment script do not load this directory.
All inference uses the 512 × 512 sources directly. The 2048 × 2048 Lanczos
export is only a comparison baseline.

## Restore the originals

Git tracks the checksum list in `archive/artwork-512/` and ignores the local
PNGs. To populate an empty archive from a checkout with the pre-migration
commit available, run these commands from the repository root.

```sh
git archive 304729d487aff492acd59019400a14f67f03e187 'src/led_matrix/artwork/*/*.png' | tar -xf - -C archive/artwork-512 --strip-components=3
(cd archive/artwork-512 && shasum -a 256 -c SHA256SUMS)
```

This restores the 420 gallery originals and excludes the two seasonal sprites.

## Run on Apple silicon

From this directory, with Python 3.12 and ImageMagick 7 available:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python benchmark.py --download
open results/index.html
```

The first run downloads missing weights from the official releases of
[RealESRGAN x4plus](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.1.0)
and [RealESRGAN x4plus Anime 6B](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.2.4).
The script checks SHA-256 before loading weights with PyTorch and Spandrel.
Run `.venv/bin/python benchmark.py` for subsequent offline comparisons.
The default device is Metal (MPS) when available, otherwise CPU. Use
`--device cpu` to force CPU inference. The test uses full frames at float32
without cropping, face restoration or a second enlargement.

## Rebuild missing masters

From this directory, run the following commands after setup.

```sh
.venv/bin/python upscale.py --download
python3 ../src/led_matrix/art_catalog.py --refresh
```

The migration uses only x4plus, including for pixel art. It reads the 512 px
archive and writes square PNGs to the same relative paths under `../images/`.
Each output is decoded and checked before publication. Progress and validation
metrics are saved atomically to `results/migration.json`. Resume with the same
command. Existing files must match the migration log or the published catalog.
Move a damaged master aside before rebuilding it. Keep the archived originals
and their checksum list unchanged.

## View and interpret results

Open `results/index.html` directly in a browser. Select a thumbnail, drag any
panel to pan all views together, and switch between Fit and detail zoom.
At 100% a source pixel spans four CSS pixels. The PNG links open full files.
The entire results folder is portable. Keep the subfolders together.

Rerunning replaces the five samples under `results/`. The original files
and the existing export remain unchanged. The script uses ImageMagick to create a fresh Lanczos baseline in the results folder. Git ignores weights, the virtual environment and results.

`results/metrics.json` contains source hashes, output sizes, timings and
sampled Metal allocation peaks. Per-image timing includes decoding, inference,
transfer back to CPU and PNG encoding. It excludes model loading and
validation. The first inference includes warm-up. Memory is sampled every
50 ms. Driver allocation includes caches and can persist between models.
Round-trip error compares the 4 × 4 pixel averages to the original RGB
values. It cannot measure fidelity to an unknown high-resolution original.

## Five-image trial on Apple M3 Pro

| Method | Mean per PNG | Estimate for 420 | Sampled Metal driver peak |
| --- | ---: | ---: | ---: |
| x4plus | 3.16 s | 22.1 min | 4.41 GB |
| Anime 6B | 0.96 s | 6.7 min | 4.37 GB |

The estimates extrapolate five images and exclude review time. x4plus
retained more texture in Jeweled Peacock, Starry Village and Jungle Tiger.
Anime 6B gave Diagonal Rhythm crisp geometric edges. Both changed the
telescope outline in Pixel Observatory. Use the archived originals for work requiring
exact source fidelity or an unchanged pixel grid.

## Source edge repair

For entries marked `generation.repair = "mirror-bottom-478"`, the archived
source has a 21 px strip of another motif along the bottom. ImageMagick
extracts a 478 px square around the actual center, blends the mirrored top
edge into the lowest 28 rows and normalizes it to 512 × 512 before x4plus.
The archive digest always refers to the unmodified source. No model or
ImageMagick installation is required on the receiver.
