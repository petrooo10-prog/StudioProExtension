"""Run:  python tests/test_core.py   (no pytest needed)"""
import copy
import json
import os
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
    "Drums.wav": "Drums", "bassoon.wav": "Brass", "Kamanga 2.wav": "Strings", "Qanoon.wav": "Qanun", "Violins.wav": "Strings", "Submix.wav": None, "track_03.wav": None,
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

    # ---- export (.song)
    r = exporter.export_session("Test: Song?", res, 93, "A minor", d / "Songs", True, False)
    folder = r["folder"]
    plan = json.loads((folder / exporter.PLAN_NAME).read_text(encoding="utf-8"))
    check(plan["tempo_bpm"] == 93 and plan["timestretch"] is False and len(plan["tracks"]) == 3, "plan content")
    check((folder / "Media" / "Kick.wav").exists(), "media copied")
    check(folder.name == "Test_ Song_" and r["song"].exists(), "safe folder name + .song written")


# ---- chords + key refinement on a known progression
from stemprep import chords as chordmod, songfile
import xml.parsers.expat, zipfile, re
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    A, F, C, G = 220.0, 174.61, 261.63, 196.0
    prog = [(A, "min"), (F, "maj"), (C, "maj"), (G, "maj")] * 2
    write_wav(d / "Keys.wav", chord_stem(93, prog))
    write_wav(d / "Bass.wav", chord_stem(93, [(r / 2, q) for r, q in prog], bass=True, amp=0.5))
    write_wav(d / "Kick.wav", kick(93, len(prog) * 4 * 60 / 93, pattern=(1, 1, 1, 1)))
    res = pipeline.analyse_files(sorted(d.glob("*.wav")), preset)
    ev = chordmod.detect(res.tracks, res.tempo.bpm, res.key["key"], 4)
    got = [chordmod.name(e) for e in ev]
    check(got == ["Am", "F", "C", "G"] * 2, f"chords: {got}")
    check([e["start"] for e in ev] == [0, 4, 8, 12, 16, 20, 24, 28], "chord starts in beats")
    check(chordmod.refine_key({"key": "C major", "runner_up": "A minor"}, ev)["key"] == "A minor", "key refinement")

    out = exporter.export_session("Prog", res, 93, res.key["key"], d / "Songs", True, True, 4)
    check(out["key"] == "A minor", f"final key {out['key']}")
    z = zipfile.ZipFile(out["song"])
    check(z.testzip() is None, "zip integrity")
    for n in z.namelist():
        if n.endswith(".xml"):
            xml.parsers.expat.ParserCreate().Parse(z.read(n).replace(b"\xef\xbb\xbf", b"", 1), True)   # well-formed (Studio One uses an undeclared x: prefix)
    sx = z.read("Song/song.xml").decode("utf-8-sig")
    mx = z.read("Devices/audiomixer.xml").decode("utf-8-sig")
    mc = z.read("Devices/mixerconsole.xml").decode("utf-8-sig")
    check('tempo="0.6451612903225806' in sx and "0.212820512820512" in sx, "tempo values (60/BPM, (BPM-10)/390)")
    check('tempoFollow="0"' in sx and 'tempoFollow="2"' not in sx, "time-stretch off")
    check(sx.count("<ChordEvent") == 8 and 'root="3" intervals="1 0 0 3' in sx, "chord events (Am root=3)")
    check('<Attributes root="3" scale="minor"' in sx, "key signature")
    ids = re.findall(r'<UID x:id="channelID" uid="(\{[^}]+\})"/>', sx)[1:]      # [0] = chord track
    check(len(ids) == 3, "3 track channels")
    for g in ids:
        check(g in mx and g.strip("{}").replace("-", "") in mc, "channel referenced in mixer + console")
    tid = re.findall(r'trackID="(\{[^}]+\})"', sx) + re.findall(r'clipID="(\{[^}]+\})"', sx) + ids
    check(len(tid) == 9 and len(set(tid)) == 9, "9 distinct track/clip/channel ids")
    names = [n for n in z.namelist() if n.startswith("Envelopes/") and n.endswith("Volume.envelopex")]
    check(len(names) == 3, "envelope files")

# ---- songfile helpers (values verified against real Studio One sessions)
check(songfile.argb("#FF2A2A") == "FF2A2AFF" and songfile.argb("#2A5EFF") == "FFFF5E2A", "BGR colour order")
center = songfile.key_center((9, "minor"))
check([songfile.fifths(pc, center) for pc in (9, 5, 0, 7)] == [3, -1, 0, 1], "fifths: A,F,C,G = 3,-1,0,1")
check(abs(10 ** (-6 / 20) - 0.50118723362727) < 1e-12 and abs((93 - 10) / 390 - 0.2128205128205128) < 1e-15, "formulas")

# ---- waveform + first-sound detection
from stemprep import waveform, player as playermod
import time, types, wave as wavemod
sil = np.zeros(SR * 3, dtype=np.float32)
sig = np.concatenate([sil, tone([220], dur=2, amp=0.5).astype(np.float32)])
env = waveform.envelope(sig)
check(env.shape == (1600, 2) and (env[:, 0] <= env[:, 1]).all() and 0.45 < env[:, 1].max() <= 0.51, "envelope")
check(abs(waveform.first_sound(sig, SR) - 3.0) < 0.03, "first sound after 3 s of silence")
check(waveform.first_sound(np.zeros(SR), SR) == 0.0, "silent file -> 0")
check(waveform.first_sound(tone([220], dur=1), SR) == 0.0, "sound from the start -> 0")
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    write_wav(d / "Late Keys.wav", sig)
    t = pipeline.analyse_track(d / "Late Keys.wav")
    check(abs(t.first_sound_s - 3.0) < 0.05 and t.wave_env.shape[1] == 2, "analysis stores waveform + first sound")

    # player with a fake winsound (the real one only exists on Windows)
    calls = []
    fake = types.SimpleNamespace(SND_FILENAME=1, SND_ASYNC=2, SND_PURGE=4,
                                 PlaySound=lambda snd, flags: calls.append((snd, flags)))
    playermod.winsound, playermod.Player.available = fake, True
    x = tone([330], dur=4, sr=48000, amp=0.1)
    write_wav(d / "t48.wav", x, sr=48000)
    pl = playermod.Player()
    pl.prepare(str(d / "t48.wav"))
    check(pl.is_ready(str(d / "t48.wav")), "player cache")
    check(pl.play(str(d / "t48.wav"), 1.0, True), "play from 1.0 s")
    snd = calls[-1][0]
    with wavemod.open(snd) as w:
        dur = w.getnframes() / w.getframerate()
        pcm = np.frombuffer(w.readframes(w.getnframes()), "<i2")
        check(w.getframerate() == 44100 and w.getnchannels() == 1, "preview is mono <= 44.1 kHz")
    check(abs(dur - 3.0) < 0.02, f"seek: 3 s left, got {dur}")
    check(abs(np.abs(pcm).max() - 0.89 * 32767) < 400, "normalised preview")
    time.sleep(0.15)
    check(0.1 < pl.position() - 1.0 < 0.4 and pl.playing, "position advances")
    pos = pl.stop()
    check(not pl.playing and 1.1 < pos < 1.5 and not os.path.exists(snd), "stop returns position, removes temp file")
    check(calls[-1][1] == 4, "PURGE on stop")
    check(pl.play(str(d / "t48.wav"), 99.0, True) is False, "seek past the end plays nothing")
    pl.close()
    playermod.winsound = None

# ---- audio-only classification (file names carry no hints) -- real-world regression
from stemprep import learned
import tempfile as _tf
learned.set_store(learned.Store(Path(_tf.mkdtemp()) / "learned.json"))       # isolated, empty
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    for n, y in [("track_01", kick(93, 40, pattern=(1, 1, 1, 1))), ("track_02", hats(93, 40)),
                 ("track_03", bassline(93, 40)), ("track_04", strings()), ("track_05", vox()),
                 ("track_06", plucked()), ("track_07", tone([220, 261.63, 329.63], dur=40, amp=.4))]:
        write_wav(d / f"{n}.wav", y)
    res = pipeline.analyse_files(sorted(d.glob("*.wav")), preset)
    cat = {t.file: t.category for t in res.tracks}
    check(cat["track_01.wav"] == "Kick", f"kick not read as bass/drums: {cat['track_01.wav']}")
    check(cat["track_03.wav"] == "Bass", f"bass: {cat['track_03.wav']}")
    check(cat["track_02.wav"] in ("HiHat", "Percussion", "Overheads"), "hats are rhythmic")
    for f in ("track_04.wav", "track_05.wav", "track_06.wav", "track_07.wav"):
        check(cat[f] not in classify.RHYTHM and cat[f] != "Bass", f"{f} (melodic) must not be drums/percussion/bass: {cat[f]}")
    check(cat["track_05.wav"] == "Vocal", "voice-like phrasing -> Vocal")

    # ---- learning from corrections
    st = learned.get_store()
    feats = {t.file: t.feats for t in res.tracks}
    st.learn("Sara 1.wav", "Vocal", feats["track_05.wav"], save=False)
    c = classify.classify_track("Sara 2.wav", None, st)
    check(c.category == "Vocal" and c.source == "learned", "taught file-name word is remembered")
    st.learn("Kamanga solo.wav", "Strings", feats["track_04.wav"], save=False)
    c = classify.classify_track("xyz_12.wav", feats["track_04.wav"], st)
    check(c.category == "Strings" and c.source in ("knn", "audio"), "look-alike audio -> taught category")
    st.learn("ABC.wav", "Qanun", feats["track_06.wav"], save=False)
    c = classify.classify_track("unknown_99.wav", feats["track_06.wav"], st)
    check(c.category == "Qanun", f"plucked stem taught as Qanun: {c.category}")
    st.path = Path(_tf.mkdtemp()) / "l.json"
    st.save()
    check(learned.Store(st.path).predict_tokens("Sara 9")[0] == "Vocal", "learned data persists to disk")

# ---- chords/key from the WHOLE mix, even when labels are wrong, and with detuned instruments
for cents in (0, 40):
    k = 2 ** (cents / 1200)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        A, F, C, G = 220.0 * k, 174.61 * k, 261.63 * k, 196.0 * k
        prog = [(A, "min"), (F, "maj"), (C, "maj"), (G, "maj")] * 3
        write_wav(d / "Perc 1.wav", chord_stem(93, prog))                       # harmonic stem with a WRONG name
        write_wav(d / "Drums.wav", kick(93, len(prog) * 4 * 60 / 93, pattern=(1, 1, 1, 1)))
        write_wav(d / "Kick 2.wav", chord_stem(93, [(r / 2, q) for r, q in prog], bass=True, amp=0.5))  # root notes named Kick
        write_wav(d / "Noise Loop.wav", hats(93, len(prog) * 4 * 60 / 93))
        res = pipeline.analyse_files(sorted(d.glob("*.wav")), preset)
        ev = chordmod.detect(res.tracks, res.tempo.bpm, "A minor", 4, key_weight=0.2, tuning_cents=res.key.get("tuning_cents"))
        got = [chordmod.name(e) for e in ev]
        check(got == ["Am", "F", "C", "G"] * 3, f"chords with mislabelled stems, detune {cents}c: {got}")
        if cents:
            check(abs(res.key["tuning_cents"] - cents) <= 20, f"tuning estimate {res.key['tuning_cents']} for +{cents}c")

# ---- loudness (BS.1770-style) + loudness-based rough-mix balance
from stemprep import loudness, balance
t_ = np.arange(48000 * 10) / 48000
s1k = (0.1 * np.sin(2 * np.pi * 1000 * t_)).astype(np.float32)
check(-24.3 < loudness.measure(s1k[:, None], 48000) < -22.7, "mono 1 kHz @ -20 dBFS ~ -23.7 LUFS")
check(abs(loudness.measure(np.stack([s1k, s1k], 1), 48000) - loudness.measure(s1k[:, None], 48000) - 3.0) < 0.2, "stereo = +3 LU")
half = s1k.copy(); half[:48000 * 5] = 0
check(abs(loudness.measure(half[:, None], 48000) - loudness.measure(s1k[:, None], 48000)) < 0.4, "gate ignores silent half")
check(loudness.measure(np.zeros((48000, 1), np.float32), 48000) < -90, "silence")

learned.set_store(learned.Store(Path(_tf.mkdtemp()) / "learned.json"))
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    write_wav(d / "Kick.wav", kick(93, 40, pattern=(1, 1, 1, 1)))
    write_wav(d / "Bass.wav", bassline(93, 40) * 1.2)
    write_wav(d / "Lead Vocal.wav", vox() * 0.5)
    write_wav(d / "Backing Vocal.wav", vox() * 0.45)
    write_wav(d / "Strings.wav", strings() * 2.2)                      # sustained and LOUD (the reported problem)
    write_wav(d / "Pad.wav", tone([220, 261.63, 329.63], dur=40, amp=.95))
    write_wav(d / "Guitar.wav", plucked() * 1.5)
    res = pipeline.analyse_files(sorted(d.glob("*.wav")), preset)
    post = {t.file: t.lufs + t.fader_db for t in res.tracks}
    cat = {t.file: t.category for t in res.tracks}
    lead = post["Lead Vocal.wav"]
    check(lead - post["Pad.wav"] > 10 and lead - post["Strings.wav"] > 9, "pads/strings sit well below the vocal")
    check(2.0 < lead - post["Kick.wav"] < 6.5 and 3.0 < lead - post["Bass.wav"] < 7.5, "kick/bass strong, just under the vocal")
    check(4.5 < lead - post["Backing Vocal.wav"] < 7.5, "backing vocal ~6 dB below the lead")
    check(post["Guitar.wav"] < lead - 5, "guitar behind the vocal")
    check(abs(balance.mix_lufs_estimate(res.tracks) - preset["levels"]["mix_lufs"]) < 1.0, "mix lands on the target loudness")
    check(all(t.fader_db <= preset["levels"]["max_fader_db"] + 1e-6 for t in res.tracks), "faders within range")
    check(all(t.peak_db + t.fader_db <= preset["levels"]["peak_ceiling_db"] + 0.2 for t in res.tracks if t.fader_db < 6), "no stem clips after its fader")
    # legacy peak mode still available
    import copy
    leg = copy.deepcopy(preset); leg["levels"]["mode"] = "peak"
    pipeline.apply_preset(res.tracks, leg)
    check(all(-12.3 <= t.peak_db + t.fader_db <= -5.7 or t.clip_gain_db for t in res.tracks), "legacy peak mode")

# ---- presets written by an older version (no balance_db) still load
old = copy.deepcopy(preset)
for c_ in old["categories"].values():
    c_.pop("balance_db")
old["levels"].pop("mix_lufs")
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    (d / "Old.json").write_text(json.dumps(old), encoding="utf-8")
    orig = presets.preset_path
    presets.preset_path = lambda n: d / f"{n}.json"
    try:
        lp = presets.load_preset("Old")
    finally:
        presets.preset_path = orig
    check(lp["categories"]["Vocal"]["balance_db"] == 0 and lp["levels"]["mix_lufs"] == -20.0, "old preset gets new defaults")

print(f"All {passed} checks passed.")
