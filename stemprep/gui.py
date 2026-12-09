"""Tkinter GUI (English labels: Tk's Arabic/RTL rendering on Windows is unreliable)."""
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from tkinter import font as tkfont

from . import exporter, i18n, paths, pipeline, presets
from .classify import RHYTHM

try:                                   # optional drag & drop: pip install tkinterdnd2
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _Base = TkinterDnD.Tk
    HAVE_DND = True
except Exception:
    _Base, HAVE_DND = tk.Tk, False


def _fg_for(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 140 else "#FFFFFF"


class App(_Base):
    def __init__(self):
        super().__init__()
        self.lang = i18n.get_lang()
        self.tr = i18n.make_tr(self.lang)
        try:
            tkfont.nametofont("TkDefaultFont").configure(family="Segoe UI", size=10)
        except Exception:
            pass
        self.geometry("1100x640")
        self.files = []
        self.analysis = None
        self.preset = presets.load_preset("Default")
        self.q = queue.Queue()
        self._build()
        self.title(self.tr("title"))
        self.after(100, self._poll)

    # ---------------- layout ----------------
    def _build(self):
        tr = self.tr
        top = ttk.Frame(self, padding=6)
        top.pack(fill="x")
        ttk.Button(top, text=tr("add_files"), command=self.add_files).pack(side="left")
        ttk.Button(top, text=tr("add_folder"), command=self.add_folder).pack(side="left", padx=4)
        ttk.Button(top, text=tr("clear"), command=self.clear).pack(side="left")
        ttk.Label(top, text="   " + tr("preset")).pack(side="left")
        self.preset_var = tk.StringVar(value="Default")
        cb = ttk.Combobox(top, textvariable=self.preset_var, values=presets.list_presets(),
                          state="readonly", width=18)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.change_preset())
        ttk.Button(top, text=tr("presets_folder"), command=self.open_presets).pack(side="left", padx=4)
        ttk.Button(top, text=tr("lang_button"), command=self.toggle_lang).pack(side="right")

        meta = ttk.Frame(self, padding=(6, 0))
        meta.pack(fill="x")
        ttk.Label(meta, text=tr("session_name")).grid(row=0, column=0, sticky="w")
        self.session_var = tk.StringVar(value="New Session")
        ttk.Entry(meta, textvariable=self.session_var, width=28).grid(row=0, column=1, padx=4)
        ttk.Label(meta, text=tr("songs_folder")).grid(row=0, column=2, sticky="w", padx=(12, 0))
        self.out_var = tk.StringVar(value=str(paths.default_songs_folder()))
        ttk.Entry(meta, textvariable=self.out_var, width=52).grid(row=0, column=3, padx=4)
        ttk.Button(meta, text="...", width=3, command=self.pick_out).grid(row=0, column=4)
        self.copy_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(meta, text=tr("copy_media"), variable=self.copy_var).grid(
            row=0, column=5, padx=10)

        cols = ("n", "file", "type", "conf", "name", "fader", "notes")
        heads = tuple(tr(k) for k in ("c_n", "c_file", "c_type", "c_conf", "c_name", "c_fader", "c_notes"))
        widths = (30, 260, 110, 50, 120, 70, 420)
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=16)
        for c, h, w in zip(cols, heads, widths):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=w, anchor="w" if c in ("file", "notes", "name", "type") else "center")
        self.tree.pack(fill="both", expand=True, padx=6, pady=6)
        self.tree.bind("<Double-1>", self.on_double)
        self.tree.bind("<Button-3>", self.on_right)
        if HAVE_DND:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self.on_drop)

        sess = ttk.LabelFrame(self, text=tr("box"), padding=6)
        sess.pack(fill="x", padx=6)
        ttk.Label(sess, text=tr("bpm")).grid(row=0, column=0)
        self.bpm_var = tk.IntVar(value=120)
        ttk.Spinbox(sess, from_=40, to=250, textvariable=self.bpm_var, width=6).grid(row=0, column=1, padx=4)
        self.tempo_info = tk.StringVar(value="")
        ttk.Label(sess, textvariable=self.tempo_info, foreground="#555").grid(row=0, column=2, sticky="w", padx=8)
        ttk.Label(sess, text=tr("key")).grid(row=1, column=0)
        self.key_var = tk.StringVar()
        ttk.Entry(sess, textvariable=self.key_var, width=12).grid(row=1, column=1, padx=4, pady=3)
        self.key_info = tk.StringVar(value="")
        ttk.Label(sess, textvariable=self.key_info, foreground="#555").grid(row=1, column=2, sticky="w", padx=8)
        self.warn_var = tk.StringVar(value="")
        ttk.Label(sess, textvariable=self.warn_var, foreground="#B26A00", wraplength=1000).grid(
            row=2, column=0, columnspan=3, sticky="w")

        bot = ttk.Frame(self, padding=6)
        bot.pack(fill="x")
        self.analyse_btn = ttk.Button(bot, text=tr("analyse"), command=self.run_analysis)
        self.analyse_btn.pack(side="left")
        self.export_btn = ttk.Button(bot, text=tr("export"), command=self.export, state="disabled")
        self.export_btn.pack(side="left", padx=6)
        self.progress = ttk.Progressbar(bot, length=260)
        self.progress.pack(side="left", padx=10)
        self.status = tk.StringVar(value=tr("status_start") + ("" if HAVE_DND else tr("dnd_hint")))
        ttk.Label(bot, textvariable=self.status).pack(side="left")

    def toggle_lang(self):
        """Switch EN <-> AR, rebuilding the window but keeping all state."""
        keep = dict(session=self.session_var.get(), out=self.out_var.get(), copy=self.copy_var.get(),
                    bpm=self.bpm_var.get(), key=self.key_var.get(), preset=self.preset_var.get())
        self.lang = "ar" if self.lang == "en" else "en"
        i18n.set_lang(self.lang)
        self.tr = i18n.make_tr(self.lang)
        for w in self.winfo_children():
            w.destroy()
        self._build()
        self.title(self.tr("title"))
        self.session_var.set(keep["session"]); self.out_var.set(keep["out"]); self.copy_var.set(keep["copy"])
        self.bpm_var.set(keep["bpm"]); self.key_var.set(keep["key"]); self.preset_var.set(keep["preset"])
        if self.analysis:
            self.fill_table()
            self.export_btn.config(state="normal")
            self.status.set(self.tr("done"))
        elif self.files:
            self.status.set(self.tr("loaded", n=len(self.files)))

    # ---------------- file handling ----------------
    def _add(self, items):
        have = set(self.files)
        for p in items:
            p = str(p)
            if p.lower().endswith(".wav") and p not in have:
                self.files.append(p)
                have.add(p)
        self.files.sort(key=lambda p: presets.natural_key(Path(p).name))
        self.status.set(self.tr("loaded", n=len(self.files)))

    def add_files(self):
        self._add(filedialog.askopenfilenames(filetypes=[("WAV", "*.wav")]))

    def add_folder(self):
        d = filedialog.askdirectory()
        if d:
            self._add(Path(d).glob("*.wav"))

    def on_drop(self, event):
        items = self.tk.splitlist(event.data)
        out = []
        for i in items:
            p = Path(i)
            out.extend(p.glob("*.wav") if p.is_dir() else [p])
        self._add(out)

    def clear(self):
        self.files, self.analysis = [], None
        self.tree.delete(*self.tree.get_children())
        self.export_btn.config(state="disabled")
        self.status.set(self.tr("cleared"))

    def pick_out(self):
        d = filedialog.askdirectory(initialdir=self.out_var.get())
        if d:
            self.out_var.set(d)
            s = paths.load_settings()
            s["songs_folder"] = d
            paths.save_settings(s)

    def open_presets(self):
        import os
        os.startfile(str(paths.presets_dir()))        # Windows only (target platform)

    def change_preset(self):
        self.preset = presets.load_preset(self.preset_var.get())
        if self.analysis:
            pipeline.refresh(self.analysis, self.preset)
            self.fill_table()

    # ---------------- analysis ----------------
    def run_analysis(self):
        if not self.files:
            messagebox.showinfo("StemPrep", self.tr("add_first"))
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
                    self.status.set(self.tr("analysing", f=f, i=i, n=n))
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
        if a.tempo.bpm:
            self.bpm_var.set(a.tempo.bpm)
        self.key_var.set(a.key["key"])
        self.status.set(self.tr("done"))
        self.fill_table()

    def fill_table(self):
        a = self.analysis
        self.tree.delete(*self.tree.get_children())
        for i, t in enumerate(a.tracks, 1):
            tag = f"c{i}"
            self.tree.tag_configure(tag, background=t.color, foreground=_fg_for(t.color))
            notes = "; ".join(t.flags + t.notes)
            self.tree.insert("", "end", iid=str(i - 1), tags=(tag,),
                             values=(i, t.file, t.category, f"{t.confidence:.2f}", t.name,
                                     f"{t.fader_db:+.1f}", notes))
        r = a.tempo
        if r.bpm:
            self.tempo_info.set(self.tr("tempo_info", bf=r.bpm_float, b=r.bpm, ref=a.tempo_ref,
                                        conf=r.confidence, off=r.offset_ms,
                                        alt=", ".join(map(str, r.alternatives))))
        else:
            self.tempo_info.set(self.tr("tempo_none"))
        self.key_info.set(self.tr("key_info", conf=a.key["confidence"], alt=a.key["runner_up"]))
        self.warn_var.set("  |  ".join(a.tempo_notes))

    # ---------------- editing categories ----------------
    def on_double(self, event):
        self._menu(event)

    def on_right(self, event):
        self._menu(event)

    def _menu(self, event):
        if not self.analysis:
            return
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)
        m = tk.Menu(self, tearoff=0)
        for cat in sorted(self.preset["categories"], key=lambda c: self.preset["categories"][c]["order"]):
            m.add_command(label=cat, command=lambda c=cat, r=row: self.set_category(r, c))
        m.tk_popup(event.x_root, event.y_root)

    def set_category(self, row, cat):
        t = self.analysis.tracks[int(row)]
        t.category, t.confidence, t.source = cat, 1.0, "user"
        t.flags = [f for f in t.flags if not f.startswith("audio suggests")]
        keep_bpm = self.bpm_var.get()
        pipeline.refresh(self.analysis, self.preset)
        self.fill_table()
        self.bpm_var.set(keep_bpm)       # never overwrite a BPM the user may have typed

    # ---------------- export ----------------
    def export(self):
        try:
            folder = exporter.export_session(
                self.session_var.get(), self.analysis, self.bpm_var.get(), self.key_var.get(),
                self.out_var.get(), self.copy_var.get(),
                lambda i, n, f: (self.status.set(self.tr("copying", f=f, i=i + 1, n=n)), self.update_idletasks()))
        except Exception as e:
            messagebox.showerror("StemPrep", str(e))
            return
        self.status.set(self.tr("exported", folder=folder))
        messagebox.showinfo("StemPrep", self.tr("export_msg", folder=folder))


def main():
    App().mainloop()
