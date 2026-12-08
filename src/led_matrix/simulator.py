"""Desktop preview and pixel-aligned layout editor."""

import os
import time
import tkinter as tk
from datetime import datetime
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageTk

from .weather import WeatherCache
from .layout import Layout, SIZE
from .settings import FIELDS, settings_for
from .render import MODULES, render


class Simulator:
    def __init__(self, root, layout, path, scale):
        self.root, self.layout, self.path, self.scale = root, layout, path, scale
        self.weather = WeatherCache()
        self.forecast = WeatherCache(daily=True)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.started = time.monotonic()
        self.edit = False
        self.drag = None
        self.selected = None
        root.title("House display")
        self.canvas = tk.Canvas(root, width=SIZE*scale, height=SIZE*scale,
                                highlightthickness=0, background="black")
        self.canvas.grid(row=0, column=0)
        self.image_id = self.canvas.create_image(0, 0, anchor="nw")
        self.panel = ttk.Frame(root, padding=10)
        ttk.Label(self.panel, text="Layers • front first").pack()
        self.rows = ttk.Frame(self.panel)
        self.rows.pack(fill="x")
        self.properties = ttk.LabelFrame(root, text="Properties", padding=6)
        self.traces = []
        self.active_id = tk.StringVar(root)
        for label, action in [("Up", lambda: self.reorder(1)),
                              ("Down", lambda: self.reorder(-1)),
                              ("Save layout", self.save), ("Reload layout", self.reload)]:
            ttk.Button(self.panel, text=label, command=action).pack(fill="x", pady=2)
        self.status = ttk.Label(root, text="E   Edit layout")
        self.status.grid(row=1, column=0, columnspan=3, sticky="w")
        root.bind("<KeyPress-e>", self.toggle_editor)
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.refresh_list()
        self.tick()

    def refresh_list(self):
        # Offer missing built-in modules in older layouts as disabled layers.
        modules = {w.module for w in self.layout.windows}
        ids = {w.id for w in self.layout.windows}
        for default in Layout.demo().windows:
            if default.module not in modules:
                while default.id in ids:
                    default.id += "-new"
                default.visible = False
                self.layout.windows.append(default)
                ids.add(default.id)
        self.active_id.set(self.selected.id if self.selected else "")
        for child in self.rows.winfo_children():
            child.destroy()
        for row, w in enumerate(reversed(self.layout.windows)):
            visible = tk.BooleanVar(self.rows, value=w.visible)
            ttk.Checkbutton(self.rows, variable=visible,
                            command=lambda window=w, var=visible: setattr(window, "visible", var.get())
                            ).grid(row=row, column=0)
            ttk.Radiobutton(self.rows, text=w.id, value=w.id, variable=self.active_id,
                            command=lambda window=w: self.select(window)).grid(row=row, column=1, sticky="w")

    def select(self, window):
        if self.selected is window and self.properties.winfo_children():
            return
        self.selected = window
        self.active_id.set(window.id if window else "")
        self.configure(window)

    def toggle_editor(self, event):
        if event.widget.winfo_class() in ("TEntry", "TSpinbox", "TCombobox"):
            return
        self.edit = not self.edit
        self.drag = None
        if self.edit:
            self.panel.grid(row=0, column=1, sticky="n")
            self.properties.grid(row=0, column=2, sticky="nw")
            if self.selected is None:
                self.select(next((w for w in reversed(self.layout.windows) if w.visible),
                                 self.layout.windows[-1]))
            self.status.configure(text="Drag to move   •   Bottom right: resize   •   E: preview")
        else:
            self.properties.grid_remove()
            self.panel.grid_remove()
            self.status.configure(text="E   Edit layout")

    def reorder(self, step):
        windows = self.layout.windows
        if self.selected and self.selected.module != "display":
            i = windows.index(self.selected)
            j = i + step
            if 0 <= j < len(windows):
                windows[i], windows[j] = windows[j], windows[i]
                self.refresh_list()

    def configure(self, w):
        for var, trace in self.traces:
            var.trace_remove("write", trace)
        self.traces.clear()
        pane = self.properties
        for child in pane.winfo_children():
            child.destroy()
        pane.configure(text=f"Properties • {w.id}" if w else "Properties")
        if w is None:
            ttk.Label(pane, text="Select a layer").grid()
            return
        fields = FIELDS[w.module]
        current = settings_for(w.module, w.settings)
        inputs = {}

        def browse_font(var):
            filename = filedialog.askopenfilename(parent=self.root, title="Choose font",
                                                  filetypes=[("Font files", "*.ttf *.otf *.ttc"),
                                                             ("All files", "*")])
            if filename:
                var.set(os.path.relpath(filename, self.path.parent))

        def pick_color(var):
            color = colorchooser.askcolor(parent=self.root)[1]
            if color:
                var.set(color)

        for row, (key, field) in enumerate(fields.items()):
            row *= 2
            ttk.Label(pane, text=field.label).grid(row=row, column=0, columnspan=3, sticky="w", padx=4)
            var = inputs[key] = tk.StringVar(pane, value=current[key])
            if field.choices:
                control = ttk.Combobox(pane, textvariable=var, values=field.choices,
                                       state="readonly")
            elif field.bounds:
                control = ttk.Spinbox(pane, textvariable=var, from_=field.bounds[0],
                                      to=field.bounds[1], increment=10 if key == "zoom" else 1)
            else:
                control = ttk.Entry(pane, textvariable=var)
            control.grid(row=row+1, column=0, padx=4, pady=3, sticky="ew")
            if key == "font":
                ttk.Button(pane, text="Browse…", command=lambda v=var: browse_font(v)).grid(row=row+1, column=1)
            if key in ("background", "color"):
                ttk.Button(pane, text="Color…", command=lambda v=var: pick_color(v)).grid(row=row+1, column=1)
            if key == "background":
                ttk.Button(pane, text="Transparent", command=lambda v=var: v.set("transparent")).grid(row=row+1, column=2)

        content = tk.StringVar(pane, value=w.content)
        if w.module in ("ticker", "photo"):
            row = 2*len(fields)
            label = "Message" if w.module == "ticker" else "Image file"
            ttk.Label(pane, text=label).grid(row=row, column=0, sticky="w", padx=6)
            ttk.Entry(pane, textvariable=content).grid(row=row+1, column=0, sticky="ew", padx=4)
            if w.module == "photo":
                def browse_photo():
                    filename = filedialog.askopenfilename(parent=self.root, title="Choose photo")
                    if filename:
                        content.set(os.path.relpath(filename, self.path.parent))
                ttk.Button(pane, text="Browse…", command=browse_photo).grid(row=row+1, column=1)

        original_settings, original_content = w.settings, w.content
        errors = {}
        feedback = ttk.Label(pane)
        feedback.grid(row=2*len(fields)+2, column=0, columnspan=4, sticky="w", padx=6)

        def revert():
            w.settings, w.content = original_settings, original_content
            self.configure(w)

        ttk.Button(pane, text="Revert edits", command=revert).grid(row=2*len(fields)+3, column=1)

        def preview(key):
            field = fields[key]
            try:
                value = type(field.default)(inputs[key].get())
                candidate = {**w.settings, key: value}
                settings_for(w.module, candidate)
            except ValueError:
                errors[key] = f"Check {field.label}."
            else:
                w.settings = candidate
                errors.pop(key, None)
            feedback.configure(text=next(iter(errors.values()), ""))

        for key, var in inputs.items():
            self.traces.append((var, var.trace_add("write", lambda *_, k=key: preview(k))))
        self.traces.append((content, content.trace_add("write", lambda *_: setattr(w, "content", content.get()))))

    def save(self):
        try:
            self.layout.save(self.path)
            self.status.configure(text=f"Saved {self.path.name}")
        except OSError as exc:
            messagebox.showerror("Save layout", str(exc))

    def reload(self):
        try:
            self.layout = Layout.load(self.path, MODULES)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Reload layout", str(exc))
            return
        previous_id = self.active_id.get()
        self.drag = None
        self.refresh_list()
        self.select(next((w for w in self.layout.windows if w.id == previous_id),
                         self.layout.windows[-1]))
        self.status.configure(text=f"Loaded {self.path.name}")

    def handles(self, w):
        s = self.scale
        length = max(1, min(12, w.width*s//2, w.height*s//2))
        x, y = w.x*s, w.y*s
        right, bottom = (w.x+w.width)*s, (w.y+w.height)*s
        return [(x, y, x+length, y+length),
                (right-length, bottom-length, right, bottom)]

    def press(self, event):
        if not self.edit:
            return
        self.canvas.focus_set()
        x, y = event.x, event.y
        w = self.selected
        if w and w.visible and w.module != "display":
            for mode, (a, b, c, d) in zip(("move", "resize"), self.handles(w)):
                if a <= x < c and b <= y < d:
                    self.drag = (mode, x//self.scale, y//self.scale, w.x, w.y, w.width, w.height)
                    return
        hit = next((w for w in reversed(self.layout.windows) if w.visible and w.module != "display"
                              and w.x <= x//self.scale < w.x+w.width
                              and w.y <= y//self.scale < w.y+w.height), None)
        self.select(hit)
        if hit:
            self.drag = ("move", x//self.scale, y//self.scale, hit.x, hit.y, hit.width, hit.height)

    def motion(self, event):
        if self.drag:
            mode, x, y, left, top, width, height = self.drag
            dx, dy = event.x//self.scale - x, event.y//self.scale - y
            if mode == "move":
                self.selected.move(left+dx, top+dy)
            else:
                self.selected.resize(width+dx, height+dy)

    def release(self, event):
        self.motion(event)
        self.drag = None

    def close(self):
        self.weather.close()
        self.forecast.close()
        self.root.destroy()

    def tick(self):
        elapsed = time.monotonic() - self.started
        frame = render(self.layout, datetime.now().astimezone(), elapsed, self.path.parent, self.weather.get, self.forecast.get)
        side = SIZE*self.scale
        self.image = ImageTk.PhotoImage(frame.resize((side, side), Image.Resampling.NEAREST))
        self.canvas.itemconfigure(self.image_id, image=self.image)
        self.canvas.delete("selection")
        w = self.selected
        if self.edit and w and w.visible and w.module != "display":
            first, last = self.handles(w)
            self.canvas.create_rectangle(*first[:2], *last[2:], outline="white",
                                         dash=(3, 3), tags="selection")
            color = "#ffb43d" if int(elapsed*2) % 2 else "white"
            for box in (first, last):
                self.canvas.create_rectangle(*box, fill=color, outline="", tags="selection")
        self.root.after(40, self.tick)
