"""Desktop controls for the matrix service's hardware profile."""

import json
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import ttk

from .hardware_control import DEFAULT_PORT, hardware_target, http_request, write_profile
from .matrix_service import BASE_OPTIONS, BOOLEAN_OPTIONS, DEFAULT_OPTIONS, NUMBER_OPTIONS


FIELDS = (
    ("rows", "Panel rows", "--rows", "Pixel height of one panel."),
    ("cols", "Panel columns", "--cols", "Pixel width of one panel."),
    ("chain", "Panels per chain", "--chain", "Number of panels wired in series per output."),
    ("parallel", "Parallel outputs", "--parallel", "Number of independent chains connected to the adapter."),
    ("hardware_mapping", "GPIO mapping", "--hardware-mapping", "Adapter wiring name, for example regular."),
    ("pixel_mapper_config", "Pixel mapper", "--pixel-mapper-config", "Physical arrangement, for example U-mapper."),
    ("panel_type", "Panel chipset", "--panel-type", "Initialization sequence, for example FM6126A."),
    ("brightness", "Driver brightness (%)", "--brightness", "Brightness limit from 1 to 100 percent."),
    ("gpio_slowdown", "GPIO slowdown", "--gpio-slowdown", "Adds time between GPIO writes."),
    ("pwm_bits", "PWM bits", "--pwm-bits", "Color depth from 1 to 11 bits."),
    ("pwm_lsb_nanoseconds", "PWM LSB (ns)", "--pwm-lsb-ns", "Duration of the shortest PWM pulse."),
    ("limit_refresh_rate_hz", "Refresh limit (Hz)", "--refresh-limit", "Use 0 for no explicit limit."),
    ("multiplexing", "Multiplexing", "--multiplexing", "Panel-specific multiplexing mapping."),
    ("row_address_type", "Row addressing", "--row-address-type", "Panel-specific row addressing protocol."),
    ("scan_mode", "Scan mode", "--scan-mode", "0 for progressive, 1 for interlaced."),
    ("disable_hardware_pulsing", "Disable hardware pulsing", "--no-hardware-pulse", "Use software-timed pulses."),
)


def load_panel_preferences(path, port=DEFAULT_PORT):
    try:
        preferences = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(preferences, dict) and isinstance(preferences.get("host"), str):
            targets = preferences.get("targets")
            if isinstance(targets, dict):
                normalized = {}
                for address, state in targets.items():
                    try:
                        normalized[hardware_target(address.rsplit("@", 1)[-1], port)] = state
                    except ValueError:
                        pass
                host = preferences["host"].rsplit("@", 1)[-1]
                try:
                    host = hardware_target(host, port) if host else ""
                except ValueError:
                    host = ""
                return {"host": host, "targets": normalized}
    except (OSError, ValueError):
        pass
    return {"host": "", "targets": {}}


def tooltip(widget, text):
    bubble = None
    pending = None

    def show():
        nonlocal bubble, pending
        pending = None
        message = text() if callable(text) else text
        if not message:
            return
        bubble = tk.Toplevel(widget)
        bubble.wm_overrideredirect(True)
        bubble.wm_geometry(f"+{widget.winfo_rootx()}+{widget.winfo_rooty()+widget.winfo_height()+4}")
        ttk.Label(bubble, text=message, padding=6, relief="solid").pack()

    def schedule(event):
        nonlocal pending
        pending = widget.after(450, show)

    def hide(event):
        nonlocal bubble, pending
        if pending is not None:
            widget.after_cancel(pending)
            pending = None
        if bubble is not None:
            bubble.destroy()
            bubble = None

    widget.bind("<Enter>", schedule, add="+")
    widget.bind("<Leave>", hide, add="+")
    widget.bind("<Destroy>", hide, add="+")


class HardwarePanel(tk.Toplevel):
    def __init__(self, parent, host, port, preferences_path):
        super().__init__(parent)
        self.title("Hardware")
        self.transient(parent)
        self.resizable(True, False)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.loaded_host = None
        self.busy = False
        self.poll_id = None
        self.port = port
        self.preferences_path = preferences_path
        self.preferences = load_panel_preferences(preferences_path, port)
        address = self.preferences["host"] or host
        try:
            self.display_host = hardware_target(address, port)
        except ValueError:
            self.display_host = ""
        self.host = tk.StringVar(self, value=self.display_host or address)
        self.status = tk.StringVar(self, value="Load the hardware profile from your Pi.")
        self.values = {}
        self.controls = {}
        self.sources = {}
        self.reset_buttons = {}
        self.overrides = set()

        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        ttk.Label(body, text="Receiver host:port").grid(row=0, column=0, sticky="w")
        self.host_entry = ttk.Entry(body, textvariable=self.host, width=30)
        self.host_entry.grid(row=0, column=1, sticky="ew")
        self.load_button = ttk.Button(body, text="Load", command=lambda: self.request("read"))
        self.load_button.grid(row=0, column=3, padx=(6, 0))

        for row, (key, label, flag, help_text) in enumerate(FIELDS, start=1):
            caption = ttk.Label(body, text=label)
            caption.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=2)
            variable = tk.StringVar(self)
            self.values[key] = variable
            if key in BOOLEAN_OPTIONS:
                control = ttk.Checkbutton(body, variable=variable, onvalue="true", offvalue="false")
            else:
                control = ttk.Entry(body, textvariable=variable)
            control.grid(row=row, column=1, sticky="ew", pady=2)
            self.controls[key] = control
            source = ttk.Label(body, width=25)
            source.grid(row=row, column=2, sticky="w", padx=8)
            reset = ttk.Button(body, text="Reset", command=lambda name=key: self.reset_field(name))
            reset.grid(row=row, column=3)
            self.sources[key], self.reset_buttons[key] = source, reset
            variable.trace_add("write", self.refresh_buttons)
            for widget in (caption, control):
                tooltip(widget, f"{flag}\n{help_text}")
            tooltip(source, lambda name=key: self.source_text(name, full=True) if self.profile_state else "")
            tooltip(reset, "Restore the CLI value or default. Apply to save the reset.")

        last = len(FIELDS) + 1
        self.apply_button = ttk.Button(body, text="Save and restart driver",
                                       command=lambda: self.request("apply"))
        self.apply_button.grid(row=last, column=0, columnspan=4, sticky="e", pady=(8, 2))
        ttk.Label(body, textvariable=self.status, wraplength=420).grid(
            row=last+1, column=0, columnspan=4, sticky="w")
        self.restore_target()
        self.host.trace_add("write", self.refresh_buttons)
        self.refresh_buttons()
        if self.display_host:
            self.request("read")

    def refresh_buttons(self, *_):
        address = self.host.get().strip()
        try:
            host = hardware_target(address, self.port)
        except ValueError:
            host = ""
        self.load_button.configure(state="normal" if address and not self.busy else "disabled")
        can_apply = not self.busy and self.loaded_host is not None and host == self.loaded_host
        self.apply_button.configure(state="normal" if can_apply else "disabled")
        self.host_entry.configure(state="disabled" if self.busy else "normal")
        for key, button in self.reset_buttons.items():
            can_edit = not self.busy and bool(host) and host == self.display_host
            self.controls[key].configure(state="normal" if can_edit else "disabled")
            button.configure(state="normal" if can_edit and self.is_override(key) else "disabled")
            self.sources[key].configure(text=self.source_text(key))

    def field_text(self, key, values):
        if key in BOOLEAN_OPTIONS:
            return "true" if values.get(key) else "false"
        return str(values.get(key, ""))

    def fallback(self, key):
        return self.field_text(key, {**self.profile_state["defaults"], **self.profile_state["cli"]})

    def is_override(self, key):
        return key in self.overrides or self.values[key].get().strip() != self.fallback(key)

    def source_text(self, key, *, full=False):
        if key in self.profile_state["cli"]:
            base = f"CLI: {self.fallback(key)}"
        elif key in self.profile_state["defaults"]:
            base = f"Default: {self.fallback(key)}"
        else:
            base = "Driver default"
        if not full and len(base) > 18:
            base = base[:17] + "…"
        saved = self.profile_state["profile"]
        if (self.values[key].get().strip() != self.field_text(key, saved)
                or self.is_override(key) != (key in self.profile_state["overrides"])):
            return f"Edited · {base}"
        if self.is_override(key):
            return f"Profile · {base}"
        return base

    def reset_field(self, key):
        self.overrides.discard(key)
        self.values[key].set(self.fallback(key))

    def draft(self):
        saved = self.profile_state["profile"]
        draft = {}
        for key, variable in self.values.items():
            override = self.is_override(key)
            if (variable.get().strip() != self.field_text(key, saved)
                    or override != (key in self.profile_state["overrides"])):
                draft[key] = variable.get() if override else None
        return draft

    def show_profile(self, state, draft):
        self.profile_state = state
        self.overrides = set(state["overrides"])
        for key, variable in self.values.items():
            value = self.field_text(key, state["profile"])
            if key in draft:
                pending = draft[key]
                if pending is None:
                    self.overrides.discard(key)
                    value = self.fallback(key)
                elif isinstance(pending, str):
                    self.overrides.add(key)
                    value = pending
            variable.set(value)

    def restore_target(self):
        cached = self.preferences["targets"].get(self.display_host)
        cached = cached if isinstance(cached, dict) else {}
        state = cached.get("state")
        if not isinstance(state, dict) or not all(isinstance(state.get(key), dict)
                                                 for key in ("profile", "cli", "defaults", "overrides")):
            state = {"profile": DEFAULT_OPTIONS, "defaults": DEFAULT_OPTIONS, "cli": {}, "overrides": {}}
        draft = cached.get("draft")
        self.show_profile(state, draft if isinstance(draft, dict) else {})

    def remember(self):
        if self.display_host:
            self.preferences["targets"][self.display_host] = {
                "state": self.profile_state,
                "draft": self.draft(),
            }
        self.preferences["host"] = self.host.get().strip()
        try:
            write_profile(self.preferences_path, self.preferences)
        except OSError as exc:
            self.status.set(f"Could not save local hardware settings: {exc}")
            return False
        return True

    def options(self):
        options = {}
        for key, label, _, _ in FIELDS:
            value = self.values[key].get().strip()
            if key in BASE_OPTIONS and not value:
                raise ValueError(f"{label} is required")
            if value and self.is_override(key):
                if key in NUMBER_OPTIONS:
                    try:
                        value = int(value)
                    except ValueError as exc:
                        raise ValueError(f"{label} requires an integer") from exc
                if key in BOOLEAN_OPTIONS:
                    value = value == "true"
                options[key] = value
        return options

    def request(self, action):
        try:
            host = hardware_target(self.host.get(), self.port)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        if not host or self.busy or (action == "apply" and host != self.loaded_host):
            return
        if host != self.display_host:
            self.remember()
            self.display_host = host
            self.loaded_host = None
            self.restore_target()
        self.host.set(host)
        message = {"action": action}
        try:
            if action == "apply":
                message["profile"] = self.options()
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.busy = True
        self.refresh_buttons()
        self.status.set("Loading hardware profile…" if action == "read" else "Applying hardware profile…")
        future = self.pool.submit(http_request, host, message)
        self.poll_id = self.after(80, self.finish, future, host, action)

    def finish(self, future, host, action):
        if not future.done():
            self.poll_id = self.after(80, self.finish, future, host, action)
            return
        self.poll_id = None
        try:
            state = future.result()
        except (OSError, ValueError, RuntimeError) as exc:
            self.loaded_host = None if action == "read" else self.loaded_host
            saved = self.remember()
            if saved:
                self.status.set(f"{exc} · Local settings kept.")
        else:
            self.loaded_host = host
            pending = self.draft() if action == "read" else {}
            self.show_profile(state, pending)
            if self.remember():
                status = f"Profile {'saved' if action == 'apply' else 'loaded'} on {host}."
                self.status.set(status + (" Local changes restored." if self.draft() else ""))
        self.busy = False
        self.refresh_buttons()

    def close(self):
        self.remember()
        if self.poll_id is not None:
            self.after_cancel(self.poll_id)
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.destroy()
