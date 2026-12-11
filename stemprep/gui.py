"""StemPrep GUI: dark, modern look built on ttk (no extra dependencies). English only."""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from . import chords as chordmod, exporter, paths, pipeline, presets
from .preset_editor import PresetEditor

try:                                   # optional drag & drop: pip install tkinterdnd2
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _Base = TkinterDnD.Tk
    HAVE_DND = True
except Exception:
    _Base, HAVE_DND = tk.Tk, False

C = dict(bg="#0F1115", card="#171A21", card2="#1E222B", line="#2A2F3A", text="#E6E8EE",
         muted="#8B93A5", accent="#4F8CFF", accent_hi="#6AA0FF", accent_dn="#3B73D9",
         accent_off="#26324F", warn="#F5A623", bad="#FF6B6B", ok="#3DDC97", sel="#26324A")


def _dark_titlebar(win):
    """Dark window caption on Windows 10 (build 18985+) / 11. Silently ignored elsewhere."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


class App(_Base):
    def __init__(self):
        super().__init__()
        self.title("StemPrep")
        self.geometry("1180x720")
        self.minsize(960, 600)
        self.files, self.analysis, self.last_song = [], None, None
        self.preset = presets.load_preset("Default")
        self.q = queue.Queue()
        self._swatches = {}
        self._style()
        self._build()
        self.after(60, lambda: _dark_titlebar(self))
        self.after(100, self._poll)

    # ------------------------------------------------------------------ theme
    def _style(self):
        self.configure(bg=C["bg"])
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family="Segoe UI", size=10)
            except Exception:
                pass
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=C["bg"], foreground=C["text"], fieldbackground=C["card2"],
                    bordercolor=C["line"], lightcolor=C["line"], darkcolor=C["line"],
                    troughcolor=C["card2"], focuscolor=C["bg"], insertcolor=C["text"])
        s.configure("TFrame", background=C["bg"])
        s.configure("Card.TFrame", background=C["card"])
        s.configure("TLabel", background=C["bg"], foreground=C["text"])
        s.configure("Card.TLabel", background=C["card"], foreground=C["text"])
        s.configure("Muted.TLabel", background=C["card"], foreground=C["muted"])
        s.configure("Hint.TLabel", background=C["bg"], foreground=C["muted"])
        s.configure("Warn.TLabel", background=C["bg"], foreground=C["warn"])
        s.configure("H1.TLabel", background=C["bg"], foreground=C["text"], font=("Segoe UI Semibold", 16))
        s.configure("H2.TLabel", background=C["card"], foreground=C["muted"], font=("Segoe UI Semibold", 9))
        s.configure("Status.TLabel", background=C["bg"], foreground=C["muted"])

        s.configure("TButton", background=C["card2"], foreground=C["text"], borderwidth=0,
                    padding=(14, 8), relief="flat")
        s.map("TButton", background=[("active", "#272C38"), ("pressed", C["line"]),
                                     ("disabled", C["card"])],
              foreground=[("disabled", C["muted"])])
        s.configure("Accent.TButton", background=C["accent"], foreground="#FFFFFF", padding=(18, 9),
                    font=("Segoe UI Semibold", 10))
        s.map("Accent.TButton", background=[("active", C["accent_hi"]), ("pressed", C["accent_dn"]),
                                            ("disabled", C["accent_off"])],
              foreground=[("disabled", "#7F8BAA")])

        s.configure("TEntry", fieldbackground=C["card2"], foreground=C["text"], bordercolor=C["line"],
                    padding=7)
        s.map("TEntry", bordercolor=[("focus", C["accent"])])
        s.configure("TCombobox", fieldbackground=C["card2"], background=C["card2"], foreground=C["text"],
                    arrowcolor=C["muted"], bordercolor=C["line"], padding=6)
        s.map("TCombobox", fieldbackground=[("readonly", C["card2"])],
              foreground=[("readonly", C["text"])], bordercolor=[("focus", C["accent"])],
              selectbackground=[("readonly", C["card2"])], selectforeground=[("readonly", C["text"])])
        self.option_add("*TCombobox*Listbox.background", C["card2"])
        self.option_add("*TCombobox*Listbox.foreground", C["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", C["accent"])
        self.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
        s.configure("TSpinbox", fieldbackground=C["card2"], background=C["card2"], foreground=C["text"],
                    arrowcolor=C["muted"], bordercolor=C["line"], padding=4)
        s.map("TSpinbox", bordercolor=[("focus", C["accent"])])
        s.configure("TCheckbutton", background=C["card"], foreground=C["text"])
        s.map("TCheckbutton", background=[("active", C["card"])],
              indicatorcolor=[("selected", C["accent"]), ("!selected", C["card2"])])

        s.configure("Treeview", background=C["card"], fieldbackground=C["card"], foreground=C["text"],
                    rowheight=32, borderwidth=0)
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.map("Treeview", background=[("selected", C["sel"])], foreground=[("selected", C["text"])])
        s.configure("Treeview.Heading", background=C["card2"], foreground=C["muted"], relief="flat",
                    padding=(10, 9), font=("Segoe UI Semibold", 9))
        s.map("Treeview.Heading", background=[("active", C["line"])])
        for orient in ("Vertical", "Horizontal"):
            s.configure(f"{orient}.TScrollbar", background=C["line"], troughcolor=C["card"],
                        bordercolor=C["card"], arrowcolor=C["muted"], relief="flat", gripcount=0)
            s.map(f"{orient}.TScrollbar", background=[("active", "#3A4150")])
        s.configure("Horizontal.TProgressbar", troughcolor=C["card2"], background=C["accent"],
                    bordercolor=C["card2"], lightcolor=C["accent"], darkcolor=C["accent"], thickness=6)

    # ----------------------------------------------------------------- layout
    def _card(self, parent, title=None):
        f = ttk.Frame(parent, style="Card.TFrame", padding=14)
        if title:
            ttk.Label(f, text=title.upper(), style="H2.TLabel").pack(anchor="w", pady=(0, 8))
        return f

    def _build(self):
        root = ttk.Frame(self, padding=(20, 16, 20, 14))
        root.pack(fill="both", expand=True)

        # header
        head = ttk.Frame(root)
        head.pack(fill="x")
        ttk.Label(head, text="StemPrep", style="H1.TLabel").pack(side="left")
        ttk.Label(head, text="   stems  \u2192  named, coloured, level-balanced Studio One session",
                  style="Hint.TLabel").pack(side="left", pady=(6, 0))
        right = ttk.Frame(head)
        right.pack(side="right")
        ttk.Label(right, text="Preset", style="Hint.TLabel").pack(side="left", padx=(0, 8))
        self.preset_var = tk.StringVar(value="Default")
        self.preset_box = ttk.Combobox(right, textvariable=self.preset_var, values=presets.list_presets(),
                                       state="readonly", width=16)
        self.preset_box.pack(side="left")
        self.preset_box.bind("<<ComboboxSelected>>", lambda e: self.change_preset())
        ttk.Button(right, text="Edit colours & levels", command=self.edit_preset).pack(side="left", padx=(8, 0))

        # toolbar
        bar = ttk.Frame(root)
        bar.pack(fill="x", pady=(14, 10))
        ttk.Button(bar, text="+  Add files", command=self.add_files).pack(side="left")
        ttk.Button(bar, text="+  Add folder", command=self.add_folder).pack(side="left", padx=8)
        ttk.Button(bar, text="Clear", command=self.clear).pack(side="left")
        self.analyse_btn = ttk.Button(bar, text="Analyse", style="Accent.TButton", command=self.run_analysis)
        self.analyse_btn.pack(side="right")

        # table
        table = ttk.Frame(root, style="Card.TFrame")
        table.pack(fill="both", expand=True)
        cols = ("file", "type", "conf", "name", "fader", "notes")
        heads = ("File", "Detected type", "Confidence", "Track name", "Fader (dB)", "Notes")
        widths = (250, 120, 90, 130, 90, 420)
        self.tree = ttk.Treeview(table, columns=cols, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="")
        self.tree.column("#0", width=46, stretch=False)
        for c, h, w in zip(cols, heads, widths):
            self.tree.heading(c, text=h, anchor="w")
            self.tree.column(c, width=w, anchor="w", stretch=(c == "notes"))
        sb = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("low", foreground=C["warn"])
        self.tree.tag_configure("bad", foreground=C["bad"])
        self.tree.bind("<Double-1>", self._menu)
        self.tree.bind("<Button-3>", self._menu)
        self.empty = tk.Label(table, bg=C["card"], fg=C["muted"], font=("Segoe UI", 11), justify="center",
                              text=("Drop .wav stems here, or use  + Add files\n\n" if HAVE_DND else
                                    "Use  + Add files  or  + Add folder\n\n") +
                              "1  Add stems     2  Analyse     3  Export session     4  Open in Studio Pro")
        self.empty.place(relx=0.5, rely=0.5, anchor="center")
        if HAVE_DND:
            for w in (self, self.tree, self.empty):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self.on_drop)

        # session cards
        cards = ttk.Frame(root)
        cards.pack(fill="x", pady=(12, 0))
        cards.columnconfigure((0, 1, 2), weight=1, uniform="c")

        c1 = self._card(cards, "Tempo")
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        row = ttk.Frame(c1, style="Card.TFrame")
        row.pack(fill="x")
        self.bpm_var = tk.IntVar(value=120)
        ttk.Spinbox(row, from_=40, to=250, textvariable=self.bpm_var, width=5,
                    font=("Segoe UI Semibold", 20)).pack(side="left")
        ttk.Label(row, text=" BPM", style="Muted.TLabel").pack(side="left", pady=(10, 0))
        self.tempo_info = tk.StringVar(value="Run Analyse, or type the BPM yourself.")
        ttk.Label(c1, textvariable=self.tempo_info, style="Muted.TLabel", wraplength=330,
                  justify="left").pack(anchor="w", pady=(8, 0))

        c2 = self._card(cards, "Key")
        c2.grid(row=0, column=1, sticky="nsew", padx=8)
        self.key_var = tk.StringVar()
        ttk.Entry(c2, textvariable=self.key_var, width=14, font=("Segoe UI Semibold", 15)).pack(anchor="w")
        self.key_info = tk.StringVar(value="")
        ttk.Label(c2, textvariable=self.key_info, style="Muted.TLabel", wraplength=330,
                  justify="left").pack(anchor="w", pady=(8, 0))

        c3 = self._card(cards, "Session")
        c3.grid(row=0, column=2, sticky="nsew", padx=(8, 0))
        self.session_var = tk.StringVar(value="New Session")
        ttk.Entry(c3, textvariable=self.session_var).pack(fill="x")
        orow = ttk.Frame(c3, style="Card.TFrame")
        orow.pack(fill="x", pady=(8, 0))
        self.out_var = tk.StringVar(value=str(paths.default_songs_folder()))
        ttk.Entry(orow, textvariable=self.out_var).pack(side="left", fill="x", expand=True)
        ttk.Button(orow, text="...", width=3, command=self.pick_out).pack(side="left", padx=(6, 0))
        self.copy_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(c3, text="Copy wavs into the session's Media folder",
                        variable=self.copy_var).pack(anchor="w", pady=(8, 0))
        crow = ttk.Frame(c3, style="Card.TFrame")
        crow.pack(fill="x", pady=(6, 0))
        self.chord_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(crow, text="Detect chords \u2192 Chord track", variable=self.chord_var).pack(side="left")
        self.res_var = tk.StringVar(value="1 bar")
        ttk.Combobox(crow, textvariable=self.res_var, values=["2 beats", "1 bar", "2 bars"],
                     state="readonly", width=8).pack(side="right")

        self.warn_var = tk.StringVar(value="")
        ttk.Label(root, textvariable=self.warn_var, style="Warn.TLabel", wraplength=1100,
                  justify="left").pack(anchor="w", pady=(10, 0))

        # footer
        foot = ttk.Frame(root)
        foot.pack(fill="x", pady=(10, 0))
        self.export_btn = ttk.Button(foot, text="Export session", style="Accent.TButton",
                                     command=self.export, state="disabled")
        self.export_btn.pack(side="right")
        self.open_btn = ttk.Button(foot, text="Open in Studio Pro", command=self.open_song, state="disabled")
        self.open_btn.pack(side="right", padx=(0, 8))
        self.progress = ttk.Progressbar(foot, length=220, style="Horizontal.TProgressbar")
        self.progress.pack(side="right", padx=14)
        self.status = tk.StringVar(value="Add .wav stems to begin.")
        ttk.Label(foot, textvariable=self.status, style="Status.TLabel").pack(side="left")

    # --------------------------------------------------------------- helpers
    def _swatch(self, color):
        img = self._swatches.get(color)
        if img is None:
            img = tk.PhotoImage(width=18, height=18)
            img.put(color, to=(3, 3, 15, 15))
            self._swatches[color] = img
        return img

    def _set_empty(self):
        if self.tree.get_children():
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.5, anchor="center")

    # ---------------------------------------------------------- file handling
    def _add(self, items):
        have = set(self.files)
        for p in items:
            p = str(p)
            if p.lower().endswith(".wav") and p not in have:
                self.files.append(p)
                have.add(p)
        self.files.sort(key=lambda p: presets.natural_key(Path(p).name))
        self.analysis = None
        self.export_btn.config(state="disabled")
        self.fill_pending()
        self.status.set(f"{len(self.files)} file(s) loaded. Press Analyse.")

    def add_files(self):
        self._add(filedialog.askopenfilenames(filetypes=[("WAV audio", "*.wav")]))

    def add_folder(self):
        d = filedialog.askdirectory()
        if d:
            self._add(Path(d).glob("*.wav"))

    def on_drop(self, event):
        out = []
        for i in self.tk.splitlist(event.data):
            p = Path(i)
            out.extend(p.glob("*.wav") if p.is_dir() else [p])
        self._add(out)

    def clear(self):
        self.files, self.analysis = [], None
        self.tree.delete(*self.tree.get_children())
        self.export_btn.config(state="disabled")
        self.warn_var.set("")
        self.status.set("Cleared.")
        self._set_empty()

    def pick_out(self):
        d = filedialog.askdirectory(initialdir=self.out_var.get())
        if d:
            self.out_var.set(d)
            st = paths.load_settings()
            st["songs_folder"] = d
            paths.save_settings(st)

    def open_presets(self):
        import os
        os.startfile(str(paths.presets_dir()))          # Windows only (target platform)

    def edit_preset(self):
        PresetEditor(self, self.preset, C, self._preset_saved)

    def _preset_saved(self, name, preset):
        self.preset = preset
        self.preset_var.set(name)
        self.preset_box.configure(values=presets.list_presets())
        if self.analysis:
            keep = self.bpm_var.get()
            pipeline.refresh(self.analysis, self.preset)
            self.fill_table()
            self.bpm_var.set(keep)
        self.status.set(f"Preset '{name}' saved.")

    def open_song(self):
        """Open the last exported .song with Studio Pro (Windows file association)."""
        if not self.last_song or not Path(self.last_song).exists():
            messagebox.showinfo("StemPrep", "Export a session first.")
            return
        try:
            os.startfile(str(self.last_song))
        except Exception:
            try:
                subprocess.Popen(["explorer", "/select,", str(self.last_song)])
            except Exception as e:
                messagebox.showerror("StemPrep", f"Could not open the session:\n{e}")

    def change_preset(self):
        self.preset = presets.load_preset(self.preset_var.get())
        if self.analysis:
            keep = self.bpm_var.get()
            pipeline.refresh(self.analysis, self.preset)
            self.fill_table()
            self.bpm_var.set(keep)

    # --------------------------------------------------------------- analysis
    def run_analysis(self):
        if not self.files:
            messagebox.showinfo("StemPrep", "Add .wav files first.")
            return
        self.analyse_btn.config(state="disabled")
        self.export_btn.config(state="disabled")
        files, preset = list(self.files), self.preset

        def work():
            try:
                res = pipeline.analyse_files(files, preset, lambda i, n, f: self.q.put(("prog", i, n, f)))
                self.q.put(("done", res))
            except Exception as e:
                self.q.put(("err", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "prog":
                    _, i, n, f = m
                    self.progress.config(maximum=max(n, 1), value=i)
                    self.status.set(f"Analysing {f}  ({i}/{n})")
                elif m[0] == "done":
                    self.analysis = m[1]
                    self.on_done()
                elif m[0] == "err":
                    messagebox.showerror("StemPrep", m[1])
                    self.analyse_btn.config(state="normal")
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def on_done(self):
        a = self.analysis
        self.analyse_btn.config(state="normal")
        self.export_btn.config(state="normal")
        self.progress.config(value=self.progress["maximum"])
        if a.tempo.bpm:
            self.bpm_var.set(a.tempo.bpm)
        self.key_var.set(a.key["key"])
        self.status.set("Done. Double-click a row to change its type.")
        self.fill_table()

    def fill_pending(self):
        self.tree.delete(*self.tree.get_children())
        for i, p in enumerate(self.files):
            self.tree.insert("", "end", iid=str(i), text="", image=self._swatch(C["line"]),
                             values=(Path(p).name, "\u2014", "", "", "", ""))
        self._set_empty()

    def fill_table(self):
        a = self.analysis
        self.tree.delete(*self.tree.get_children())
        for i, t in enumerate(a.tracks):
            notes = "; ".join(t.flags + t.notes)
            tags = ("bad",) if t.error else (("low",) if t.confidence < 0.6 else ())
            self.tree.insert("", "end", iid=str(i), text="", image=self._swatch(t.color), tags=tags,
                             values=(t.file, t.category, f"{round(t.confidence * 100)}%", t.name,
                                     f"{t.fader_db:+.1f}", notes))
        self._set_empty()
        r = a.tempo
        if r.bpm:
            alt = ", ".join(f"{x:g}" for x in r.alternatives)
            self.tempo_info.set(f"Detected {r.bpm_float:g} \u2192 {r.bpm}  \u00b7  from {a.tempo_ref}\n"
                                f"Confidence {round(r.confidence * 100)}%  \u00b7  beat grid {r.offset_ms:+.0f} ms"
                                f"  \u00b7  alt {alt}")
        else:
            self.tempo_info.set("No tempo detected. Type the BPM yourself.")
        self.key_info.set(f"Confidence {round(a.key['confidence'] * 100)}%  \u00b7  runner-up {a.key['runner_up']}\n"
                          "Major/minor model; maqam music may read off.")
        self.warn_var.set("\u26a0  " + "   \u26a0  ".join(a.tempo_notes) if a.tempo_notes else "")

    # ------------------------------------------------------ editing categories
    def _menu(self, event):
        if not self.analysis:
            return
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)
        m = tk.Menu(self, tearoff=0, bg=C["card2"], fg=C["text"], activebackground=C["accent"],
                    activeforeground="#FFFFFF", bd=0, relief="flat")
        cats = self.preset["categories"]
        for cat in sorted(cats, key=lambda c: cats[c]["order"]):
            m.add_command(label=cat, command=lambda c=cat, r=row: self.set_category(r, c))
        m.tk_popup(event.x_root, event.y_root)

    def set_category(self, row, cat):
        t = self.analysis.tracks[int(row)]
        t.category, t.confidence, t.source = cat, 1.0, "user"
        t.flags = [f for f in t.flags if not f.startswith("audio suggests")]
        keep = self.bpm_var.get()                       # never overwrite a BPM the user may have typed
        pipeline.refresh(self.analysis, self.preset)
        self.fill_table()
        self.bpm_var.set(keep)

    # ----------------------------------------------------------------- export
    def export(self):
        beats = {"2 beats": 2, "1 bar": 4, "2 bars": 8}[self.res_var.get()]
        self.export_btn.config(state="disabled")
        self.status.set("Writing session...")
        self.update_idletasks()
        try:
            r = exporter.export_session(
                self.session_var.get(), self.analysis, self.bpm_var.get(), self.key_var.get(),
                self.out_var.get(), self.copy_var.get(), self.chord_var.get(), beats,
                lambda i, n, f: (self.status.set(f"Copying {f}  ({i + 1}/{n})"), self.update_idletasks()))
        except Exception as e:
            messagebox.showerror("StemPrep", str(e))
            return
        finally:
            self.export_btn.config(state="normal")
        if r["key"] != self.key_var.get():
            self.key_var.set(r["key"])
        names = " ".join(chordmod.name(c) for c in r["chords"][:16])
        extra = ("\n\nChords: " + names + (" ..." if len(r["chords"]) > 16 else "")) if r["chords"] else ""
        notes = ("\n\n" + "\n".join(r["notes"])) if r["notes"] else ""
        self.last_song = r["song"]
        self.open_btn.config(state="normal")
        self.status.set(f"Exported: {r['song']}")
        if messagebox.askyesno("StemPrep", f"Session created:\n{r['song']}" + extra + notes +
                               "\n\nOpen it in Studio Pro now?"):
            self.open_song()


def main():
    App().mainloop()
