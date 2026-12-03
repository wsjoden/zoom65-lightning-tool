#!/usr/bin/env python3
"""
Zoom65 Lighting - a small GUI to adjust the RGB lighting of a
Meletrix Zoom65 Essential Edition V2 (and other VIA "qmk_rgblight" boards).

Run:  python zoom65_lighting.py           (GUI)
      python zoom65_lighting.py --help    (command-line options)
"""

from __future__ import annotations

import argparse
import colorsys
import json
import os
import sys
from pathlib import Path

import via_hid as via

APP_NAME = "Zoom65 Lighting"
# Presets live in %APPDATA%\Zoom65Lighting so they work for both the script and the .exe.
PRESETS_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "Zoom65Lighting"
PRESETS_FILE = PRESETS_DIR / "presets.json"

BUILTIN_PRESETS = {
    "Warm white": {"effect": 1, "brightness": 180, "speed": 128, "color": [20, 90]},
    "Cool white": {"effect": 1, "brightness": 200, "speed": 128, "color": [150, 25]},
    "Red": {"effect": 1, "brightness": 200, "speed": 128, "color": [0, 255]},
    "Ocean breathing": {"effect": 2, "brightness": 200, "speed": 90, "color": [150, 255]},
    "Rainbow swirl": {"effect": 9, "brightness": 200, "speed": 128, "color": [0, 255]},
    "Lights off": {"effect": 0, "brightness": 0, "speed": 128, "color": [0, 0]},
}

SHORTCUTS = [
    ("Connection", [
        ("FN + Space", "Wired (USB) mode"),
        ("FN + Z / X / C  (hold 3 s)", "Bluetooth pairing, slot 1 / 2 / 3 (green / blue / yellow)"),
        ("FN + Z / X  (short press)", "Switch to Bluetooth mode"),
    ]),
    ("System", [
        ("FN + Q", "Windows mode"),
        ("FN + W", "Mac mode"),
        ("FN + Caps Lock", "Turn the keyboard on / off"),
        ("Space + N  (hold, then plug in USB)", "Toggle NKRO (wired mode)"),
        ("Space + M  (hold, then plug in USB)", "Charging indicator on / off"),
        ("FN + Right Shift + R  (hold 3 s)", "Reset the keyboard"),
        ("Space + Backspace  (hold while plugging in)", "Restore factory settings"),
    ]),
    ("Lighting", [
        ("FN + \\", "RGB on / off"),
        ("FN + ]", "Next lighting effect"),
        ("FN + /", "Light test"),
        ("FN + P  /  FN + ;", "Hue up / down"),
        ("FN + [  /  FN + '", "Saturation up / down"),
        ("FN + Up  /  FN + Down", "Brightness up / down"),
        ("FN + Right  /  FN + Left", "Effect speed up / down"),
    ]),
]


# ---------------------------------------------------------------- presets
def load_presets() -> dict:
    presets = dict(BUILTIN_PRESETS)
    try:
        presets.update(json.loads(PRESETS_FILE.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except Exception as e:  # corrupt file - don't crash the app
        print(f"Could not read {PRESETS_FILE}: {e}", file=sys.stderr)
    return presets


def save_user_preset(name: str, state: dict):
    try:
        data = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    data[name] = state
    PRESETS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PRESETS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def delete_user_preset(name: str) -> bool:
    try:
        data = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return False
    if name not in data:
        return False
    del data[name]
    PRESETS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return True


def hs_to_hex(hue: int, sat: int, val: int = 255) -> str:
    r, g, b = colorsys.hsv_to_rgb(hue / 255, sat / 255, val / 255)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


# ---------------------------------------------------------------- GUI
def _enable_windows_dpi_awareness():
    """Keep the window sharp on high-DPI (125 %/150 %) Windows displays."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def run_gui(args):
    _enable_windows_dpi_awareness()
    import tkinter as tk
    from tkinter import colorchooser, messagebox, simpledialog, ttk

    class App(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title(APP_NAME)
            self.minsize(560, 560)
            self.kb: via.ViaKeyboard | None = None
            self.devices: list[via.DeviceInfo] = []
            self.dirty = False
            self._loading = False
            self._pending: dict[str, str] = {}
            self._last_effect_on = 1

            self.brightness = tk.IntVar(value=128)
            self.effect = tk.StringVar(value=via.RGBLIGHT_EFFECTS[1])
            self.speed = tk.IntVar(value=128)
            self.hue = tk.IntVar(value=0)
            self.sat = tk.IntVar(value=255)
            self.dialect_choice = tk.StringVar(value="Auto")
            self.status = tk.StringVar(value="Not connected")

            self._build()
            self.protocol("WM_DELETE_WINDOW", self.on_close)
            self.refresh_devices(auto_connect=True)

        # ----------------------------------------------------------- layout
        def _build(self):
            pad = {"padx": 8, "pady": 4}
            top = ttk.Frame(self)
            top.pack(fill="x", **pad)
            ttk.Label(top, text="Keyboard:").pack(side="left")
            self.device_box = ttk.Combobox(top, state="readonly", width=42)
            self.device_box.pack(side="left", fill="x", expand=True, padx=4)
            ttk.Button(top, text="Refresh", command=self.refresh_devices).pack(side="left")
            self.connect_btn = ttk.Button(top, text="Connect", command=self.toggle_connect)
            self.connect_btn.pack(side="left", padx=(4, 0))

            proto = ttk.Frame(self)
            proto.pack(fill="x", **pad)
            ttk.Label(proto, text="Protocol:").pack(side="left")
            ttk.Combobox(
                proto, state="readonly", width=22, textvariable=self.dialect_choice,
                values=["Auto", "VIA v3 (channel)", "Legacy (VIA v2)"],
            ).pack(side="left", padx=4)
            ttk.Label(proto, textvariable=self.status, foreground="#555").pack(side="left", padx=8)

            nb = ttk.Notebook(self)
            nb.pack(fill="both", expand=True, **pad)
            nb.add(self._build_lighting(nb), text="Lighting")
            nb.add(self._build_shortcuts(nb), text="Keyboard shortcuts")
            nb.add(self._build_help(nb), text="Help")

        def _slider(self, parent, row, label, var, key):
            ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=6)
            scale = ttk.Scale(parent, from_=0, to=255, variable=var,
                              command=lambda _v: self._on_slider(var, key))
            scale.grid(row=row, column=1, sticky="ew", padx=8)
            val = ttk.Label(parent, width=4, anchor="e")
            val.grid(row=row, column=2, sticky="e")
            var.trace_add("write", lambda *_: val.config(text=str(int(float(var.get())))))
            val.config(text=str(var.get()))
            return scale

        def _build_lighting(self, parent):
            f = ttk.Frame(parent, padding=10)
            f.columnconfigure(1, weight=1)

            ttk.Label(f, text="Effect").grid(row=0, column=0, sticky="w", pady=6)
            eff = ttk.Combobox(f, state="readonly", textvariable=self.effect,
                               values=[f"{i:2d}  {n}" for i, n in enumerate(via.RGBLIGHT_EFFECTS)])
            eff.grid(row=0, column=1, columnspan=2, sticky="ew", padx=8)
            eff.bind("<<ComboboxSelected>>", lambda _e: self.push(via.EFFECT))
            self.effect_box = eff

            self._slider(f, 1, "Brightness", self.brightness, via.BRIGHTNESS)
            self._slider(f, 2, "Effect speed", self.speed, via.SPEED)
            self._slider(f, 3, "Hue", self.hue, via.COLOR)
            self._slider(f, 4, "Saturation", self.sat, via.COLOR)

            colrow = ttk.Frame(f)
            colrow.grid(row=5, column=0, columnspan=3, sticky="ew", pady=8)
            self.swatch = tk.Label(colrow, width=6, relief="groove", bg="#ff0000")
            self.swatch.pack(side="left", ipady=8)
            ttk.Button(colrow, text="Pick colour…", command=self.pick_color).pack(side="left", padx=8)
            for name, (h, s) in [("White", (0, 0)), ("Red", (0, 255)), ("Orange", (21, 255)),
                                 ("Yellow", (43, 255)), ("Green", (85, 255)), ("Cyan", (128, 255)),
                                 ("Blue", (170, 255)), ("Purple", (191, 255)), ("Pink", (234, 200))]:
                b = tk.Button(colrow, width=2, bg=hs_to_hex(h, s), activebackground=hs_to_hex(h, s),
                              relief="flat", command=lambda h=h, s=s: self.set_color(h, s))
                b.pack(side="left", padx=1)
            self.hue.trace_add("write", lambda *_: self._update_swatch())
            self.sat.trace_add("write", lambda *_: self._update_swatch())

            onoff = ttk.Frame(f)
            onoff.grid(row=6, column=0, columnspan=3, sticky="ew", pady=4)
            ttk.Button(onoff, text="Lights off", command=self.lights_off).pack(side="left")
            ttk.Button(onoff, text="Lights on", command=self.lights_on).pack(side="left", padx=4)

            ttk.Separator(f).grid(row=7, column=0, columnspan=3, sticky="ew", pady=10)

            pr = ttk.Frame(f)
            pr.grid(row=8, column=0, columnspan=3, sticky="ew")
            ttk.Label(pr, text="Preset:").pack(side="left")
            self.preset_box = ttk.Combobox(pr, state="readonly", width=24)
            self.preset_box.pack(side="left", padx=4)
            ttk.Button(pr, text="Apply", command=self.apply_preset).pack(side="left")
            ttk.Button(pr, text="Save current as…", command=self.save_preset).pack(side="left", padx=4)
            ttk.Button(pr, text="Delete", command=self.delete_preset).pack(side="left")
            self._reload_presets()

            act = ttk.Frame(f)
            act.grid(row=9, column=0, columnspan=3, sticky="ew", pady=(16, 0))
            ttk.Button(act, text="Reload from keyboard", command=self.read_from_kb).pack(side="left")
            self.save_btn = ttk.Button(act, text="Save to keyboard", command=self.save_to_kb)
            self.save_btn.pack(side="right")
            ttk.Label(f, foreground="#777", wraplength=500, justify="left",
                      text="Changes are previewed live. Press \"Save to keyboard\" to keep them "
                           "after unplugging / sleep.").grid(row=10, column=0, columnspan=3,
                                                             sticky="w", pady=(8, 0))
            return f

        def _build_shortcuts(self, parent):
            f = ttk.Frame(parent, padding=10)
            ttk.Label(f, wraplength=520, justify="left", foreground="#555",
                      text="These settings live in the keyboard firmware and are changed with key "
                           "combos, not over USB. Reference for the Zoom65 V2 / EE V2 PCB.").pack(anchor="w")
            tree = ttk.Treeview(f, columns=("keys", "action"), show="tree headings", height=18)
            tree.heading("#0", text="")
            tree.heading("keys", text="Keys")
            tree.heading("action", text="Action")
            tree.column("#0", width=110, stretch=False)
            tree.column("keys", width=230)
            tree.column("action", width=260)
            for group, items in SHORTCUTS:
                g = tree.insert("", "end", text=group, open=True)
                for keys, action in items:
                    tree.insert(g, "end", values=(keys, action))
            tree.pack(fill="both", expand=True, pady=(8, 0))
            return f

        def _build_help(self, parent):
            f = ttk.Frame(parent, padding=10)
            text = (
                "• Connect the keyboard with a USB cable and switch it to wired mode (FN + Space). "
                "Lighting can't be changed over Bluetooth or 2.4 GHz.\n\n"
                "• Close VIA (web or desktop) first — only one app can talk to the keyboard at a time.\n\n"
                "• If nothing shows up, try the \"Protocol\" box: Auto picks VIA v3 for protocol ≥ 11 "
                "and legacy otherwise.\n\n"
                "• The Zoom65 firmware isn't stock QMK, so a few effect numbers may give a different "
                "animation than the name says.\n\n"
                "• Key remapping, knob mapping and macros: use usevia.app with the Zoom65 V2 JSON.\n\n"
                f"• Your saved presets are stored in {PRESETS_FILE}"
            )
            ttk.Label(f, text=text, wraplength=520, justify="left").pack(anchor="w")
            return f

        # -------------------------------------------------------- devices
        def refresh_devices(self, auto_connect=False):
            try:
                self.devices = via.find_keyboards()
            except via.ViaError as e:
                messagebox.showerror(APP_NAME, str(e))
                self.devices = []
            self.device_box["values"] = [d.label for d in self.devices]
            if self.devices:
                self.device_box.current(0)
                if self.kb is None:
                    self.status.set(f"Found {len(self.devices)} VIA device(s)")
                if auto_connect and self.kb is None:
                    self.connect()
            else:
                self.device_box.set("")
                if self.kb is None:
                    self.status.set("No keyboard found — plug in the USB cable and press Refresh")

        def toggle_connect(self):
            if self.kb:
                self.disconnect()
            else:
                self.connect()

        def connect(self):
            idx = self.device_box.current()
            if idx < 0 or idx >= len(self.devices):
                messagebox.showinfo(APP_NAME, "Select a keyboard first (press Refresh).")
                return
            dev = self.devices[idx]
            choice = self.dialect_choice.get()
            preferred = {"VIA v3 (channel)": via.DIALECT_V3,
                         "Legacy (VIA v2)": via.DIALECT_LEGACY}.get(choice)
            kb = None
            try:
                kb = via.ViaKeyboard.open(dev.path)
                kb.get_protocol_version()
                kb.detect_dialect(preferred)
            except via.ViaError as e:
                if kb:
                    kb.close()
                self.status.set("Connection failed")
                messagebox.showerror(APP_NAME, str(e))
                return
            self.kb = kb
            self.connect_btn.config(text="Disconnect")
            self.status.set(f"Connected · VIA protocol {kb.protocol_version} · "
                            f"{'v3' if kb.dialect == via.DIALECT_V3 else 'legacy'} commands")
            self.read_from_kb()

        def disconnect(self):
            if self.kb and self.dirty and messagebox.askyesno(
                    APP_NAME, "Save the current lighting to the keyboard before disconnecting?"):
                self.save_to_kb()
            if self.kb:
                self.kb.close()
            self.kb = None
            self.connect_btn.config(text="Connect")
            self.status.set("Disconnected")

        # -------------------------------------------------------- state
        def state(self) -> dict:
            return {
                "effect": self._effect_index(),
                "brightness": int(float(self.brightness.get())),
                "speed": int(float(self.speed.get())),
                "color": [int(float(self.hue.get())), int(float(self.sat.get()))],
            }

        def set_state(self, st: dict):
            self._loading = True
            try:
                e = int(st.get("effect", 1))
                if 0 <= e < len(via.RGBLIGHT_EFFECTS):
                    self.effect_box.current(e)
                else:
                    self.effect.set(f"{e:2d}  (custom)")
                self.brightness.set(int(st.get("brightness", 128)))
                self.speed.set(int(st.get("speed", 128)))
                h, s = st.get("color", [0, 255])
                self.hue.set(int(h))
                self.sat.set(int(s))
            finally:
                self._loading = False

        def _effect_index(self) -> int:
            try:
                return int(self.effect.get().split()[0])
            except (ValueError, IndexError):
                return 1

        def _update_swatch(self):
            try:
                self.swatch.config(bg=hs_to_hex(int(float(self.hue.get())), int(float(self.sat.get()))))
            except tk.TclError:
                pass

        # -------------------------------------------------------- writes
        def _on_slider(self, var, key):
            # Snap to integers and debounce writes while dragging.
            v = int(float(var.get()))
            if var.get() != v:
                var.set(v)
            self.push(key, debounce=True)

        def push(self, key, debounce=False):
            if self._loading:
                return
            if debounce:
                if key in self._pending:
                    self.after_cancel(self._pending[key])
                self._pending[key] = self.after(60, lambda: self._send(key))
            else:
                self._send(key)

        def _send(self, key):
            self._pending.pop(key, None)
            if not self.kb:
                return
            st = self.state()
            try:
                if key == via.EFFECT:
                    self.kb.set(via.EFFECT, st["effect"])
                    if st["effect"] != 0:
                        self._last_effect_on = st["effect"]
                elif key == via.BRIGHTNESS:
                    self.kb.set(via.BRIGHTNESS, st["brightness"])
                elif key == via.SPEED:
                    self.kb.set(via.SPEED, st["speed"])
                elif key == via.COLOR:
                    self.kb.set(via.COLOR, *st["color"])
                self.dirty = True
            except via.ViaError as e:
                self._lost(e)

        def _lost(self, err):
            if self.kb:
                self.kb.close()
            self.kb = None
            self.connect_btn.config(text="Connect")
            self.status.set("Connection lost")
            messagebox.showerror(APP_NAME, f"Lost connection to the keyboard:\n{err}")

        def set_color(self, h, s):
            self.hue.set(h)
            self.sat.set(s)
            self.push(via.COLOR)

        def pick_color(self):
            init = hs_to_hex(int(self.hue.get()), int(self.sat.get()))
            rgb, _hex = colorchooser.askcolor(color=init, title="Lighting colour", parent=self)
            if not rgb:
                return
            h, s, _v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
            self.set_color(round(h * 255) % 256, round(s * 255))

        def lights_off(self):
            cur = self._effect_index()
            if cur != 0:
                self._last_effect_on = cur
            self.effect_box.current(0)
            self.push(via.EFFECT)

        def lights_on(self):
            self.effect_box.current(self._last_effect_on if self._last_effect_on < len(via.RGBLIGHT_EFFECTS) else 1)
            if int(self.brightness.get()) == 0:
                self.brightness.set(160)
                self.push(via.BRIGHTNESS)
            self.push(via.EFFECT)

        def read_from_kb(self):
            if not self.kb:
                return
            try:
                st = self.kb.read_all()
            except via.ViaError as e:
                self._lost(e)
                return
            self.set_state({"effect": st[via.EFFECT], "brightness": st[via.BRIGHTNESS],
                            "speed": st[via.SPEED], "color": list(st[via.COLOR])})
            if st[via.EFFECT]:
                self._last_effect_on = st[via.EFFECT]
            self.dirty = False

        def save_to_kb(self):
            if not self.kb:
                messagebox.showinfo(APP_NAME, "Not connected.")
                return
            try:
                self.kb.save()
                self.dirty = False
                self.status.set(self.status.get().split(" · saved")[0] + " · saved ✓")
            except via.ViaError as e:
                self._lost(e)

        # -------------------------------------------------------- presets
        def _reload_presets(self, select=None):
            self.presets = load_presets()
            names = list(self.presets)
            self.preset_box["values"] = names
            if select in names:
                self.preset_box.set(select)
            elif names and not self.preset_box.get():
                self.preset_box.current(0)

        def apply_preset(self):
            name = self.preset_box.get()
            if name not in self.presets:
                return
            self.set_state(self.presets[name])
            if self.kb:
                try:
                    self.kb.write_all({via.EFFECT: self._effect_index(),
                                       via.BRIGHTNESS: int(self.brightness.get()),
                                       via.SPEED: int(self.speed.get()),
                                       via.COLOR: (int(self.hue.get()), int(self.sat.get()))})
                    self.dirty = True
                except via.ViaError as e:
                    self._lost(e)

        def save_preset(self):
            name = simpledialog.askstring(APP_NAME, "Preset name:", parent=self)
            if not name:
                return
            save_user_preset(name.strip(), self.state())
            self._reload_presets(select=name.strip())

        def delete_preset(self):
            name = self.preset_box.get()
            if name in BUILTIN_PRESETS:
                messagebox.showinfo(APP_NAME, "Built-in presets can't be deleted.")
                return
            if name and delete_user_preset(name):
                self.preset_box.set("")
                self._reload_presets()

        def on_close(self):
            if self.kb:
                self.disconnect()
            self.destroy()

    App().mainloop()


# ---------------------------------------------------------------- CLI
def run_cli(args) -> int:
    try:
        devices = via.find_keyboards()
    except via.ViaError as e:
        print(e, file=sys.stderr)
        return 1
    if args.list:
        if not devices:
            print("No VIA keyboards found.")
        for i, d in enumerate(devices):
            print(f"[{i}] {d.label}")
        return 0
    if not devices:
        print("No VIA keyboard found. Connect the Zoom65 with a USB cable.", file=sys.stderr)
        return 1
    if args.device >= len(devices):
        print(f"No device #{args.device}; use --list.", file=sys.stderr)
        return 1
    kb = via.ViaKeyboard.open(devices[args.device].path)
    try:
        kb.get_protocol_version()
        kb.detect_dialect({"v3": via.DIALECT_V3, "legacy": via.DIALECT_LEGACY}.get(args.protocol))
        if args.preset:
            presets = load_presets()
            if args.preset not in presets:
                print(f"Unknown preset '{args.preset}'. Available: {', '.join(presets)}", file=sys.stderr)
                return 1
            p = presets[args.preset]
            kb.write_all({via.EFFECT: p["effect"], via.BRIGHTNESS: p["brightness"],
                          via.SPEED: p["speed"], via.COLOR: tuple(p["color"])})
        if args.effect is not None:
            kb.set(via.EFFECT, args.effect)
        if args.brightness is not None:
            kb.set(via.BRIGHTNESS, args.brightness)
        if args.speed is not None:
            kb.set(via.SPEED, args.speed)
        if args.hue is not None or args.sat is not None:
            h, s = kb.get(via.COLOR)
            kb.set(via.COLOR, args.hue if args.hue is not None else h,
                   args.sat if args.sat is not None else s)
        if args.save:
            kb.save()
        st = kb.read_all()
        eff = st[via.EFFECT]
        name = via.RGBLIGHT_EFFECTS[eff] if eff < len(via.RGBLIGHT_EFFECTS) else "?"
        print(f"protocol={kb.protocol_version} dialect={kb.dialect} effect={eff} ({name}) "
              f"brightness={st[via.BRIGHTNESS]} speed={st[via.SPEED]} "
              f"hue={st[via.COLOR][0]} sat={st[via.COLOR][1]}" + (" [saved]" if args.save else ""))
        return 0
    except via.ViaError as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        kb.close()


def main():
    p = argparse.ArgumentParser(description=f"{APP_NAME}: adjust Zoom65 EE V2 RGB lighting over VIA.")
    p.add_argument("--list", action="store_true", help="list detected keyboards and exit")
    p.add_argument("--device", type=int, default=0, help="device index from --list (default 0)")
    p.add_argument("--protocol", choices=["auto", "v3", "legacy"], default="auto")
    p.add_argument("--effect", type=int, help="effect number (0 = off, 1 = solid colour)")
    p.add_argument("--brightness", type=int, help="0-255")
    p.add_argument("--speed", type=int, help="0-255")
    p.add_argument("--hue", type=int, help="0-255")
    p.add_argument("--sat", type=int, help="0-255")
    p.add_argument("--preset", help="apply a preset by name")
    p.add_argument("--save", action="store_true", help="store settings in the keyboard")
    args = p.parse_args()

    cli = any(v is not None for v in (args.effect, args.brightness, args.speed, args.hue,
                                       args.sat, args.preset)) or args.list or args.save
    if cli:
        sys.exit(run_cli(args))
    try:
        run_gui(args)
    except ImportError as e:
        print(f"Tkinter is not available ({e}). Reinstall Python from python.org with the "
              "'tcl/tk and IDLE' option ticked. You can still use the command-line options (--help).",
              file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
