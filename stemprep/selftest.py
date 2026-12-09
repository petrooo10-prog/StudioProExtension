"""Self-test for a freshly built / freshly copied exe.

StemPrep.exe --selftest            -> shows a dialog with the result
StemPrep.exe --selftest out.txt    -> writes the result to out.txt (used by CI), no dialog
"""
import sys
import tempfile
import traceback
from pathlib import Path

import numpy as np


def _click_track(sr=44100, bpm=100, secs=12):
    y = np.zeros(sr * secs, dtype=np.float32)
    for k in range(int(secs * bpm / 60)):
        s = int(k * 60 / bpm * sr)
        t = np.arange(int(0.2 * sr)) / sr
        seg = np.sin(2 * np.pi * (50 + 90 * np.exp(-t * 30)).cumsum() / sr) * np.exp(-t * 12)
        y[s:s + len(seg)] += seg[: len(y) - s]
    return 0.8 * y


def run() -> str:
    import wave
    from . import __version__, pipeline, presets
    lines = [f"StemPrep {__version__}", f"python {sys.version.split()[0]}"]
    try:
        import soundfile  # noqa: F401
        lines.append("soundfile: yes")
    except Exception:
        lines.append("soundfile: no (built-in WAV reader used)")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "Kick.wav"
        x = (_click_track() * 32767).astype("<i2")
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
            w.writeframes(x.tobytes())
        res = pipeline.analyse_files([f], presets.load_preset("Default"))
    ok = res.tempo.bpm == 100 and res.tracks[0].category == "Kick"
    lines.append(f"analysis: {res.tracks[0].category}, {res.tempo.bpm} BPM (expected Kick, 100)")
    lines.append("tkinter: " + ("yes" if _has_tk() else "NO - GUI cannot open"))
    lines.insert(0, "OK" if ok and _has_tk() else "FAILED")
    return "\n".join(lines)


def _has_tk():
    try:
        import tkinter  # noqa: F401
        return True
    except Exception:
        return False


def main(argv):
    out = argv[0] if argv else None
    try:
        text = run()
    except Exception:
        text = "FAILED\n" + traceback.format_exc()
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        try:
            import tkinter as tk
            from tkinter import messagebox
            r = tk.Tk(); r.withdraw()
            messagebox.showinfo("StemPrep self-test", text)
        except Exception:
            print(text)
    return 0 if text.startswith("OK") else 1
