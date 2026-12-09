import argparse
from datetime import datetime
from functools import partial
from pathlib import Path

from .weather import fetch
from .layout import Layout
from .render import MODULES, render


def main():
    parser = argparse.ArgumentParser(description="Preview the 128 × 128 house display")
    parser.add_argument("--layout", type=Path, default=Path("layout.json"))
    parser.add_argument("--output", choices=["window", "png", "receiver"], default="window")
    parser.add_argument("--png", type=Path, default=Path("preview.png"))
    parser.add_argument("--scale", type=int, choices=range(2, 13), default=5)
    parser.add_argument("--port", type=int, default=8765, help="Receiver HTTP port")
    parser.add_argument("--bind", default="127.0.0.1", help="Receiver listen address")
    parser.add_argument("--receiver-dir", type=Path, default=Path(".receiver"))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Expected a port between 1 and 65535")
    path = args.layout.resolve()
    try:
        if args.output == "receiver":
            from .receiver import serve
            serve(args.receiver_dir.resolve(), args.port, args.bind)
            return
        layout = Layout.load(path, MODULES) if path.exists() else Layout.demo()
        if args.output == "png":
            render(layout, datetime.now().astimezone(), 0, path.parent, fetch, partial(fetch, daily=True)).save(args.png, format="PNG")
            return
    except (ValueError, OSError) as exc:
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
    Simulator(root, layout, path, args.scale, args.port)
    root.mainloop()


if __name__ == "__main__":
    main()
