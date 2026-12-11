"""Export: creates <Songs>/<name>/<name>.song (+ Media/ copies) ready to open in Studio Pro 8,
plus a small JSON plan next to it (useful for debugging / other tools)."""
import json
import re
import shutil
from pathlib import Path

from . import chords as chordmod
from . import songfile
from .paths import default_songs_folder

PLAN_NAME = "_stemprep_plan.json"


def safe_name(s):
    return re.sub(r'[<>:"/\\|?*]+', "_", s).strip(" .") or "Session"


def build_plan(session_name, analysis, bpm, key, chords=(), time_signature="4/4", media_dir="Media"):
    return {
        "generator": "StemPrep",
        "session": session_name,
        "tempo_bpm": int(bpm),
        "time_signature": time_signature,
        "key": key,
        "timestretch": False,
        "start_position_seconds": 0.0,
        "chords": [dict(c, name=chordmod.name(c)) for c in chords],
        "tracks": [
            {"name": t.name, "category": t.category, "color": t.color, "file": t.file,
             "source_path": t.path, "media_path": f"{media_dir}/{t.file}", "fader_db": t.fader_db,
             "clip_gain_db_suggested": t.clip_gain_db, "confidence": t.confidence}
            for t in analysis.tracks if not t.error
        ],
    }


def export_session(session_name, analysis, bpm, key, songs_folder=None, copy_media=True,
                   detect_chords=True, chord_beats=4, progress=None, key_locked=False):
    """Returns dict(folder, song, chords, key, notes)."""
    root = Path(songs_folder) if songs_folder else default_songs_folder()
    name = safe_name(session_name)
    folder, n = root / name, 2
    while (folder / f"{name}.song").exists():
        folder = root / f"{name} ({n})"
        n += 1
    name = folder.name
    media = folder / "Media"
    media.mkdir(parents=True, exist_ok=True)
    good = [t for t in analysis.tracks if not t.error]
    notes = []

    events = []
    if detect_chords:
        try:
            kw = 0.2 if key_locked else 0.05          # a key the user typed is trusted much more
            tune = (analysis.key or {}).get("tuning_cents")
            events = chordmod.detect(good, int(bpm), key, chord_beats, key_weight=kw, tuning_cents=tune)
            refined = ({"key": key} if key_locked else chordmod.refine_key(
                {"key": key, "confidence": 1.0, "runner_up": (analysis.key or {}).get("runner_up", "")}, events))
            if refined.get("refined"):
                notes.append(f"key changed {key} -> {refined['key']} (chord progression decides)")
                key = refined["key"]
                events = chordmod.detect(good, int(bpm), key, chord_beats, key_weight=kw, tuning_cents=tune)
        except Exception as e:                      # never block the export because of chords
            notes.append(f"chord detection skipped: {e}")
            events = []

    stracks = []
    for i, t in enumerate(good):
        if progress:
            progress(i, len(good), t.file)
        if copy_media:
            dst = media / t.file
            if not dst.exists():
                shutil.copy2(t.path, dst)
            mp = dst
        else:
            mp = Path(t.path)
        stracks.append(songfile.SongTrack(
            t.name, t.file, mp, t.frames, t.sr, t.channels, t.bits, t.is_float,
            t.peak_lin, t.color, t.fader_db))
    song_path = folder / f"{name}.song"
    files = songfile.build_files(name, stracks, bpm, key, events, str(song_path))
    songfile.write_song(song_path, files)
    (folder / PLAN_NAME).write_text(json.dumps(build_plan(name, analysis, bpm, key, events),
                                               indent=2, ensure_ascii=False), encoding="utf-8")
    return dict(folder=folder, song=song_path, chords=events, key=key, notes=notes)
