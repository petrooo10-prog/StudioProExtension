"""Presets: category -> colour / order / fader target + naming rules. Stored as JSON."""
import json
import re
from pathlib import Path

from .paths import presets_dir

_C = lambda color, order, fader, bal: {"color": color, "order": order, "fader_target_db": fader,
                                      "balance_db": bal}

DEFAULT_PRESET = {
    "name": "Default",
    "version": 1,
    "naming": {"separator": " ", "number_single": False, "start": 1},
    "levels": {"mode": "balance", "mix_lufs": -20.0, "backing_vocal_db": -6.0, "peak_ceiling_db": -3.0,
               "min_db": -12.0, "max_db": -6.0, "max_fader_db": 6.0},
    "tempo": {"offset_tolerance_ms": 30, "bpm_min": 60, "bpm_max": 180,
              "reference_priority": ["Kick", "Drums", "Drum Loop", "Perc Loop", "Percussion",
                                     "Snare", "HiHat", "Overheads", "Toms", "Clap"]},
    "categories": {
        "Kick": _C("#8C8C8C", 10, -7, -4), "Snare": _C("#8C8C8C", 11, -8, -6), "Clap": _C("#8C8C8C", 12, -9, -9),
        "HiHat": _C("#8C8C8C", 13, -12, -12), "Toms": _C("#8C8C8C", 14, -10, -9),
        "Overheads": _C("#8C8C8C", 15, -11, -10), "Drums": _C("#8C8C8C", 16, -8, -5),
        "Drum Loop": _C("#8C8C8C", 17, -8, -6), "Percussion": _C("#8C8C8C", 20, -11, -11),
        "Perc Loop": _C("#8C8C8C", 21, -11, -11),
        "Bass": _C("#E53935", 30, -7, -5),
        "Guitar": _C("#FB8C00", 40, -10, -9), "Keys": _C("#8E24AA", 41, -10, -9),
        "Synth": _C("#5E35B1", 42, -10, -10), "Pad": _C("#00897B", 43, -12, -15),
        "Strings": _C("#43A047", 44, -11, -13), "Brass": _C("#FDD835", 45, -11, -11),
        "Oud": _C("#8D6E63", 46, -10, -9), "Qanun": _C("#A1887F", 47, -10, -10), "Ney": _C("#26A69A", 48, -10, -11),
        "Vocal": _C("#4FC3F7", 50, -6, 0),
        "FX": _C("#EC407A", 60, -12, -16),
        "Other": _C("#CFD8DC", 99, -10, -11),
    },
}


def natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


def preset_path(name):
    return presets_dir() / f"{name}.json"


def ensure_default():
    p = preset_path("Default")
    if not p.exists():
        p.write_text(json.dumps(DEFAULT_PRESET, indent=2, ensure_ascii=False), encoding="utf-8")


def list_presets():
    ensure_default()
    return sorted(p.stem for p in presets_dir().glob("*.json"))


def load_preset(name="Default"):
    ensure_default()
    try:
        data = json.loads(preset_path(name).read_text(encoding="utf-8"))
    except Exception:
        return json.loads(json.dumps(DEFAULT_PRESET))
    merged = json.loads(json.dumps(DEFAULT_PRESET))      # fill any missing keys
    for k, v in data.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k].update(v)
        else:
            merged[k] = v
    for cat, info in merged["categories"].items():          # presets saved by older versions
        for fld, val in DEFAULT_PRESET["categories"].get(cat, DEFAULT_PRESET["categories"]["Other"]).items():
            info.setdefault(fld, val)
    return merged


def save_preset(preset, name=None):
    name = name or preset.get("name", "Default")
    preset["name"] = name
    preset_path(name).write_text(json.dumps(preset, indent=2, ensure_ascii=False), encoding="utf-8")


def category_info(preset, category):
    cats = preset["categories"]
    return cats.get(category) or cats.get("Other") or DEFAULT_PRESET["categories"]["Other"]


def assign_names(tracks, preset):
    """Number tracks of the same category in natural filename order: Vocal 1, Vocal 2 ..."""
    nm = preset["naming"]
    groups = {}
    for t in tracks:
        groups.setdefault(t.category, []).append(t)
    for cat, items in groups.items():
        items.sort(key=lambda t: natural_key(t.file))
        for i, t in enumerate(items, start=nm.get("start", 1)):
            multi = len(items) > 1 or nm.get("number_single", False)
            t.name = f"{cat}{nm['separator']}{i}" if multi else cat
