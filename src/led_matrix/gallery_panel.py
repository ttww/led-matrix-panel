"""Desktop collection controls and paginated gallery picker."""

import io
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from .modules.art import image_title
from .modules.gallery import (ALL, BUNDLED, GROUPS, PHOTOS, SINGLE, STYLES,
                              gallery_slide, playlists, thumbnail)
from .settings import settings_for
from .sync import MAX_ASSET


class GalleryPanel(ttk.Frame):
    def __init__(self, parent, window, directory, playback):
        super().__init__(parent)
        self.window, self.directory, self.playback = window, directory, playback
        self.names = [name for group in GROUPS.values() for name in group]
        self.variables = {}
        self.scrollers = {}
        self.expanded = None
        self.body = ttk.Frame(self)
        self.body.pack(fill="x")
        self.summary = ttk.Label(self, wraplength=355)
        self.summary.pack(anchor="w", pady=4)
        self.browse = ttk.Button(self, text="Choose single image…", command=self.picker)
        self.browse.pack(fill="x")
        self.refresh()

    @property
    def settings(self):
        return settings_for("gallery", self.window.settings)

    def update_selection(self, **changes):
        self.window.settings = {**self.window.settings, **changes}
        settings = self.settings
        if settings["image"]:
            items = self.items()
            if settings["image"] not in items:
                self.window.settings["image"] = ""
        self.refresh()

    def items(self):
        s = self.settings
        _, items = playlists(tuple(s["collections"]), len(s["photos"]))
        return {f"photo:{i}" if isinstance(i, int) else image_title(i): i for i in items}

    def toggle(self, name):
        selected = self.settings["collections"]
        enabled = self.variables[name].get()
        own = [PHOTOS] if PHOTOS in selected else []
        if name == PHOTOS:
            names = [n for n in selected if n != PHOTOS]
            selected = ([PHOTOS] if enabled else []) + names
        elif name == ALL:
            selected = own + ([ALL] if enabled else [])
        else:
            names = [n for n in self.names if self.variables[n].get()]
            selected = own + ([ALL] if names == self.names else names)
        self.update_selection(collections=selected)

    def add(self):
        paths = filedialog.askopenfilenames(title="Add photos", parent=self)
        if not paths:
            return
        s = self.settings
        photos = s["photos"]
        errors = []
        for path in paths:
            try:
                if os.path.getsize(path) > MAX_ASSET:
                    raise ValueError("Over 32 MiB")
                with Image.open(path) as image:
                    image.verify()
                relative = os.path.relpath(path, self.directory)
                if relative not in photos:
                    photos.append(relative)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
                errors.append(f"{os.path.basename(path)}: {exc}")
        if len(photos) > len(self.settings["photos"]):
            names = s["collections"]
            if PHOTOS not in names:
                names.insert(0, PHOTOS)
            self.update_selection(photos=photos, collections=names)
        if errors:
            messagebox.showwarning("Skipped photos", "\n".join(errors), parent=self)

    def remove(self, index):
        s = self.settings
        photos, image = s["photos"], s["image"]
        photos.pop(index)
        if image.startswith("photo:"):
            old = int(image[6:])
            if old == index:
                image = ""
            elif old > index:
                image = f"photo:{old - 1}"
        names = [n for n in s["collections"] if n != PHOTOS or photos]
        self.update_selection(photos=photos, image=image, collections=names)

    def expand(self, group):
        self.expanded = None if group == self.expanded else group
        self.refresh()

    def refresh(self):
        s = self.settings
        selected = s["collections"]
        checked = set(selected)
        if ALL in checked:
            checked.update(self.names)
        if STYLES in checked:
            checked.update(GROUPS[STYLES])
        positions = {name: canvas.yview()[0] for name, canvas in self.scrollers.items()}
        self.scrollers.clear()
        for child in self.body.winfo_children():
            child.destroy()
        self.variables.clear()

        def row(parent, name, count):
            frame = ttk.Frame(parent)
            frame.pack(fill="x")
            var = self.variables[name] = tk.BooleanVar(frame, name in checked)
            check = ttk.Checkbutton(frame, text=f"{name} ({count})", variable=var,
                                    command=lambda: self.toggle(name))
            check.pack(side="left")
            if name == ALL and ALL not in checked and checked.intersection(self.names):
                check.state(["alternate"])
            ttk.Button(frame, text="Only", width=5, command=lambda: self.update_selection(
                collections=[name])).pack(side="right")
            return frame

        photos = row(self.body, PHOTOS, len(s["photos"]))
        ttk.Button(photos, text="+ Add", width=6, command=self.add).pack(side="right")
        if s["photos"]:
            ttk.Button(photos, text="Manage", width=7,
                       command=lambda: self.picker(True)).pack(side="right")
        row(self.body, ALL, len(BUNDLED[ALL]))
        for group, children in GROUPS.items():
            arrow = "▾" if group == self.expanded else "▸"
            count = len(checked.intersection(children))
            ttk.Button(self.body, text=f"{arrow}  {group}  ·  {count} / {len(children)}",
                       command=lambda g=group: self.expand(g)).pack(fill="x")
            if group == self.expanded:
                box = ttk.Frame(self.body)
                box.pack(fill="x")
                canvas = tk.Canvas(box, height=140, width=320, highlightthickness=0)
                self.scrollers[group] = canvas
                scroll = ttk.Scrollbar(box, command=canvas.yview)
                scroll.pack(side="right", fill="y")
                canvas.configure(yscrollcommand=scroll.set)
                canvas.pack(side="left", fill="x", expand=True)
                inner = ttk.Frame(canvas)
                widget = canvas.create_window(0, 0, window=inner, anchor="nw")
                canvas.bind("<Configure>", lambda e, c=canvas, i=widget: c.itemconfigure(i, width=e.width))
                inner.bind("<Configure>", lambda e, c=canvas: c.configure(scrollregion=c.bbox("all")))
                for name, images in children.items():
                    row(inner, name, len(images))

                def wheel(event, target=canvas):
                    target.yview_scroll(-1 if event.delta > 0 else 1, "units")

                for frame in inner.winfo_children():
                    for control in [frame, *frame.winfo_children()]:
                        control.bind("<MouseWheel>", wheel)
                inner.update_idletasks()
                canvas.yview_moveto(positions.get(group, 0))
            else:
                for name in children:
                    self.variables[name] = tk.BooleanVar(self, name in checked)
        self.summary_text()

    def summary_text(self):
        s = self.settings
        count = len(self.items())
        text = "1 image selected" if count == 1 else f"{count} images selected"
        if not count:
            text = "Choose a collection or add photos."
        if count and s["playback"] == SINGLE:
            item = gallery_slide(s, 0)
            text = f"Photo {item + 1}" if isinstance(item, int) else image_title(item)
        self.summary.configure(text=text)
        self.browse.configure(state="normal" if count else "disabled")

    def picker(self, manage=False):
        dialog = tk.Toplevel(self)
        dialog.title("My Photos" if manage else "Choose single image")
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        bar = ttk.Frame(dialog, padding=8)
        bar.pack(fill="x")
        label = ttk.Label(bar)
        label.pack(side="left")
        ttk.Button(bar, text="Done", command=dialog.destroy).pack(side="right")
        forward = ttk.Button(bar, text="Next", command=lambda: show(page + 1))
        forward.pack(side="right")
        back = ttk.Button(bar, text="Previous", command=lambda: show(page - 1))
        back.pack(side="right")
        grid = ttk.Frame(dialog, padding=8)
        grid.pack()

        def pick(key, item):
            if manage:
                self.remove(item)
                if self.settings["photos"]:
                    show(page)
                else:
                    dialog.destroy()
            else:
                self.update_selection(image=key)
                self.playback.set(SINGLE)
                dialog.destroy()

        def show(number):
            nonlocal page
            for child in grid.winfo_children():
                child.destroy()
            photos = self.settings["photos"]
            items = [(i, i) for i in range(len(photos))] if manage else list(self.items().items())
            page = min(number, (len(items) - 1) // 12)
            start = page * 12
            label.configure(text=f"{start + 1}–{min(start + 12, len(items))} of {len(items)}")
            back.configure(state="normal" if page else "disabled")
            forward.configure(state="normal" if start + 12 < len(items) else "disabled")
            for pos, (key, item) in enumerate(items[start:start+12]):
                personal = isinstance(item, int)
                path = self.directory / photos[item] if personal else item
                title = f"Photo {item + 1}" if personal else key
                cell = ttk.Frame(grid, width=150, height=154)
                cell.grid(row=pos // 4, column=pos % 4)
                cell.pack_propagate(False)
                button = ttk.Button(cell, compound="top", text="Remove" if manage else title,
                                    command=lambda k=key, i=item: pick(k, i))
                button.pack(expand=True, fill="both")
                self.after(1, load, button, path)

        def load(button, path):
            if not button.winfo_exists():
                return
            try:
                data = thumbnail(path, path.stat().st_mtime_ns)
                button.photo = ImageTk.PhotoImage(Image.open(io.BytesIO(data)))
                button.configure(image=button.photo)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                button.configure(text="Remove" if manage else "Unavailable")

        image = self.settings["image"]
        page = 0 if manage or image not in self.items() else list(self.items()).index(image) // 12
        show(page)
