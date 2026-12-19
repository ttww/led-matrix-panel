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
    parser.add_argument("--layout", type=Path)
    parser.add_argument("--output", choices=["window", "png", "receiver", "matrix"], default="window")
    parser.add_argument("--png", type=Path, default=Path("preview.png"))
    parser.add_argument("--scale", type=int, choices=range(2, 13), default=5)
    parser.add_argument("--port", type=int, default=8765, help="Receiver HTTP port")
    parser.add_argument("--bind", default="127.0.0.1", help="Receiver listen address")
    parser.add_argument("--receiver-dir", type=Path, default=Path(".receiver"))
    parser.add_argument("--rows", type=int, help="Physical panel rows (default: 64)")
    parser.add_argument("--cols", type=int, help="Physical panel columns (default: 64)")
    parser.add_argument("--chain", type=int, help="Panels chained per parallel output (default: 2)")
    parser.add_argument("--parallel", type=int, help="Parallel panel outputs (default: 2)")
    parser.add_argument("--hardware-mapping", help="Matrix HAT GPIO mapping (default: regular)")
    parser.add_argument("--pixel-mapper-config", help="Map the wired panels into a logical display")
    parser.add_argument("--panel-type", help="Panel chipset initialization")
    parser.add_argument("--multiplexing", type=int, help="Panel multiplexing mapping")
    parser.add_argument("--row-address-type", type=int, help="Panel row addressing protocol")
    parser.add_argument("--scan-mode", type=int, choices=(0, 1), help="Progressive or interlaced scan")
    parser.add_argument("--brightness", type=int, help="Matrix brightness (1-100, default: 100)")
    parser.add_argument("--gpio-slowdown", type=int, help="Slow down GPIO writes; try 2-4 on a fast Pi")
    parser.add_argument("--pwm-bits", type=int, choices=range(1, 12), help="Colour depth in bits (1-11); lower is more stable")
    parser.add_argument("--pwm-lsb-ns", type=int, help="PWM least significant bit pulse in ns; higher is more stable")
    parser.add_argument("--refresh-limit", type=int,
                        help="Cap the physical LED panel scan rate in Hz (0 = unlimited)")
    parser.add_argument("--no-hardware-pulse", action="store_true", help="Disable hardware pulsing (needed if the sound module is loaded)")
    parser.add_argument("--hardware-config", type=Path, help="Matrix hardware JSON reloaded on SIGHUP")
    parser.add_argument("--input-config", type=Path,
                        help="ESP32 serial input JSON (default: .hardware-inputs.json next to the layout)")
    parser.add_argument("--run-as", help="Non-root account for a privileged matrix launch")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Expected a port between 1 and 65535")
    path = (args.layout or Path("layout.json")).resolve()
    try:
        if args.output == "receiver":
            from .receiver import serve
            serve(args.receiver_dir.resolve(), args.port, args.bind,
                  initial_path=path if args.layout else None, initial_directory=path.parent)
            return
        if args.output == "matrix":
            from .matrix_service import serve_matrix

            cli_options = {
                "rows": args.rows, "cols": args.cols, "chain": args.chain,
                "parallel": args.parallel, "hardware_mapping": args.hardware_mapping,
                "pixel_mapper_config": args.pixel_mapper_config, "panel_type": args.panel_type,
                "multiplexing": args.multiplexing, "row_address_type": args.row_address_type,
                "scan_mode": args.scan_mode,
                "brightness": args.brightness, "gpio_slowdown": args.gpio_slowdown,
                "pwm_bits": args.pwm_bits, "pwm_lsb_nanoseconds": args.pwm_lsb_ns,
                "limit_refresh_rate_hz": args.refresh_limit,
                "disable_hardware_pulsing": True if args.no_hardware_pulse else None,
            }
            cli_options = {name: value for name, value in cli_options.items() if value is not None}
            config = args.hardware_config.resolve() if args.hardware_config else None
            serve_matrix(path, args.receiver_dir.resolve(), args.port, args.bind,
                         cli_options, config, args.run_as, args.input_config)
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
