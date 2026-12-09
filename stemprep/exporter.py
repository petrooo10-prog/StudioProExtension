"""Export: session folder in Studio One's Songs directory + a machine-readable plan.

The .song writer is intentionally NOT implemented yet: the .song format is undocumented and
will be derived from sample sessions. Until then the plan JSON is the single source of truth
for the Studio One side (script / generated song).
"""
import json
import re
import shutil
from pathlib import Path

from .paths import default_songs_folder

PLAN_NAME = "_stemprep_plan.json"


def safe_name(s):
    return re.sub(r'[<>:"/\\|?*]+', "_", s).strip(" .") or "Session"


def build_plan(session_name, analysis, bpm, key, time_signature="4/4", media_dir="Media"):
    return {
        "generator": "StemPrep 0.1",
        "session": session_name,
        "tempo_bpm": int(bpm),
        "time_signature": time_signature,
        "key": key,
        "timestretch": False,
        "start_position_seconds": 0.0,
        "tracks": [
            {
                "name": t.name, "category": t.category, "color": t.color,
                "file": t.file, "source_path": t.path,
                "media_path": f"{media_dir}/{t.file}",
                "fader_db": t.fader_db, "clip_gain_db_suggested": t.clip_gain_db,
                "confidence": t.confidence,
            }
            for t in analysis.tracks if not t.error
        ],
    }


def export_session(session_name, analysis, bpm, key, songs_folder=None, copy_media=True,
                   progress=None):
    root = Path(songs_folder) if songs_folder else default_songs_folder()
    folder = root / safe_name(session_name)
    media = folder / "Media"
    media.mkdir(parents=True, exist_ok=True)
    tracks = [t for t in analysis.tracks if not t.error]
    if copy_media:
        for i, t in enumerate(tracks):
            if progress:
                progress(i, len(tracks), t.file)
            dst = media / t.file
            if not dst.exists():
                shutil.copy2(t.path, dst)
    plan = build_plan(session_name, analysis, bpm, key)
    if not copy_media:
        for pt, t in zip(plan["tracks"], tracks):
            pt["media_path"] = t.path
    (folder / PLAN_NAME).write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
    return folder
