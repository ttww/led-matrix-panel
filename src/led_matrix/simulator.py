"""Desktop preview and pixel-aligned layout editor."""

import logging
import os
import time
import tkinter as tk
import webbrowser
from copy import deepcopy
from datetime import datetime
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from .sync import SYNC_TARGETS, Publisher, load_preferences, save_preferences
from .weather import WeatherCache
from .layout import Layout, SIZE
from .hardware_control import hardware_target
from .hardware_panel import HardwarePanel, InputPanel, load_panel_preferences
from .gallery_panel import GalleryPanel
from .lux_panel import LuxPanel
from .modules.display import read_lux
from .modules.sayings import LANGUAGES
from .modules.ticker import CUSTOM
from .inputs import draw_feedback
from .layout_sets import LayoutSets, valid_name
from .layer_types import rgba_color
from .registry import LAYER_NAMES, MODULES
from .receiver import BrowserPreview, next_tick
from .render import blank_frame, render
from .settings import settings_for

from .typography import FONT_BUILTIN, FONT_CHOICES, FONT_CUSTOM, FONT_LEGACY


def layer_name(window):
    name = LAYER_NAMES[window.module]
    return name if window.id in (MODULES[window.module].window.id, name) else f"{name} · {window.id}"


def language_choices(parent, window, selected):
    group = ttk.LabelFrame(parent, text="Languages")
    checks = {}

    def update():
        active = [code for code, (var, _) in checks.items() if var.get()]
        for code, (_, button) in checks.items():
            button.state(["disabled" if active == [code] else "!disabled"])
        return active

    def change():
        window.settings = dict(window.settings, languages=update())

    for index, (code, name) in enumerate(LANGUAGES.items()):
        var = tk.BooleanVar(group, value=code in selected)
        button = ttk.Checkbutton(group, text=name, variable=var, command=change)
        button.grid(row=index // 3, column=index % 3, sticky="w", padx=4, pady=2)
        checks[code] = var, button
    update()
    return group


class Simulator:
    def __init__(self, root, layout_sets, path, scale, port=8765):
        self.root, self.path, self.scale = root, path, scale
        self.layout_sets = layout_sets
        self.layout = deepcopy(layout_sets.layouts[layout_sets.active])
        self.weather = WeatherCache()
        self.forecast = WeatherCache(daily=True)
        self.layer_states = {}
        self.preview_scene = layout_sets.active
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.started = self.deadline = time.monotonic()
        self.edit = False
        self.drag = None
        self.selected = None
        self.hardware_panel = None
        self.hardware_preferences_path = path.with_name(".hardware-ui.json")
        self.saved_hardware_host = load_panel_preferences(self.hardware_preferences_path, port)["host"]
        self.browser_preview = None
        root.title("House display")
        self.canvas = tk.Canvas(root, width=SIZE*scale, height=SIZE*scale,
                                highlightthickness=0, background="black")
        self.canvas.grid(row=1, column=0)
        self.image_id = self.canvas.create_image(0, 0, anchor="nw")
        self.set_bar = ttk.Frame(root, padding=(10, 5))
        self.set_name = tk.StringVar(root)
        ttk.Label(self.set_bar, text="Layout set").pack(side="left", padx=(0, 6))
        self.set_box = ttk.Combobox(self.set_bar, textvariable=self.set_name, state="readonly")
        self.set_box.pack(side="left", fill="x", expand=True)
        self.set_box.bind("<<ComboboxSelected>>", self.switch_set)
        ttk.Button(self.set_bar, text="New copy…", command=self.copy_set).pack(side="left", padx=4)
        ttk.Button(self.set_bar, text="Rename…", command=self.rename_set).pack(side="left")
        ttk.Button(self.set_bar, text="Hardware…", command=self.open_hardware).pack(side="left", padx=(4, 0))
        self.refresh_sets()
        self.panel = ttk.Frame(root, padding=10)
        ttk.Label(self.panel, text="Layers • front first").pack()
        self.rows = ttk.Frame(self.panel)
        self.rows.pack(fill="x")
        self.properties = ttk.LabelFrame(root, text="Properties", padding=8)
        self.properties.columnconfigure(3, weight=1)
        root.columnconfigure(2, weight=1)
        self.traces = []
        self.active_id = tk.StringVar(root)
        for label, action in [("Up", lambda: self.reorder(1)),
                              ("Down", lambda: self.reorder(-1)),
                              ("Save layout", self.save), ("Reload layout", self.reload)]:
            ttk.Button(self.panel, text=label, command=action).pack(fill="x", pady=2)
        self.publisher = None
        self.sync_preferences_path = path.with_name(".live-sync.json")
        preferences = load_preferences(self.sync_preferences_path, port)
        self.sync_mode = tk.StringVar(root, value=preferences["mode"])
        self.sync_host = tk.StringVar(root, value=preferences["host"])
        self.sync_port = tk.StringVar(root, value=str(preferences["port"]))
        self.targets = dict(SYNC_TARGETS)
        self.current_mode = preferences["mode"]
        self.targets[self.current_mode] = preferences["host"]
        connection = ttk.LabelFrame(self.panel, text="Live sync", padding=5)
        connection.pack(fill="x", pady=5)
        self.mode_box = ttk.Combobox(connection, textvariable=self.sync_mode, width=16,
                                     values=list(self.targets), state="readonly")
        self.mode_box.pack(fill="x")
        self.mode_box.bind("<<ComboboxSelected>>", self.change_mode)
        ttk.Label(connection, text="Host").pack(anchor="w")
        self.host_entry = ttk.Entry(connection, textvariable=self.sync_host, width=18)
        self.host_entry.pack(fill="x")
        ttk.Label(connection, text="Port").pack(anchor="w")
        self.port_entry = ttk.Entry(connection, textvariable=self.sync_port, width=18)
        self.port_entry.pack(fill="x")
        for entry in (self.host_entry, self.port_entry):
            entry.bind("<FocusOut>", self.save_sync_preferences)
        self.sync_enabled = tk.BooleanVar(root, value=preferences["enabled"])
        ttk.Checkbutton(connection, text="Connect", variable=self.sync_enabled,
                        command=self.toggle_sync).pack(pady=4)
        self.sync_status = ttk.Label(connection, text="Disconnected", wraplength=165)
        self.sync_status.pack()
        footer = ttk.Frame(root, padding=(8, 6))
        footer.grid(row=2, column=0, columnspan=3, sticky="ew")
        footer.columnconfigure(0, weight=1)
        controls = InputPanel(footer, self.display_target)
        controls.grid(row=0, column=0, sticky="w")
        self.display_controls = controls
        preview_actions = ttk.Frame(footer)
        preview_actions.grid(row=0, column=1, sticky="ne", padx=(16, 0))
        self.edit_button = ttk.Button(preview_actions, text="Edit layout", command=self.toggle_editor)
        self.edit_button.grid(row=0, column=0, padx=(0, 8))
        self.local_browser = ttk.Button(preview_actions, text="Local browser…", command=self.open_local_browser)
        self.local_browser.grid(row=0, column=1, sticky="ew")
        self.preview_enabled = tk.BooleanVar(root, value=True)
        ttk.Checkbutton(preview_actions, text="Live preview", variable=self.preview_enabled,
                        command=self.toggle_preview).grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.receiver_browser = ttk.Button(preview_actions, text="Receiver browser…",
                                           command=self.open_receiver_browser)
        self.gallery_caption = ttk.Label(preview_actions, wraplength=275)
        self.gallery_caption.grid(row=2, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.status = ttk.Label(footer, text="Drag to move   •   Bottom right: resize")
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.refresh_list()
        self.saved_layout = deepcopy(self.layout)
        if self.sync_enabled.get():
            self.toggle_sync(persist=False)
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
                            command=lambda window=w, var=visible: self.toggle_layer(window, var.get())
                            ).grid(row=row, column=0)
            ttk.Radiobutton(self.rows, text=layer_name(w), value=w.id, variable=self.active_id,
                            command=lambda window=w: self.select(window)).grid(row=row, column=1, sticky="w")

    def toggle_layer(self, window, visible):
        window.visible = visible
        self.select(window)

    def select(self, window):
        if self.selected is window and self.properties.winfo_children():
            return
        self.selected = window
        self.active_id.set(window.id if window else "")
        self.configure(window)

    def toggle_editor(self):
        self.edit = not self.edit
        self.drag = None
        if self.edit:
            self.set_bar.grid(row=0, column=0, columnspan=3, sticky="ew")
            self.panel.grid(row=1, column=1, sticky="n")
            self.properties.grid(row=1, column=2, sticky="new")
            if self.selected is None:
                self.select(next((w for w in reversed(self.layout.windows) if w.visible),
                                 self.layout.windows[-1]))
            self.status.grid(row=1, column=0, columnspan=2, sticky="w")
            self.edit_button.configure(text="Close editor")
        else:
            self.set_bar.grid_remove()
            self.properties.grid_remove()
            self.panel.grid_remove()
            self.status.grid_remove()
            self.edit_button.configure(text="Edit layout")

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
        pane.configure(text=f"Properties • {layer_name(w)}" if w else "Properties")
        if w is None:
            ttk.Label(pane, text="Select a layer").grid()
            return
        module = MODULES[w.module]
        fields = module.fields
        current = settings_for(w.module, w.settings)
        inputs = {}
        field_widgets = {}
        unit_labels = {}
        opacity_controls = {}

        def browse_font(var):
            filename = filedialog.askopenfilename(parent=self.root, title="Choose font",
                                                  filetypes=[("Font files", "*.ttf *.otf *.ttc"),
                                                             ("All files", "*")])
            if filename:
                var.set(os.path.relpath(filename, self.path.parent))

        def active_color(key):
            values = settings_for(w.module, w.settings)
            if module.editor_color:
                return module.editor_color(values, key)
            return rgba_color(values[key])

        def pick_color(key, var):
            red, green, blue, alpha = active_color(key)
            color = colorchooser.askcolor(color=f"#{red:02x}{green:02x}{blue:02x}", parent=self.root)[1]
            if color:
                var.set(f"{color}{alpha:02x}" if module.supports_alpha(key) else color)

        def set_opacity(key, var, percent):
            red, green, blue, _ = active_color(key)
            alpha = round(float(percent) * 255 / 100)
            var.set(f"#{red:02x}{green:02x}{blue:02x}{alpha:02x}")

        def refresh_opacity():
            for key, (position, readout) in opacity_controls.items():
                percent = round(active_color(key)[3] * 100 / 255)
                if position.get() != percent:
                    position.set(percent)
                readout.configure(text=f"{percent} %")

        content = tk.StringVar(pane, value=w.content)
        row = 0
        gallery = None

        def current_lux():
            lux = self.receiver_lux()
            if lux is not None:
                return lux
            filename = w.settings.get("lux_file", fields["lux_file"].default)
            return read_lux(self.path.parent / filename, int(time.time()))

        for key, field in fields.items():
            if key == "lux_curve":
                lux_panel = LuxPanel(pane, w, current_lux, lambda: show_lux())
                lux_panel.grid(row=row, column=0, columnspan=4, sticky="ew", padx=4, pady=3)
                row += 1
                continue
            if w.module == "ticker" and key == "languages":
                choices = language_choices(pane, w, current[key])
                choices.grid(row=row, column=0, columnspan=4, sticky="ew", padx=4, pady=3)
                field_widgets[key] = [choices]
                row += 1
                continue
            if w.module == "gallery":
                if key == "collections":
                    gallery = GalleryPanel(pane, w, self.path.parent, inputs["playback"])
                    gallery.grid(row=row, column=0, columnspan=4, sticky="ew", padx=4, pady=5)
                    row += 1
                if key in ("collections", "photos", "image"):
                    continue
            checkbox = isinstance(field.default, bool)
            compact = module.supports_alpha(key)
            label = ttk.Label(pane, text=field.label)
            label.grid(row=row, column=0, columnspan=1 if compact else 3, sticky="w", padx=4)
            value = current[key]
            if key == "font_preset" and value == FONT_LEGACY:
                value = FONT_CUSTOM if current["font"] else FONT_BUILTIN
            if checkbox:
                var = inputs[key] = tk.BooleanVar(pane, value=value)
                label.grid_remove()
                control = ttk.Checkbutton(pane, text=field.label, variable=var)
            else:
                var = inputs[key] = tk.StringVar(pane, value=value)
            if field.choices:
                control = ttk.Combobox(pane, textvariable=var, values=FONT_CHOICES if key == "font_preset" else field.choices,
                                       state="readonly")
            elif field.bounds:
                control = tk.Scale(pane, variable=var, from_=field.bounds[0], to=field.bounds[1],
                                   orient="horizontal", resolution=1, showvalue=False,
                                   length=220, highlightthickness=0)
            elif not checkbox:
                control = ttk.Entry(pane, textvariable=var, width=12 if compact else 20)
            control.grid(row=row if compact or checkbox else row+1, column=1 if compact else 0,
                         columnspan=3 if field.bounds else 1, padx=4, pady=3, sticky="ew")
            field_widgets[key] = [label, control]
            if field.bounds:
                readout = ttk.Label(pane, text=f"{value} {field.unit}", width=10)
                readout.grid(row=row+1, column=3, sticky="w", padx=4)
                unit_labels[key] = readout
                field_widgets[key].append(readout)
            if key == "font":
                browse = ttk.Button(pane, text="Browse…", command=lambda v=var: browse_font(v))
                browse.grid(row=row+1, column=1)
                field_widgets[key].append(browse)
            if field.is_color:
                picker = ttk.Button(pane, text="Color…", command=lambda k=key, v=var: pick_color(k, v))
                picker.grid(row=row if compact else row+1, column=2 if compact else 1)
                field_widgets[key].append(picker)
            if compact:
                opacity = ttk.Frame(pane)
                opacity.grid(row=row, column=3, sticky="ew", padx=(4, 0))
                opacity.columnconfigure(0, weight=1)
                position = tk.IntVar(opacity)
                slider = tk.Scale(opacity, variable=position, from_=0, to=100,
                                  orient="horizontal", resolution=1, showvalue=False,
                                  length=105, highlightthickness=0,
                                  command=lambda percent, k=key, v=var: set_opacity(k, v, percent))
                slider.grid(row=0, column=0, sticky="ew")
                readout = ttk.Label(opacity, width=6)
                readout.grid(row=0, column=1, sticky="e")
                opacity_controls[key] = (position, readout)
                field_widgets[key].append(opacity)
            row += 1 if compact or checkbox else 2

            if w.module == "ticker" and key == "style":
                message = ttk.Frame(pane)
                message.grid(row=row, column=0, columnspan=4, sticky="ew", padx=4)
                ttk.Label(message, text="Message").pack(anchor="w")
                ttk.Entry(message, textvariable=content).pack(fill="x", pady=3)
                row += 1

        def show_playback():
            if gallery is None:
                return
            mode = inputs["playback"].get()
            for key, visible in (("weighting", mode == "Random"), ("interval", mode != "Single Image")):
                for widget in field_widgets[key]:
                    if visible:
                        widget.grid()
                    else:
                        widget.grid_remove()
            gallery.summary_text()

        def show_lux():
            if w.module != "display":
                return
            lux_mode = inputs["mode"].get() == "lux"
            count = len(w.settings.get("lux_curve", []))
            if lux_mode:
                lux_panel.grid()
                lux_panel.refresh()
            else:
                lux_panel.grid_remove()
            for key in ("brightness", "minimum", "location", "lux_smoothing", "lux_file", "full_lux"):
                visible = lux_panel.expanded if lux_mode else key in ("brightness", "minimum", "location")
                for widget in field_widgets[key]:
                    if visible and (key != "full_lux" or not count):
                        widget.grid()
                    else:
                        widget.grid_remove()
            for key in ("brightness", "minimum"):
                title = f"Solar fallback · {key}" if lux_mode and count else fields[key].label
                field_widgets[key][0].configure(text=title)

        show_lux()
        show_playback()
        original_settings, original_content = w.settings, w.content
        errors = {}
        feedback = ttk.Label(pane)
        feedback.grid(row=row+2, column=0, columnspan=4, sticky="w", padx=6)

        def revert():
            w.settings, w.content = original_settings, original_content
            self.configure(w)

        ttk.Button(pane, text="Revert edits", command=revert).grid(row=row+3, column=1)

        def show_palette():
            if w.module == "ticker":
                if inputs["style"].get() == CUSTOM:
                    message.grid()
                else:
                    message.grid_remove()
            palettes = module.style_fields
            if palettes is None:
                return
            active = palettes.get(inputs["style"].get(), {})
            for key in {key for palette in palettes.values() for key in palette}:
                for widget in field_widgets[key]:
                    if key in active:
                        widget.grid()
                    else:
                        widget.grid_remove()

        show_palette()

        def show_custom_font():
            if "font_preset" in inputs:
                for widget in field_widgets["font"]:
                    if inputs["font_preset"].get() == FONT_CUSTOM:
                        widget.grid()
                    else:
                        widget.grid_remove()

        show_custom_font()
        refresh_opacity()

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
                if key in unit_labels:
                    unit_labels[key].configure(text=f"{value} {field.unit}")
                if key in opacity_controls or key == "style":
                    refresh_opacity()
                if key == "style":
                    show_palette()
                if key == "mode":
                    show_lux()
                if key == "playback":
                    show_playback()
                if key == "font_preset":
                    show_custom_font()
            feedback.configure(text=next(iter(errors.values()), ""))

        for key, var in inputs.items():
            self.traces.append((var, var.trace_add("write", lambda *_, k=key: preview(k))))
        self.traces.append((content, content.trace_add("write", lambda *_: setattr(w, "content", content.get()))))

    def refresh_sets(self):
        self.set_box.configure(values=sorted(self.layout_sets.layouts, key=str.casefold))
        self.set_name.set(self.layout_sets.active)

    def set_name_dialog(self, title, initial=""):
        entered = simpledialog.askstring(title, "Set name", initialvalue=initial, parent=self.root)
        if entered is None:
            return None
        name = entered.strip()
        if not valid_name(name):
            messagebox.showerror(title, "Enter a name of 1–64 printable characters.", parent=self.root)
        elif name == initial:
            return None
        elif name in self.layout_sets.layouts:
            messagebox.showerror(title, "A set with that name already exists.", parent=self.root)
        else:
            return name
        return None

    def layouts_before_switch(self):
        layouts = self.layout_sets.layouts.copy()
        if self.layout != self.saved_layout:
            active = self.layout_sets.active
            save = messagebox.askyesnocancel(
                "Unsaved changes", f"Save changes to {active!r} before switching?", parent=self.root)
            if save is None:
                return None
            if save:
                layouts[active] = deepcopy(self.layout)
        return layouts

    def store_sets(self, layout_sets):
        try:
            layout_sets.save(self.path)
        except OSError as exc:
            messagebox.showerror("Save layout sets", str(exc), parent=self.root)
            return False
        self.layout_sets = layout_sets
        self.refresh_sets()
        return True

    def show_active_set(self):
        previous_id = self.active_id.get()
        self.drag = None
        self.selected = None
        self.layer_states.clear()
        self.layout = deepcopy(self.layout_sets.layouts[self.layout_sets.active])
        self.refresh_list()
        self.saved_layout = deepcopy(self.layout)
        self.select(next((w for w in self.layout.windows if w.id == previous_id),
                         self.layout.windows[-1]))
        self.status.configure(text=f"Loaded set: {self.layout_sets.active}")

    def switch_set(self, event):
        target = self.set_name.get()
        self.set_name.set(self.layout_sets.active)
        if target == self.layout_sets.active:
            return
        layouts = self.layouts_before_switch()
        if layouts is not None and self.store_sets(LayoutSets(target, layouts)):
            self.show_active_set()

    def copy_set(self):
        name = self.set_name_dialog("New layout set")
        if name is None:
            return
        layouts = self.layouts_before_switch()
        if layouts is not None:
            layouts[name] = deepcopy(self.layout)
            if self.store_sets(LayoutSets(name, layouts)):
                self.show_active_set()

    def rename_set(self):
        active = self.layout_sets.active
        name = self.set_name_dialog("Rename layout set", active)
        if name is not None:
            layouts = self.layout_sets.layouts.copy()
            layouts[name] = layouts.pop(active)
            if self.store_sets(LayoutSets(name, layouts)):
                self.status.configure(text=f"Renamed set: {name}")

    def save(self):
        active = self.layout_sets.active
        layouts = {**self.layout_sets.layouts, active: deepcopy(self.layout)}
        if self.store_sets(LayoutSets(active, layouts)):
            self.saved_layout = deepcopy(self.layout)
            self.status.configure(text=f"Saved set: {active}")

    def reload(self):
        try:
            self.layout_sets = LayoutSets.load(self.path, MODULES)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Reload layout", str(exc), parent=self.root)
            return
        self.refresh_sets()
        self.show_active_set()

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

    def change_mode(self, event):
        self.targets[self.current_mode] = self.sync_host.get()
        self.current_mode = self.sync_mode.get()
        self.sync_host.set(self.targets[self.current_mode])
        self.save_sync_preferences()

    def display_target(self):
        if self.publisher:
            if self.publisher.ssh:
                url = self.publisher.preview_url
                return url.removeprefix("http://").rstrip("/") if url else ""
            return hardware_target(self.publisher.host, self.publisher.port)
        if self.hardware_panel is not None and self.hardware_panel.display_host:
            return self.hardware_panel.display_host
        if self.saved_hardware_host:
            return self.saved_hardware_host
        if self.sync_mode.get() == "Direct (LAN)":
            try:
                return hardware_target(self.sync_host.get(), int(self.sync_port.get()))
            except ValueError:
                pass
        return ""

    def open_hardware(self):
        if self.hardware_panel is not None and self.hardware_panel.winfo_exists():
            self.hardware_panel.lift()
            return
        host = (self.sync_host.get().strip() if self.sync_mode.get() == "Direct (LAN)"
                else self.targets["Direct (LAN)"])
        try:
            port = int(self.sync_port.get())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            port = 8765
        self.hardware_panel = HardwarePanel(self.root, host, port, self.hardware_preferences_path)

    def toggle_preview(self):
        self.drag = None
        if self.preview_enabled.get():
            self.canvas.grid()
            self.local_browser.state(["!disabled"])
        else:
            self.canvas.grid_remove()
            self.local_browser.state(["disabled"])

    def open_local_browser(self):
        try:
            if self.browser_preview is None:
                self.browser_preview = BrowserPreview(self.frame)
            self.open_browser(self.browser_preview.url)
        except OSError as exc:
            messagebox.showerror("Local browser preview", str(exc), parent=self.root)

    def receiver_preview_url(self):
        url = self.publisher.preview_url if self.publisher else None
        if url:
            return url
        if self.display_controls.online and self.display_controls.target == self.display_target():
            return f"http://{self.display_controls.target}/"
        return None

    def open_receiver_browser(self):
        url = self.receiver_preview_url()
        if url:
            self.open_browser(url)

    def open_browser(self, url):
        try:
            if webbrowser.open_new_tab(url):
                return
        except (OSError, webbrowser.Error):
            pass
        messagebox.showinfo("Browser preview", url, parent=self.root)

    def save_sync_preferences(self, event=None):
        host = self.sync_host.get().strip()
        try:
            port = int(self.sync_port.get())
        except ValueError:
            return
        if not host or not 1 <= port <= 65535:
            return
        try:
            save_preferences(self.sync_preferences_path, {
                "mode": self.sync_mode.get(), "host": host, "port": port,
                "enabled": self.sync_enabled.get(),
            })
        except OSError as exc:
            logging.getLogger(__name__).warning("Could not save Live sync preferences: %s", exc)

    def toggle_sync(self, persist=True):
        if self.sync_enabled.get():
            try:
                port = int(self.sync_port.get())
                self.publisher = Publisher(self.path.parent, port, self.sync_host.get().strip(),
                                           ssh=self.sync_mode.get() == "SSH tunnel", resume=not persist)
            except ValueError as exc:
                self.sync_enabled.set(False)
                self.sync_status.configure(text=f"Error • {exc}")
                if persist:
                    self.save_sync_preferences()
                return
        else:
            if self.publisher:
                self.publisher.close()
            self.publisher = None
            self.sync_status.configure(text="Disconnected")
        for control in (self.mode_box, self.host_entry, self.port_entry):
            control.state(["disabled"] if self.publisher else ["!disabled"])
        if persist:
            self.save_sync_preferences()

    def close(self):
        self.save_sync_preferences()
        self.display_controls.close()
        if self.hardware_panel is not None and self.hardware_panel.winfo_exists():
            self.hardware_panel.close()
        if self.publisher:
            self.publisher.close()
        if self.browser_preview:
            self.browser_preview.close()
        self.weather.close()
        self.forecast.close()
        self.root.destroy()

    def receiver_lux(self):
        state = self.display_controls.snapshot
        if state is not None:
            if state.get("lux") is not None:
                return state["lux"]
            brightness = state.get("brightness", {})
            if brightness.get("source") == "file":
                return brightness["lux"]
        return None

    def render_preview(self, now):
        scene, layout = self.layout_sets.active, self.layout
        remote = self.display_controls.snapshot if not self.edit else None
        if remote is not None and remote["scene"] in self.layout_sets.layouts:
            scene = remote["scene"]
            if scene != self.layout_sets.active:
                layout = self.layout_sets.layouts[scene]
        if scene != self.preview_scene:
            self.layer_states.clear()
            self.preview_scene = scene
        if remote is not None and not remote["power"]:
            frame = blank_frame(layout)
        else:
            stats = self.display_controls.snapshot
            frame = render(layout, datetime.now().astimezone(), now-self.started, self.path.parent,
                           self.weather.get, self.forecast.get, layer_states=self.layer_states,
                           ambient_lux=self.receiver_lux(), system_stats=stats.get("system") if stats else None)
        feedback = self.display_controls.feedback
        if remote is not None and feedback and now < feedback[1]:
            draw_feedback(frame, feedback[0])
        return frame

    def show_gallery(self, frame=None):
        state = self.display_controls.snapshot
        if state is not None and "gallery" in state:
            slide = state["gallery"]
            source = "Panel gallery"
        else:
            slide = frame.info.get("gallery") if frame is not None else None
            source = "Gallery"
        caption = ""
        if slide:
            category = "My Photos"
            if slide.get("style"):
                category = "Style · " + slide["style"]
            elif slide.get("theme"):
                category = "Theme · " + slide["theme"]
            caption = f'{source} · {slide["title"]}\n{category}'
        if self.gallery_caption["text"] != caption:
            self.gallery_caption.configure(text=caption)

    def tick(self):
        if self.publisher:
            scenes = LayoutSets(self.layout_sets.active,
                                {**self.layout_sets.layouts, self.layout_sets.active: self.layout})
            self.sync_status.configure(text=self.publisher.update(scenes))
        receiver_available = self.receiver_preview_url() is not None
        receiver_visible = bool(self.receiver_browser.winfo_manager())
        if receiver_available and not receiver_visible:
            self.receiver_browser.grid(row=1, column=1, sticky="ew", pady=(4, 0))
        elif receiver_visible and not receiver_available:
            self.receiver_browser.grid_remove()
        if not self.preview_enabled.get():
            # Keep Live sync and input polling independent of local rendering.
            self.show_gallery()
            self.root.after(100, self.tick)
            return
        now = time.monotonic()
        elapsed = now - self.started
        frame = self.render_preview(now)
        self.show_gallery(frame)
        self.frame = frame
        if self.browser_preview:
            self.browser_preview.frame = frame
        side = SIZE*self.scale
        method = Image.Resampling.LANCZOS if frame.width > SIZE or frame.width > side else Image.Resampling.NEAREST
        self.image = ImageTk.PhotoImage(frame.resize((side, side), method))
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
        finished = time.monotonic()
        self.deadline = next_tick(self.deadline, finished)
        self.root.after(max(1, round(1000 * (self.deadline - finished))), self.tick)
