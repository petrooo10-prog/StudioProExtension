"""StemPrep GUI: dark, modern look built on ttk (no extra dependencies). English only."""
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk

import numpy as np
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from . import balance, chords as chordmod, exporter, learned, paths, pipeline, presets
from .player import Player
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
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        ww, wh = min(1180, sw - 60), min(860, sh - 110)
        self.geometry(f"{ww}x{wh}+{max(0, (sw - ww) // 2)}+{max(0, (sh - wh) // 2 - 20)}")
        self.minsize(900, 620)
        if sh <= 800:                       # small laptop screens: use the whole work area
            try:
                self.state("zoomed")
            except Exception:
                pass
        self.files, self.analysis, self.last_song = [], None, None
        self.preset = presets.load_preset("Default")
        self.q = queue.Queue()
        self._swatches = {}
        self.player = Player()
        self.cur, self.playhead, self._ph = None, 0.0, None
        self._auto_key = ""
        self._token, self._want_play, self._dragging, self._silent = 0, False, False, False
        self._style()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(40, self._tick)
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
                    rowheight=28, borderwidth=0)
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
        root = ttk.Frame(self, padding=(20, 14, 20, 12))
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
        ttk.Button(bar, text="Remember labels", command=self.remember_labels).pack(side="left", padx=(16, 0))
        ttk.Button(bar, text="Save feedback...", command=self.save_feedback).pack(side="left", padx=8)
        self.analyse_btn = ttk.Button(bar, text="Analyse", style="Accent.TButton", command=self.run_analysis)
        self.analyse_btn.pack(side="right")

        # table
        table = ttk.Frame(root, style="Card.TFrame")
        self._table = table
        cols = ("file", "type", "conf", "name", "lufs", "fader", "notes")
        heads = ("File", "Detected type", "Confidence", "Track name", "Loudness", "Fader (dB)", "Notes")
        widths = (240, 110, 85, 120, 80, 85, 380)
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

        self._build_player(root)

        # session cards
        cards = ttk.Frame(root)
        self._cards = cards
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
        self._warn = ttk.Label(root, textvariable=self.warn_var, style="Warn.TLabel", wraplength=1100,
                  justify="left")

        # footer
        foot = ttk.Frame(root)
        self._foot = foot
        self.export_btn = ttk.Button(foot, text="Export session", style="Accent.TButton",
                                     command=self.export, state="disabled")
        self.export_btn.pack(side="right")
        self.open_btn = ttk.Button(foot, text="Open in Studio Pro", command=self.open_song, state="disabled")
        self.open_btn.pack(side="right", padx=(0, 8))
        self.progress = ttk.Progressbar(foot, length=220, style="Horizontal.TProgressbar")
        self.progress.pack(side="right", padx=14)
        self.status = tk.StringVar(value="Add .wav stems to begin.")
        ttk.Label(foot, textvariable=self.status, style="Status.TLabel").pack(side="left")

        # Pack bottom-up: footer, warnings, session cards and player keep their size and are always
        # visible; the table is the only part that shrinks when the window is small.
        self._foot.pack(side="bottom", fill="x", pady=(10, 0))
        self._warn.pack(side="bottom", anchor="w", pady=(8, 0))
        self._cards.pack(side="bottom", fill="x", pady=(10, 0))
        self._player_card.pack(side="bottom", fill="x", pady=(10, 0))
        self._table.pack(fill="both", expand=True)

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
        self._reset_player()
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

    def remember_labels(self):
        """Teach the program: store every current label (use after you reviewed the table)."""
        if not self.analysis:
            messagebox.showinfo("StemPrep", "Analyse first, fix any wrong types, then press Remember labels.")
            return
        st = learned.get_store()
        n = 0
        for t in self.analysis.tracks:
            if not t.error:
                st.learn(t.file, t.category, t.feats, save=False)
                n += 1
        st.save()
        self.status.set(f"Remembered {n} labels. Similar stems / file names will be recognised next time.")

    def save_feedback(self):
        """Write numbers only (no audio): features, labels, tempo, key -> so the rules can be tuned."""
        if not self.analysis:
            messagebox.showinfo("StemPrep", "Analyse first.")
            return
        a = self.analysis
        path = filedialog.asksaveasfilename(defaultextension=".json", initialfile="stemprep_feedback.json",
                                            filetypes=[("JSON", "*.json")])
        if not path:
            return
        data = {"version": 1, "bpm": self.bpm_var.get(), "key_typed": self.key_var.get(),
                "key_detected": a.key, "tempo": {"bpm": a.tempo.bpm, "float": a.tempo.bpm_float,
                                                 "confidence": a.tempo.confidence, "ref": a.tempo_ref},
                "tracks": [{"file": t.file, "final_category": t.category, "source": t.source,
                            "confidence": t.confidence, "flags": t.flags, "duration": t.duration,
                            "first_sound_s": t.first_sound_s, "fader_db": t.fader_db, "features": t.feats}
                           for t in a.tracks]}
        Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
        self.status.set(f"Feedback saved: {path}")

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
        self._reset_player()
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
                elif m[0] == "play":
                    self._start_playback(m[1], m[2], m[3])
                elif m[0] == "playerr":
                    self._want_play = False
                    self.play_btn.config(text="\u25b6  Play")
                    messagebox.showerror("StemPrep", "Could not load the track for preview:\n" + m[1])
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
        self._auto_key = a.key["key"]
        est = balance.mix_lufs_estimate(a.tracks)
        self.status.set("Done. Click a row to preview it, double-click to change its type."
                        + (f"  Rough mix \u2248 {est} LUFS." if est is not None else ""))
        self.fill_table()
        if a.tracks and self.cur is None:
            self.tree.selection_set("0")

    def fill_pending(self):
        self.tree.delete(*self.tree.get_children())
        for i, p in enumerate(self.files):
            self.tree.insert("", "end", iid=str(i), text="", image=self._swatch(C["line"]),
                             values=(Path(p).name, "\u2014", "", "", "", "", ""))
        self._set_empty()

    def fill_table(self):
        a = self.analysis
        self.tree.delete(*self.tree.get_children())
        for i, t in enumerate(a.tracks):
            notes = "; ".join(t.flags + t.notes)
            tags = ("bad",) if t.error else (("low",) if t.confidence < 0.6 else ())
            self.tree.insert("", "end", iid=str(i), text="", image=self._swatch(t.color), tags=tags,
                             values=(t.file, t.category, f"{round(t.confidence * 100)}%", t.name,
                                     f"{t.lufs:.1f} LUFS" if t.lufs > -90 else "\u2014",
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
        tune = a.key.get("tuning_cents", 0)
        self.key_info.set(f"Whole mix  \u00b7  confidence {round(a.key['confidence'] * 100)}%  \u00b7  runner-up {a.key['runner_up']}"
                          + (f"  \u00b7  tuning {tune:+.0f} cents" if tune else "") +
                          "\nIf you type the key yourself, chords follow it. Maqam music can read off.")
        self.warn_var.set("\u26a0  " + "   \u26a0  ".join(a.tempo_notes) if a.tempo_notes else "")
        self._reselect()


    # ------------------------------------------------------------ preview player
    @staticmethod
    def _fmt(t):
        t = max(0.0, float(t))
        return f"{int(t // 60)}:{t - 60 * int(t // 60):04.1f}"

    def _build_player(self, root):
        card = self._card(root)
        self._player_card = card
        top = ttk.Frame(card, style="Card.TFrame")
        top.pack(fill="x")
        self.play_btn = ttk.Button(top, text="\u25b6  Play", style="Accent.TButton", width=9,
                                   command=self.toggle_play, state="disabled")
        self.play_btn.pack(side="left")
        ttk.Button(top, text="First sound", command=self.jump_first).pack(side="left", padx=8)
        self.norm_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Normalize preview", variable=self.norm_var).pack(side="left", padx=4)
        self.time_var = tk.StringVar(value="0:00.0 / 0:00.0")
        ttk.Label(top, textvariable=self.time_var, style="Card.TLabel").pack(side="right")
        self.player_title = tk.StringVar(
            value="Select a track to preview it." if Player.available else "Preview needs Windows.")
        ttk.Label(top, textvariable=self.player_title, style="Muted.TLabel").pack(side="left", padx=12)
        self.wave = tk.Canvas(card, height=88, bg=C["bg"], highlightthickness=0, bd=0, cursor="hand2")
        self.wave.pack(fill="x", pady=(10, 0))
        ttk.Label(card, text="Click the waveform to play from that point  \u00b7  Space play/stop  \u00b7  "
                             "\u2190 \u2192 seek 2 s  \u00b7  \u2191 \u2193 next track at the same time  \u00b7  F first sound",
                  style="Muted.TLabel").pack(anchor="w", pady=(6, 0))
        self.wave.bind("<Configure>", self.draw_wave)
        self.wave.bind("<ButtonPress-1>", self._wave_press)
        self.wave.bind("<B1-Motion>", self._wave_drag)
        self.wave.bind("<ButtonRelease-1>", self._wave_release)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        for seq, fn in (("<space>", self.toggle_play), ("<Left>", lambda: self.seek_rel(-2)),
                        ("<Right>", lambda: self.seek_rel(2)), ("<Shift-Left>", lambda: self.seek_rel(-10)),
                        ("<Shift-Right>", lambda: self.seek_rel(10)), ("<Home>", lambda: self.seek_to(0)),
                        ("<f>", self.jump_first)):
            for w in (self.tree, self.wave):
                w.bind(seq, lambda e, fn=fn: (fn(), "break")[1])

    def _reset_player(self):
        self._token += 1
        self._want_play = False
        self.player.stop()
        self.cur, self.playhead = None, 0.0
        self.play_btn.config(text="\u25b6  Play", state="disabled")
        self.player_title.set("Select a track to preview it." if Player.available else "Preview needs Windows.")
        self.time_var.set("0:00.0 / 0:00.0")
        self.draw_wave()

    def _reselect(self):
        """Keep the same track selected after the table was rebuilt."""
        if not self.analysis or self.cur is None:
            return
        for i, t in enumerate(self.analysis.tracks):
            if t is self.cur:
                self._silent = True
                self.tree.selection_set(str(i))
                self._silent = False
                return

    def on_select(self, _event=None):
        if self._silent or not self.analysis:
            return
        sel = self.tree.selection()
        if not sel or int(sel[0]) >= len(self.analysis.tracks):
            return
        self.cur = t = self.analysis.tracks[int(sel[0])]
        ok = Player.available and not t.error
        self.play_btn.config(state="normal" if ok else "disabled")
        fs = f"  \u00b7  first sound at {self._fmt(t.first_sound_s)}" if t.first_sound_s > 0.2 else ""
        self.player_title.set(f"{t.name}  \u00b7  {t.category}  \u00b7  {self._fmt(t.duration)}{fs}")
        self.playhead = min(self.playhead, t.duration)
        self.draw_wave()
        if ok and (self._want_play or self.player.playing):
            self.play_from(self.playhead)          # A/B: same position, next track

    def play_from(self, t):
        tr = self.cur
        if tr is None or tr.error or not Player.available:
            return
        self._want_play = True
        self._token += 1
        tok, path = self._token, tr.path
        self.play_btn.config(text="\u25a0  Stop")
        if self.player.is_ready(path):
            self._start_playback(tok, path, t)
            return
        self.player.stop()
        self.status.set(f"Loading {tr.file} ...")

        def work():
            try:
                self.player.prepare(path)
                self.q.put(("play", tok, path, t))
            except Exception as e:
                self.q.put(("playerr", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _start_playback(self, tok, path, t):
        if tok != self._token:                       # superseded (user switched track / stopped)
            return
        if self.player.play(path, t, self.norm_var.get()):
            self.status.set(f"Playing {self.cur.name if self.cur else ''}")
        else:
            self._want_play = False
            self.play_btn.config(text="\u25b6  Play")

    def toggle_play(self):
        if self.cur is None:
            return
        if self._want_play or self.player.playing:
            self.stop_play()
        else:
            if self.playhead >= self.cur.duration - 0.05:
                self.playhead = 0.0
            self.play_from(self.playhead)

    def stop_play(self):
        self._want_play = False
        self._token += 1
        pos = self.player.stop()
        if self.cur is not None:
            self.playhead = min(pos, self.cur.duration)
        self.play_btn.config(text="\u25b6  Play")
        self._update_playhead_ui()

    def seek_to(self, t):
        if self.cur is None:
            return
        self.playhead = max(0.0, min(float(t), self.cur.duration))
        self._update_playhead_ui()
        if self._want_play or self.player.playing:
            self.play_from(self.playhead)

    def seek_rel(self, dt):
        self.seek_to(self.playhead + dt)

    def jump_first(self):
        if self.cur is not None:
            self.seek_to(self.cur.first_sound_s if self.cur.first_sound_s > 0.2 else 0.0)

    # --- waveform drawing / mouse
    def _wave_t(self, x):
        w = max(self.wave.winfo_width(), 1)
        return max(0.0, min(self.cur.duration, x / w * self.cur.duration))

    def _wave_press(self, e):
        self.wave.focus_set()
        if self.cur is None:
            return
        self._dragging = True
        self.playhead = self._wave_t(e.x)
        self._update_playhead_ui()

    def _wave_drag(self, e):
        if self._dragging and self.cur is not None:
            self.playhead = self._wave_t(e.x)
            self._update_playhead_ui()

    def _wave_release(self, e):
        if not self._dragging or self.cur is None:
            return
        self._dragging = False
        self.playhead = self._wave_t(e.x)
        self._update_playhead_ui()
        self.play_from(self.playhead)                # click = hear it from there

    def draw_wave(self, _event=None):
        c = self.wave
        c.delete("all")
        self._ph = None
        w, h = max(c.winfo_width(), 200), int(c.cget("height"))
        t = self.cur
        if t is None or t.wave_env is None:
            c.create_text(w // 2, h // 2, fill=C["muted"], font=("Segoe UI", 10),
                          text="Analyse, then select a track to see its waveform")
            return
        env, n = t.wave_env, len(t.wave_env)
        edges = np.linspace(0, n, w + 1).astype(int)[:-1]
        mx = np.maximum.reduceat(env[:, 1], edges)
        mn = np.minimum.reduceat(env[:, 0], edges)
        scale = max(float(np.abs(env).max()), 1e-6)
        ah = h - 16
        mid, amp = ah / 2 + 2, ah / 2 - 3
        c.create_line(0, mid, w, mid, fill=C["line"])
        top = [(x, mid - float(mx[x]) / scale * amp) for x in range(w)]
        bot = [(x, mid - float(mn[x]) / scale * amp) for x in range(w - 1, -1, -1)]
        c.create_polygon([v for pt in top + bot for v in pt], fill=t.color, outline=t.color)
        dur = max(t.duration, 0.001)
        step = next((s for s in (1, 2, 5, 10, 15, 30, 60, 120, 300, 600) if s / dur * w >= 80), 1200)
        k = 0.0
        while k < dur:
            x = k / dur * w
            c.create_line(x, h - 14, x, h - 9, fill=C["muted"])
            c.create_text(x + 3, h - 6, anchor="w", fill=C["muted"], font=("Segoe UI", 8),
                          text=f"{int(k // 60)}:{int(k % 60):02d}")
            k += step
        if t.first_sound_s > 0.2:
            x = t.first_sound_s / dur * w
            c.create_line(x, 0, x, h - 14, fill=C["warn"], dash=(4, 3))
            c.create_text(x + 4, 9, anchor="w", fill=C["warn"], font=("Segoe UI", 8), text="first sound")
        self._ph = c.create_line(0, 0, 0, h - 14, fill="#FFFFFF", width=2)
        self._update_playhead_ui()

    def _update_playhead_ui(self):
        t = self.cur
        if t is None:
            return
        w, h = max(self.wave.winfo_width(), 1), int(self.wave.cget("height"))
        if self._ph is not None:
            x = self.playhead / max(t.duration, 0.001) * w
            self.wave.coords(self._ph, x, 0, x, h - 14)
        self.time_var.set(f"{self._fmt(self.playhead)} / {self._fmt(t.duration)}")

    def _tick(self):
        if self.player.playing and not self._dragging and self.cur is not None:
            self.playhead = min(self.player.position(), self.cur.duration)
            if not self.player.playing:              # reached the end of the file
                self._want_play = False
                self.play_btn.config(text="\u25b6  Play")
            self._update_playhead_ui()
        self.after(40, self._tick)

    def _close(self):
        try:
            self.player.close()
        finally:
            self.destroy()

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
        learned.get_store().learn(t.file, cat, t.feats)          # next time this kind of stem is recognised
        self.status.set(f"Learned: {t.file} \u2192 {cat}")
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
        typed = self.key_var.get().strip()
        try:
            r = exporter.export_session(
                self.session_var.get(), self.analysis, self.bpm_var.get(), typed,
                self.out_var.get(), self.copy_var.get(), self.chord_var.get(), beats,
                lambda i, n, f: (self.status.set(f"Copying {f}  ({i + 1}/{n})"), self.update_idletasks()),
                key_locked=bool(typed) and typed != self._auto_key)
        except Exception as e:
            messagebox.showerror("StemPrep", str(e))
            return
        finally:
            self.export_btn.config(state="normal")
        if r["key"] != self.key_var.get():
            self.key_var.set(r["key"])
            self._auto_key = r["key"]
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
