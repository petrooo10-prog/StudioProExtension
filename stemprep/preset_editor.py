"""Preset editor dialog: colour + fader target per track type, and the overall level range."""
import copy
import re
import tkinter as tk
from tkinter import colorchooser, messagebox, simpledialog, ttk

from . import presets
from .classify import RHYTHM


class PresetEditor(tk.Toplevel):
    def __init__(self, master, preset, colors, on_saved):
        super().__init__(master)
        self.C, self.on_saved = colors, on_saved
        self.preset = copy.deepcopy(preset)
        self.title("Edit preset - colours & levels")
        self.configure(bg=colors["bg"])
        self.geometry("640x780")
        self.minsize(600, 560)
        self.transient(master)
        self._build()
        try:
            from .gui import _dark_titlebar
            self.after(60, lambda: _dark_titlebar(self))
        except Exception:
            pass
        self.grab_set()

    # ------------------------------------------------------------------ UI
    def _build(self):
        C = self.C
        for w in self.winfo_children():
            w.destroy()
        self.swatches, self.fader_vars, self.bal_vars = {}, {}, {}
        root = ttk.Frame(self, padding=16)
        root.pack(fill="both", expand=True)

        ttk.Label(root, text="Preset: " + self.preset.get("name", "Default"), style="H1.TLabel").pack(anchor="w")
        ttk.Label(root, text="Click a colour square to change it. These colours are written to the "
                             "track and mixer channel in Studio Pro.", style="Hint.TLabel",
                  wraplength=520, justify="left").pack(anchor="w", pady=(2, 10))

        top = ttk.Frame(root, style="Card.TFrame", padding=12)
        top.pack(fill="x")
        row = ttk.Frame(top, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="All drums & percussion", style="Card.TLabel", width=24).pack(side="left")
        self.group_btn = tk.Button(row, width=5, relief="flat", bd=0, cursor="hand2",
                                   bg=self.preset["categories"]["Kick"]["color"],
                                   activebackground=self.preset["categories"]["Kick"]["color"],
                                   command=self.pick_group)
        self.group_btn.pack(side="left")
        lv = self.preset["levels"]
        self.mode_var = tk.StringVar(value="Peak range (legacy)" if lv.get("mode") == "peak"
                                     else "Mix balance (loudness)")
        for label, build in (("Fader mode", "mode"), ("Mix loudness target (LUFS)", "mix"),
                             ("Backing vocals vs lead (dB)", "bv"), ("Peak ceiling after fader (dBFS)", "ceil"),
                             ("Legacy peak range min / max (dB)", "legacy")):
            r = ttk.Frame(top, style="Card.TFrame")
            r.pack(fill="x", pady=(8, 0))
            ttk.Label(r, text=label, style="Card.TLabel", width=30).pack(side="left")
            if build == "mode":
                ttk.Combobox(r, textvariable=self.mode_var, state="readonly", width=24,
                             values=["Mix balance (loudness)", "Peak range (legacy)"]).pack(side="left")
            elif build == "mix":
                self.mix_var = tk.DoubleVar(value=lv.get("mix_lufs", -20.0))
                ttk.Spinbox(r, from_=-40, to=-6, increment=1, textvariable=self.mix_var, width=7).pack(side="left")
            elif build == "bv":
                self.bv_var = tk.DoubleVar(value=lv.get("backing_vocal_db", -6.0))
                ttk.Spinbox(r, from_=-20, to=0, increment=1, textvariable=self.bv_var, width=7).pack(side="left")
            elif build == "ceil":
                self.ceil_var = tk.DoubleVar(value=lv.get("peak_ceiling_db", -3.0))
                ttk.Spinbox(r, from_=-20, to=0, increment=0.5, textvariable=self.ceil_var, width=7).pack(side="left")
            else:
                self.min_var, self.max_var = tk.DoubleVar(value=lv["min_db"]), tk.DoubleVar(value=lv["max_db"])
                ttk.Spinbox(r, from_=-40, to=0, increment=1, textvariable=self.min_var, width=6).pack(side="left")
                ttk.Label(r, text="  to  ", style="Card.TLabel").pack(side="left")
                ttk.Spinbox(r, from_=-40, to=0, increment=1, textvariable=self.max_var, width=6).pack(side="left")

        # scrollable category list
        box = ttk.Frame(root, style="Card.TFrame")
        canvas = tk.Canvas(box, bg=C["card"], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, style="Card.TFrame", padding=(12, 8))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind("<Enter>", lambda e: canvas.bind_all(
            "<MouseWheel>", lambda ev: canvas.yview_scroll(int(-ev.delta / 120), "units")))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        hdr = ttk.Frame(inner, style="Card.TFrame")
        hdr.pack(fill="x", pady=(0, 4))
        ttk.Label(hdr, text="TYPE", style="H2.TLabel", width=14).pack(side="left", padx=(58, 0))
        ttk.Label(hdr, text="BALANCE vs lead vocal (dB)", style="H2.TLabel", width=26).pack(side="left")
        ttk.Label(hdr, text="PEAK TARGET (legacy)", style="H2.TLabel").pack(side="left")
        cats = self.preset["categories"]
        for cat in sorted(cats, key=lambda c: cats[c]["order"]):
            r = ttk.Frame(inner, style="Card.TFrame")
            r.pack(fill="x", pady=2)
            col = cats[cat]["color"]
            b = tk.Button(r, width=5, relief="flat", bd=0, cursor="hand2", bg=col, activebackground=col,
                          command=lambda c=cat: self.pick(c))
            b.pack(side="left", padx=(0, 12))
            self.swatches[cat] = b
            ttk.Label(r, text=cat, style="Card.TLabel", width=14).pack(side="left")
            bv = tk.DoubleVar(value=cats[cat].get("balance_db", -10.0))
            self.bal_vars[cat] = bv
            ttk.Spinbox(r, from_=-30, to=6, increment=0.5, textvariable=bv, width=7).pack(side="left", padx=(0, 60))
            v = tk.DoubleVar(value=cats[cat]["fader_target_db"])
            self.fader_vars[cat] = v
            ttk.Spinbox(r, from_=-40, to=0, increment=0.5, textvariable=v, width=7).pack(side="left")

        foot = ttk.Frame(root)
        foot.pack(side="bottom", fill="x", pady=(12, 0))          # always visible, even in a small window
        box.pack(fill="both", expand=True, pady=(12, 0))
        ttk.Button(foot, text="Reset to defaults", command=self.reset).pack(side="left")
        ttk.Button(foot, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(foot, text="Save as...", command=self.save_as).pack(side="right", padx=8)
        ttk.Button(foot, text="Save", style="Accent.TButton", command=self.save).pack(side="right")

    # ------------------------------------------------------------- actions
    def _ask_color(self, current, title):
        res = colorchooser.askcolor(color=current, parent=self, title=title)
        return res[1].upper() if res and res[1] else None

    def pick(self, cat):
        c = self._ask_color(self.preset["categories"][cat]["color"], f"Colour for {cat}")
        if c:
            self.preset["categories"][cat]["color"] = c
            self.swatches[cat].configure(bg=c, activebackground=c)

    def pick_group(self):
        c = self._ask_color(self.preset["categories"]["Kick"]["color"], "Colour for all drums & percussion")
        if not c:
            return
        for cat in RHYTHM:
            if cat in self.preset["categories"]:
                self.preset["categories"][cat]["color"] = c
                self.swatches[cat].configure(bg=c, activebackground=c)
        self.group_btn.configure(bg=c, activebackground=c)

    def reset(self):
        if messagebox.askyesno("StemPrep", "Reset all colours and levels to the defaults?", parent=self):
            d = copy.deepcopy(presets.DEFAULT_PRESET)
            self.preset["categories"], self.preset["levels"] = d["categories"], d["levels"]
            self._build()

    def _collect(self):
        try:
            lo, hi = float(self.min_var.get()), float(self.max_var.get())
            for cat, v in self.fader_vars.items():
                self.preset["categories"][cat]["fader_target_db"] = float(v.get())
            for cat, v in self.bal_vars.items():
                self.preset["categories"][cat]["balance_db"] = float(v.get())
            self.preset["levels"].update(
                mode="peak" if self.mode_var.get().startswith("Peak") else "balance",
                mix_lufs=float(self.mix_var.get()), backing_vocal_db=float(self.bv_var.get()),
                peak_ceiling_db=float(self.ceil_var.get()))
        except (tk.TclError, ValueError):
            messagebox.showerror("StemPrep", "Levels must be numbers.", parent=self)
            return False
        if lo > hi:
            messagebox.showerror("StemPrep", "The level range minimum must not be above the maximum.", parent=self)
            return False
        self.preset["levels"]["min_db"], self.preset["levels"]["max_db"] = lo, hi
        return True

    def _finish(self, name):
        presets.save_preset(self.preset, name)
        self.on_saved(name, self.preset)
        self.destroy()

    def save(self):
        if self._collect():
            self._finish(self.preset.get("name", "Default"))

    def save_as(self):
        if not self._collect():
            return
        name = simpledialog.askstring("Save preset as", "Preset name:", parent=self)
        name = re.sub(r"[^\w \-]", "", name or "").strip()
        if name:
            self._finish(name)
