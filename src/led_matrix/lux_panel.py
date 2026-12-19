"""Desktop calibration for the Display layer's lux curve."""

import math
import tkinter as tk
from tkinter import ttk

from .modules.display import auto_brightness
from .settings import settings_for


class LuxPanel(ttk.Frame):
    """Adjust brightness for the live reading without opening the point editor."""

    def __init__(self, parent, window, reading, changed):
        super().__init__(parent)
        self.window, self.reading, self.changed = window, reading, changed
        self.live = self.previous = self.before = self.displayed = None
        self.dialog = None
        header = ttk.Frame(self)
        header.pack(fill="x")
        self.label = ttk.Label(header)
        self.label.pack(side="left")
        self.percent = ttk.Label(header)
        self.percent.pack(side="right")
        self.level = tk.IntVar(self)
        self.slider = tk.Scale(self, variable=self.level, from_=0, to=100, orient="horizontal",
                               showvalue=False, highlightthickness=0)
        self.slider.pack(fill="x")
        # Scale commands run at idle, potentially after release and the next reading.
        self.trace = self.level.trace_add("write", self.adjust)
        self.slider.bind("<ButtonPress-1>", self.begin)
        self.slider.bind("<ButtonRelease-1>", self.finish)
        for key in ("Left", "Right", "Up", "Down", "Home", "End"):
            self.slider.bind(f"<KeyPress-{key}>", self.begin)
            self.slider.bind(f"<KeyRelease-{key}>", self.finish)
        self.hint = ttk.Label(self, wraplength=310)
        self.hint.pack(anchor="w", pady=3)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x")
        self.curve = ttk.Button(buttons, command=self.open_curve)
        self.curve.pack(side="left")
        self.undo = ttk.Button(buttons, text="Undo", command=self.undo_edit)
        self.undo.pack(side="right")
        self.expanded = False
        self.options = ttk.Button(self, text="▸ Sensor settings", command=self.toggle_options)
        self.options.pack(anchor="w", pady=4)
        self.poll()

    def toggle_options(self):
        self.expanded = not self.expanded
        self.options.configure(text=("▾" if self.expanded else "▸") + " Sensor settings")
        self.changed()

    @property
    def points(self):
        return self.window.settings.get("lux_curve", [])

    def poll(self):
        if self.winfo_ismapped() and self.before is None:
            self.refresh()
        self.timer = self.after(500, self.poll)

    def destroy(self):
        self.after_cancel(self.timer)
        self.level.trace_remove("write", self.trace)
        super().destroy()

    def refresh(self):
        if self.before is None:
            lux = self.reading()
            self.live = lux if lux is not None and 0 <= lux <= 1_000_000 else None
        if self.live is None:
            self.label.configure(text="No light reading")
            self.slider.configure(state="disabled")
            self.level.set(0)
            self.percent.configure(text="—")
            hint = "Check the sensor or enter values in the lux curve."
        else:
            target, _ = auto_brightness(settings_for("display", self.window.settings), self.live)
            self.label.configure(text=f"Brightness at {self.live:g} lx")
            self.slider.configure(state="normal")
            self.displayed = int(target + 0.5)
            self.level.set(self.displayed)
            self.percent.configure(text=f"{self.displayed}%")
            if not self.points:
                hint = "Adjust now, then repeat in different light."
            elif len(self.points) == 1:
                hint = f"Only {self.points[0][0]:g} lx is set. Adjust at a second light level for automatic dimming."
            else:
                hint = "Move the slider to set brightness for this light."
        if not self.window.visible:
            hint = "Enable the Display layer to apply your changes."
        self.hint.configure(text=hint)
        count = len(self.points)
        summary = f"{count} point" + ("s" if count != 1 else "") if count else "Default"
        self.curve.configure(text=f"Lux curve · {summary}…")
        self.undo.configure(state="normal" if self.previous is not None else "disabled")
        if self.dialog is not None:
            self.dialog.draw()

    def begin(self, event=None):
        # Pin the measurement and undo snapshot for the entire drag.
        if self.before is None:
            self.before = self.points

    def finish(self, event=None):
        self.before = None
        self.refresh()

    def adjust(self, *_):
        if self.live is not None and self.level.get() != self.displayed:
            self.set_point(self.live, self.level.get())

    def set_point(self, lux, percent):
        points = [p for p in self.points if p[0] != lux]
        points.append([lux, percent])
        points.sort()
        self.commit(points)

    def commit(self, points):
        if points == self.points:
            return
        self.previous = self.points if self.before is None else self.before
        self.window.settings = dict(self.window.settings, lux_curve=points)
        self.changed()

    def undo_edit(self):
        if self.previous is not None:
            self.window.settings = dict(self.window.settings, lux_curve=self.previous)
            self.previous = None
            self.changed()

    def open_curve(self):
        self.dialog = LuxEditor(self)
        self.wait_window(self.dialog)
        self.dialog = None
        self.finish()


class LuxEditor(tk.Toplevel):
    """Optional graph and precise point editing."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.title("Lux curve")
        self.transient(panel.winfo_toplevel())
        self.resizable(False, False)
        self.moving = None
        self.limit = 0
        body = ttk.Frame(self, padding=12)
        body.pack()
        self.status = ttk.Label(body)
        self.status.pack(anchor="w")
        self.plot = tk.Canvas(body, width=420, height=198, background="#101416", highlightthickness=0)
        self.plot.pack(pady=8)
        self.plot.bind("<Button-1>", self.select_point)
        self.plot.bind("<B1-Motion>", self.drag_point)
        self.plot.bind("<ButtonRelease-1>", self.release)
        self.hint = ttk.Label(body)
        self.hint.pack(anchor="w", pady=(0, 6))

        rows = ttk.Frame(body)
        rows.pack(fill="x")
        self.table = ttk.Treeview(rows, columns=("lux", "level"), show="headings", height=5, selectmode="browse")
        for key, title in (("lux", "Light (lx)"), ("level", "Brightness (%)")):
            self.table.heading(key, text=title)
            self.table.column(key, width=180, anchor="center")
        scroll = ttk.Scrollbar(rows, command=self.table.yview)
        scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(fill="x", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.select_row)
        controls = ttk.Frame(body)
        controls.pack(fill="x", pady=8)
        self.lux_input = ttk.Entry(controls, width=9)
        self.level_input = ttk.Entry(controls, width=5)
        for field, unit in ((self.lux_input, "lx"), (self.level_input, "%")):
            field.pack(side="left")
            field.bind("<Return>", self.apply)
            ttk.Label(controls, text=unit).pack(side="left", padx=(3, 10))
        ttk.Button(controls, text="Set point", command=self.apply).pack(side="left")
        self.remove = ttk.Button(controls, text="Remove", command=self.delete_point, state="disabled")
        self.remove.pack(side="right")
        self.undo = ttk.Button(body, text="Undo", command=panel.undo_edit)
        self.undo.pack(side="left")
        ttk.Button(body, text="Done", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda _: self.destroy())
        self.draw()
        self.grab_set()

    def select_row(self, event=None):
        selected = self.table.selection()
        self.remove.configure(state="normal" if selected else "disabled")
        if selected:
            point = self.panel.points[int(selected[0])]
            for field, value in zip((self.lux_input, self.level_input), point):
                field.delete(0, "end")
                field.insert(0, str(value))
        if event is not None:
            self.draw()

    def apply(self, event=None):
        try:
            lux = float(self.lux_input.get().replace(",", "."))
            level = int(self.level_input.get())
            if not (0 <= lux <= 1_000_000 and 0 <= level <= 100):
                raise ValueError
        except ValueError:
            self.hint.configure(text="Enter 0–1000000 lx and a whole percentage from 0 to 100.")
            return
        self.panel.set_point(lux, level)

    def delete_point(self):
        selected = self.table.selection()
        if selected:
            points = self.panel.points.copy()
            points.pop(int(selected[0]))
            self.panel.commit(points)

    def select_point(self, event):
        distance, index = min(((math.hypot(event.x-x, event.y-y), i)
                               for i, (x, y) in enumerate(self.centers)), default=(math.inf, None))
        if distance > 11:
            return
        self.moving = index
        self.start = event.x, event.y
        self.table.selection_set(str(index))
        self.table.see(str(index))
        self.panel.begin()

    def drag_point(self, event):
        if self.moving is None:
            return
        i = self.moving
        points = self.panel.before.copy()
        lux, level = points[i]
        dx, dy = event.x - self.start[0], self.start[1] - event.y
        if abs(dx) < 3 and abs(dx) < abs(dy):
            dx = 0
        if abs(dy) < 3 and abs(dy) < abs(dx):
            dy = 0
        if dx:
            low = min(lux, round(points[i-1][0] + .01, 2)) if i else 0
            high = max(lux, round(points[i+1][0] - .01, 2)) if i+1 < len(points) else self.limit
            lux = max(low, min(high, round(lux + dx * self.limit / 350, 2)))
        points[i] = [lux, max(0, min(100, round(level + dy / 1.5)))]
        self.panel.commit(points)

    def release(self, event):
        if self.moving is None:
            return
        self.drag_point(event)
        self.moving = None
        self.panel.finish()

    def draw(self):
        points = self.panel.points
        live = self.panel.live
        settings = settings_for("display", self.panel.window.settings)
        if points != getattr(self, "shown", None):
            self.shown = points
            self.hint.configure(text="Drag left or right for lux, up or down for brightness.")
            self.undo.configure(state="normal" if self.panel.previous is not None else "disabled")
            if len(points) == len(self.table.get_children()):
                for i, point in enumerate(points):
                    self.table.item(str(i), values=point)
                self.select_row()
            else:
                self.table.delete(*self.table.get_children())
                for i, point in enumerate(points):
                    self.table.insert("", "end", iid=str(i), values=point)
                self.lux_input.delete(0, "end")
                self.level_input.delete(0, "end")
        plot = self.plot
        plot.delete("all")
        extent = max(1, live or 0, points[-1][0] if points else settings["full_lux"])
        if not points:
            self.limit = extent
        elif self.moving is None and not self.limit * .5 <= extent <= self.limit * .95:
            self.limit = min(1_000_000, math.ceil(extent * 1.15))
        limit = self.limit

        def x(lux):
            return 50 + 350 * (lux / limit)

        def y(level):
            return 166 - 1.5 * level

        for p in range(0, 101, 25):
            plot.create_line(50, y(p), 400, y(p), fill="#30393e")
            plot.create_text(43, y(p), text=f"{p}%", anchor="e", fill="#a0afb6")
        for lx in (0, limit / 2, limit):
            plot.create_text(x(lx), 183, text=f"{lx:g} lx", anchor="e" if lx == limit else "center",
                             fill="#a0afb6")
        if points:
            samples = [(0, points[0][1]), *points, (limit, points[-1][1])]
        else:
            values = (limit * (i / 175) ** 2 for i in range(176))
            samples = [(lx, auto_brightness(settings, lx)[0]) for lx in values]
        plot.create_line([(x(lx), y(p)) for lx, p in samples], fill="#6ae4bf", width=2)
        if live is None:
            self.status.configure(text="No lux reading")
        else:
            target, _ = auto_brightness(settings, live)
            self.status.configure(text=f"{live:g} lx → Target {target:.1f}%")
            a, b = x(live), y(target)
            plot.create_line(a, 16, a, 166, fill="#ffbd55", dash=(4, 3))
            plot.create_oval(a-7, b-7, a+7, b+7, fill="#ffbd55", outline="")
        self.centers = [(x(lx), y(p)) for lx, p in points]
        for a, b in self.centers:
            plot.create_oval(a-5, b-5, a+5, b+5, fill="#6ae4bf", outline="")
        selected = self.table.selection()
        if selected:
            a, b = self.centers[int(selected[0])]
            plot.create_oval(a-7, b-7, a+7, b+7, outline="white", width=2)
