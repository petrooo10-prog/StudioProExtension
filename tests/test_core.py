"""Run:  python tests/test_core.py   (no pytest needed)"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
from synth import *
from stemprep import audio_io, classify, exporter, levels, pipeline, presets

passed = 0


def check(cond, msg):
    global passed
    assert cond, "FAIL: " + msg
    passed += 1


# ---- filename rules
cases = {
    "Kick In.wav": "Kick", "BD_01.wav": "Kick", "Bass Drum.wav": "Kick", "Snare Top.wav": "Snare",
    "Overheads.wav": "Overheads", "Lead Vox.wav": "Vocal", "BV 2.wav": "Vocal", "ElecGtr L.wav": "Guitar",
    "Bass DI.wav": "Bass", "Synth Bass.wav": "Bass", "Rhodes.wav": "Keys", "Strings High.wav": "Strings",
    "Oud.wav": "Oud", "عود.wav": "Oud", "Tabla.wav": "Percussion", "Sweep FX.wav": "FX",
    "Drums.wav": "Drums", "bassoon.wav": None, "Submix.wav": None, "track_03.wav": None,
}
for fn, exp in cases.items():
    got = classify.classify_filename(Path(fn).stem)[0]
    check(got == exp, f"{fn}: expected {exp}, got {got}")

check(classify.classify_track("Drums_Loop.wav", None).category == "Drum Loop", "drum loop")
check(classify.classify_track("perc loop 2.wav", None).category == "Perc Loop", "perc loop")
check(classify.classify_track("Tabla_loop.wav", None).category == "Perc Loop", "tabla loop")

# ---- naming / numbering
preset = presets.DEFAULT_PRESET
T = lambda f, c: pipeline.TrackInfo(path=f, file=f, category=c)
tr = [T("Vox 10.wav", "Vocal"), T("Vox 2.wav", "Vocal"), T("Vox 1.wav", "Vocal"), T("Bass.wav", "Bass")]
presets.assign_names(tr, preset)
names = {t.file: t.name for t in tr}
check(names["Vox 1.wav"] == "Vocal 1" and names["Vox 2.wav"] == "Vocal 2" and names["Vox 10.wav"] == "Vocal 3", "numbering")
check(names["Bass.wav"] == "Bass", "single track not numbered")

# ---- levels
r = levels.compute_fader(-1.0, -7.0)
check(r.fader_db == -6.0 and abs(r.resulting_peak_db + 7.0) < 0.1, "fader loud")
r = levels.compute_fader(-30.0, -6.0)
check(r.fader_db == 6.0 and r.clip_gain_db > 0, "fader too quiet clamps to +6 and suggests clip gain")
r = levels.compute_fader(-10.0, -20.0)          # target clamped into [-12,-6]
check(abs(r.resulting_peak_db + 12.0) < 0.15, "target clamped to range")

# ---- wav reader (16 / 24-bit)
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    x = kick(93, 5)
    for bits in (16, 24):
        write_wav(d / f"k{bits}.wav", x, bits=bits)
        data, sr = audio_io._read_wav_manual(d / f"k{bits}.wav")
        check(sr == SR and abs(np.abs(data).max() - np.abs(x).max()) < 1e-3, f"{bits}-bit read")

    # ---- full pipeline on synthetic stems
    for bpm, off in ((93, 0.0), (120, 0.0), (93, 0.2)):
        s = d / f"s{bpm}_{off}"
        s.mkdir()
        write_wav(s / "Kick.wav", kick(bpm, 30, off, pattern=(1, 1, 1, 1)))
        write_wav(s / "Bass.wav", bassline(bpm), bits=24)
        write_wav(s / "Pad.wav", tone([220, 261.63, 329.63]))
        res = pipeline.analyse_files(sorted(s.glob("*.wav")), preset)
        check(res.tempo.bpm == bpm, f"bpm {bpm} got {res.tempo.bpm}")
        check(abs(res.tempo.offset_ms - off * 1000) < 12, f"offset {off}: got {res.tempo.offset_ms}")
        check(res.tempo_ref == "Kick.wav", "kick used as tempo reference")
        check(res.key["key"] == "A minor", f"key got {res.key['key']}")
        check([t.name for t in res.tracks][:2] == ["Kick", "Bass"], "track order drums first then bass")

    # ---- export
    folder = exporter.export_session("Test: Song?", res, 93, "A minor", d / "Songs", True)
    plan = json.loads((folder / exporter.PLAN_NAME).read_text(encoding="utf-8"))
    check(plan["tempo_bpm"] == 93 and plan["timestretch"] is False and len(plan["tracks"]) == 3, "plan content")
    check((folder / "Media" / "Kick.wav").exists(), "media copied")
    check(folder.name == "Test_ Song_", "safe folder name")

print(f"All {passed} checks passed.")
