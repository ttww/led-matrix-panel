import argparse
from datetime import datetime
from functools import partial
from pathlib import Path

from .weather import fetch
from .layout import Layout
from .registry import MODULES
from .render import render


def main():
    parser = argparse.ArgumentParser(description="Preview the 128 × 128 house display")
    parser.add_argument("--layout", type=Path, default=Path("layout.json"))
    parser.add_argument("--output", choices=["window", "png", "receiver", "matrix"], default="window")
    parser.add_argument("--png", type=Path, default=Path("preview.png"))
    parser.add_argument("--scale", type=int, choices=range(2, 13), default=5)
    parser.add_argument("--port", type=int, default=8765, help="Receiver HTTP port")
    parser.add_argument("--bind", default="127.0.0.1", help="Receiver listen address")
    parser.add_argument("--receiver-dir", type=Path, default=Path(".receiver"))
    parser.add_argument("--rows", type=int, default=64, help="Physical panel rows")
    parser.add_argument("--cols", type=int, default=64, help="Physical panel columns")
    parser.add_argument("--chain", type=int, default=2, help="Panels chained per parallel output")
    parser.add_argument("--parallel", type=int, default=2, help="Parallel panel outputs")
    parser.add_argument("--hardware-mapping", default="regular", help="Matrix HAT GPIO mapping")
    parser.add_argument("--brightness", type=int, default=100, help="Matrix brightness (1-100)")
    parser.add_argument("--gpio-slowdown", type=int, choices=range(0, 5), help="Slow down GPIO writes (0-4); try 2-4 on a fast Pi")
    parser.add_argument("--pwm-bits", type=int, choices=range(1, 12), help="Colour depth in bits (1-11); lower is more stable")
    parser.add_argument("--pwm-lsb-ns", type=int, help="PWM least significant bit pulse in ns; higher is more stable")
    parser.add_argument("--refresh-limit", type=int, help="Limit the refresh rate in Hz (0 = unlimited)")
    parser.add_argument("--no-hardware-pulse", action="store_true", help="Disable hardware pulsing (needed if the sound module is loaded)")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Expected a port between 1 and 65535")
    path = args.layout.resolve()
    try:
        if args.output == "receiver":
            from .receiver import serve
            serve(args.receiver_dir.resolve(), args.port, args.bind)
            return
        if args.output == "matrix":
            from .hardware import serve
            if min(args.rows, args.cols, args.chain, args.parallel) < 1:
                parser.error("Matrix dimensions, chain and parallel must be positive")
            if not 1 <= args.brightness <= 100:
                parser.error("Matrix brightness must be between 1 and 100")
            tuning = {"gpio_slowdown": args.gpio_slowdown, "pwm_bits": args.pwm_bits,
                      "pwm_lsb_nanoseconds": args.pwm_lsb_ns,
                      "limit_refresh_rate_hz": args.refresh_limit,
                      "disable_hardware_pulsing": True if args.no_hardware_pulse else None}
            serve(path, path.parent, args.rows, args.cols, args.chain,
                  args.parallel, args.hardware_mapping, args.brightness,
                  args.receiver_dir.resolve(), args.port, args.bind, tuning)
            return
        if args.output == "png":
            layout = Layout.load(path, MODULES) if path.exists() else Layout.demo()
            render(layout, datetime.now().astimezone(), 0, path.parent, fetch, partial(fetch, daily=True)).save(args.png, format="PNG")
            return
        from .layout_sets import LayoutSets
        layout_sets = LayoutSets.load(path, MODULES) if path.exists() else LayoutSets.single(Layout.demo())
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")

    try:
        import tkinter as tk
        from .simulator import Simulator
    except ImportError as exc:
        parser.exit(1, f"Window output requires Tk: {exc}\n")
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        parser.exit(1, f"Cannot open preview window: {exc}\n")
    Simulator(root, layout_sets, path, args.scale, args.port)
    root.mainloop()


if __name__ == "__main__":
    main()
