"""Render README figures using the application's native 128 × 128 output.

Run from the repository root: .venv/bin/python scripts/render_readme.py
Weather readings are fixed examples; no network or hardware is required.
"""
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from led_matrix.layout import Layout, Window
from led_matrix.modules.life import Life
from led_matrix.modules.mandelbrot import CYCLE_FRAMES, FPS
from led_matrix.modules.retro_runner import LOOP_SECONDS, RUNNER_STYLE
from led_matrix.modules.sayings import CATALOGS, lines_for
from led_matrix.modules.seasonal import SCENES
from led_matrix.modules.ticker import SPEED, line_for_slot, rendered_width
from led_matrix.registry import MODULES
from led_matrix.render import render
from led_matrix.typography import font_path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "previews/readme"
FONT = ROOT / "src/led_matrix/fonts/ibmplexmono/IBMPlexMono-Medium.ttf"
NOW = datetime(2026, 12, 10, 10, 8, 24)


def full(module, **settings):
    return Layout([Window(module, module, 0, 0, 128, 128, settings=settings)])


def frame(layout, elapsed=2.4, **kwargs):
    return render(layout, NOW, elapsed, ROOT, weather_at=lambda _: (21, 2), **kwargs)


def figure(entries, filename, columns=3):
    """Arrange unmodified renderer output with plain descriptive captions."""
    scale, margin, gap, caption = 3, 24, 24, 48
    side = 128 * scale
    rows = (len(entries) + columns - 1) // columns
    image = Image.new("RGB", (margin*2 + columns*side + (columns-1)*gap,
                              margin*2 + rows*(side+caption) + (rows-1)*gap), "#101418")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(FONT), 20)
    for index, (pixels, label) in enumerate(entries):
        x = margin + (index % columns)*(side+gap)
        y = margin + (index // columns)*(side+caption+gap)
        image.paste(pixels.resize((side, side), Image.Resampling.NEAREST), (x, y))
        draw.text((x, y+side+14), label, font=font, fill="#cad0d5")
    image.save(OUT / filename, optimize=True)


def eyes_clock_preview():
    layout = Layout.load(ROOT / "examples/eyes-clock.json", MODULES)
    start = NOW.replace(hour=11, minute=3)
    forecast = [(start.date(), 4, 8, 61)]
    frames = []
    palette = None
    for step in range(120):
        elapsed = step / 20
        image = render(layout, start + timedelta(seconds=elapsed), elapsed, ROOT / "examples",
                       weather_at=lambda _: (7, 61), forecast_at=lambda _: forecast)
        # A shared palette keeps static pixels unchanged when the eyes blink.
        if palette is None:
            palette = image.quantize()
        pixels = image.quantize(palette=palette, dither=Image.Dither.NONE)
        frames.append(pixels.resize((384, 384), Image.Resampling.NEAREST))
    frames[0].save(OUT / "eyes-clock.gif", save_all=True, append_images=frames[1:],
                   duration=50, loop=0)


def sayings_clock_preview():
    """Show one complete two-pass cycle per language, with staggered pauses."""
    layout = Layout.load(ROOT / "examples/sayings-clock.json", MODULES)
    gallery, _, ticker, display = layout.windows
    settings = ticker.settings
    languages = tuple(settings["languages"])
    lines = lines_for(languages)
    samples = int(display.settings["render_resolution"]) // 128
    path = font_path(settings, ROOT)
    start = NOW.replace(hour=18, minute=42, second=0)
    # Pin the examples so the README does not change with the system clock.
    examples = [
        ("de", "76", 0, 3, ["Ringed Planet", "Comet Tail", "Spiral Galaxy", "Red Crescent",
                            "Moon Voyage", "Orbital Station", "Black Hole"]),
        ("en", "159", 1, 21, ["Rooftop Cat", "Midnight Diner", "Red Umbrella",
                              "Blue Morpho", "Humpback Whale", "Lime Frog"]),
    ]
    for language, key, first_pass, inset, artwork in examples:
        target = CATALOGS[language][key]
        slot = next(i for i in range(len(lines) * len(languages)) if line_for_slot(lines, i) == target)
        span = ticker.width + rendered_width(target, 15, path, samples)
        duration = span * settings["plays"] + settings["pause"] * SPEED
        phase = first_pass * span + ticker.width - inset
        frames = []
        for step in range(duration):
            elapsed = step / SPEED
            index = step // (gallery.settings["interval"] * SPEED)
            gallery.settings.update(playback="Single Image", image=artwork[index % len(artwork)])
            # Start mid-scroll so the static first frame already shows the words.
            state = {ticker.id: dict(languages=languages, slot=slot, start=0, opened=0)}
            image = render(layout, start + timedelta(seconds=elapsed), (phase + step) % duration / SPEED,
                           ROOT, layer_states=state, ambient_lux=1000, native=True)
            frames.append(image)

        # Sample the entire sequence so the gallery and moving text share a stable palette.
        samples_rgb = frames[::SPEED]
        strip = Image.new("RGB", (128, 128 * len(samples_rgb)))
        for i, image in enumerate(samples_rgb):
            strip.paste(image, (0, i * 128))
        palette = strip.quantize()
        pixels = [image.quantize(palette=palette, dither=Image.Dither.NONE).resize(
            (384, 384), Image.Resampling.NEAREST) for image in frames]
        pixels[0].save(OUT / f"sayings-clock-{language}.gif", save_all=True,
                       append_images=pixels[1:], duration=1000 // SPEED, loop=0)


def seasonal_preview():
    layouts = [full("seasonal", style=style) for style in SCENES if style != RUNNER_STYLE]
    frames = []
    for step in range(52):
        image = Image.new("RGB", (len(layouts) * 128, 128))
        for index, layout in enumerate(layouts):
            image.paste(frame(layout, step / 10 + 1), (index * 128, 0))
        frames.append(image)
    frames[0].save(OUT / "seasonal.gif", save_all=True, append_images=frames[1:],
                   duration=100, loop=0)


def runner_preview():
    layout = full("seasonal", style=RUNNER_STYLE)
    frames = [frame(layout, step / 20).resize((256, 256), Image.Resampling.NEAREST)
              for step in range(LOOP_SECONDS * 20)]
    frames[0].save(OUT / "retro-runner.gif", save_all=True, append_images=frames[1:],
                   duration=50, loop=0)


def weather_preview():
    layout = Layout.load(ROOT / "examples/weather-dashboard.json", MODULES)
    sample_time = datetime(2026, 8, 15, 12, 47)
    readings = [(sample_time.date() + timedelta(days=index), low, high, code)
                for index, (low, high, code) in enumerate(
                    ((19, 31, 0), (18, 30, 0), (17, 26, 3), (16, 23, 61), (18, 28, 2)))]
    image = render(layout, sample_time, 0, ROOT, weather_at=lambda _: (30, 0),
                   forecast_at=lambda _: readings)
    image.save(OUT / "weather-dashboard.png")


def art_preview():
    examples = (
        ("Rose Arch", "Waterhouse / Rose Arch"),
        ("Indigo Wave", "Japan / Indigo Wave"),
        ("Deco Skyline", "Art Deco / Deco Skyline"),
        ("Cubist Still Life", "Cubism / Still Life"),
        ("Orthanc", "Fantasy / Orthanc"),
        ("Ringed Planet", "Space / Ringed Planet"),
    )
    figure([(frame(full("art", image=title)), label) for title, label in examples],
           "art-styles.png")


def mandelbrot_preview():
    layout = full("mandelbrot")
    duration = CYCLE_FRAMES / FPS
    figure([
        (frame(layout, 0), "Full set"),
        (frame(layout, duration * 1.5), "Branching filaments"),
        (frame(layout, duration * 3.375), "Double spiral"),
    ], "mandelbrot-tour.png")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    eyes_clock_preview()
    sayings_clock_preview()
    dashboard = Layout([
        Window("photo", "photo", 0, 0, 128, 128),
        Window("clock", "clock", 7, 7, 114, 29, settings={"style": "Flip"}),
        Window("weather", "weather", 58, 45, 66, 23),
        Window("date", "date", 4, 91, 120, 14,
               settings={"language": "en", "format": "%a, %d %b", "background": "#07131de6"}),
        Window("ticker", "ticker", 0, 111, 128, 17, content="128 x 128 RGB", settings={"size": 10}),
    ])
    figure([(frame(dashboard, 0), "Layer composition"),
            (frame(full("analog", style="Ocean")), "Analog clock / Ocean"),
            (frame(full("tesseract")), "4D hypercube projection")], "hero.png")

    # Seed the simulation explicitly so rebuilding produces the same figure.
    state = Life((64, 64), 0, 110, 5)
    state.random.seed(42)
    state.alive.clear()
    for _ in range(18):
        state.seed_pattern()
    life_layout = full("life", cell_size=2)
    states = {"life": state}
    for step in range(31):
        life_frame = frame(life_layout, step * 0.11, life_states=states)
    figure([(life_frame, "Conway's Game of Life"),
            (frame(full("eyes", style="Künstlich", color="#59c8ed")), "Eyes / artificial"),
            (frame(full("eyes", style="Echt")), "Eyes / natural")], "possibilities.png")

    entries = [(frame(full("analog", style=style)), f"Analog / {style}")
               for style in ("Classic", "Ocean", "Amber")]
    entries += [(frame(full("clock", style=style)), f"Digital / {style}")
                for style in ("Text", "Segment", "Flip")]
    figure(entries, "clock-styles.png")
    seasonal_preview()
    runner_preview()
    weather_preview()
    art_preview()
    mandelbrot_preview()


if __name__ == "__main__":
    main()
