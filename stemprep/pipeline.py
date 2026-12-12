"""Analyse a set of stems -> tracks (type, name, colour, fader) + session tempo/key."""
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
import statistics

import numpy as np

from . import audio_io, balance, chords as chordmod, classify, features, key as keymod, levels, loudness, presets, tempo as tempomod, waveform
from .classify import RHYTHM


@dataclass
class TrackInfo:
    path: str
    file: str
    duration: float = 0.0
    sr: int = 0
    channels: int = 0
    peak_db: float = -200.0
    category: str = "Other"
    confidence: float = 0.0
    source: str = ""
    flags: list = field(default_factory=list)       # from analysis
    notes: list = field(default_factory=list)       # from preset application (levels etc.)
    audio_guess: str = ""
    name: str = ""
    color: str = "#CFD8DC"
    fader_db: float = 0.0
    clip_gain_db: float = 0.0
    # cached analysis (small)
    env: object = None
    env_fr: float = 0.0
    feats: object = None           # audio feature dict (features.py)
    fine_t: object = None          # fine harmonic pitch-class timeline (T x 60), for key/chords
    low_t: object = None           # same, low band only (bass notes)
    chroma_hop: float = 0.0
    peak_lin: float = 0.0
    lufs: float = -120.0           # gated loudness while the stem plays (BS.1770 style)
    wave_env: object = None        # (N x 2) min/max envelope for the waveform view
    first_sound_s: float = 0.0     # where the audio actually starts
    frames: int = 0
    bits: int = 0
    is_float: bool = False
    error: str = ""


@dataclass
class Analysis:
    tracks: list = field(default_factory=list)
    tempo: tempomod.TempoResult = field(default_factory=tempomod.TempoResult)
    tempo_ref: str = ""
    tempo_notes: list = field(default_factory=list)
    key: dict = field(default_factory=lambda: {"key": "", "confidence": 0.0, "runner_up": ""})


def analyse_track(path) -> TrackInfo:
    p = Path(path)
    t = TrackInfo(path=str(p), file=p.name)
    try:
        data, sr = audio_io.load_audio(p)
    except Exception as e:                       # unreadable file
        t.error = str(e)
        t.flags.append(f"cannot read: {e}")
        t.category, t.source = "Other", "error"
        return t
    t.sr, t.channels = sr, data.shape[1]
    t.duration = len(data) / sr
    t.peak_db = round(audio_io.peak_db(data), 1)
    t.peak_lin = float(abs(data).max()) if data.size else 0.0
    try:
        info = audio_io.wav_info(p)
        t.frames, t.bits, t.is_float = info["frames"], info["bits"], info["is_float"]
    except Exception:
        t.frames, t.bits, t.is_float = len(data), 32, True
    mono_full = data.mean(axis=1) if data.shape[1] > 1 else data[:, 0]
    t.wave_env = waveform.envelope(mono_full)
    t.first_sound_s = round(waveform.first_sound(mono_full, sr, t.peak_lin), 2)
    t.lufs = loudness.measure(data, sr)
    del mono_full
    y = audio_io.to_mono_analysis(data, sr)
    del data
    t.feats = features.extract(y, audio_io.ANALYSIS_SR)
    c = classify.classify_track(p, t.feats)
    t.category, t.confidence, t.source = c.category, c.confidence, c.source
    t.audio_guess = c.audio_guess
    t.flags.extend(c.flags)
    if t.peak_db <= -90:
        t.flags.append("silent file")
    t.env, t.env_fr = tempomod.onset_envelope(y, audio_io.ANALYSIS_SR)
    t.fine_t, t.low_t, t.chroma_hop = keymod.fine_chroma_timeline(y, audio_io.ANALYSIS_SR)
    return t


def compute_tempo(tracks, preset):
    """Tempo by voting: up to 4 rhythmic tracks (priority order) + their combined onset envelope each
    propose a BPM; the BPM supported by the most confidence wins, so one mislabelled or
    non-rhythmic stem cannot set the tempo."""
    cfg = preset["tempo"]
    prio = cfg["reference_priority"]
    cands = sorted((t for t in tracks if t.category in prio and t.env is not None),
                   key=lambda t: prio.index(t.category))[:4]
    results = []                                     # (name, track or None, TempoResult)
    for t in cands:
        r = tempomod.estimate_tempo(t.env, t.env_fr, t.duration, cfg["bpm_min"], cfg["bpm_max"])
        if r.bpm:
            results.append((t.file, t, r))
    if len(cands) >= 2:
        n = min(len(t.env) for t in cands)
        comb = sum(t.env[:n] / (float(t.env[:n].max()) + 1e-9) for t in cands)
        dur = min(t.duration for t in cands)
        r = tempomod.estimate_tempo(comb, cands[0].env_fr, dur, cfg["bpm_min"], cfg["bpm_max"])
        if r.bpm:
            results.append(("combined rhythm tracks", None, r))
    if not results:
        return tempomod.TempoResult(), "", ["no rhythmic track found: set BPM manually"]

    def support(i):
        sup = 0.0
        for j, (_, _, rj) in enumerate(results):
            ratio = rj.bpm_float / results[i][2].bpm_float
            if abs(ratio - 1) < 0.015:
                sup += rj.confidence
            elif abs(ratio - 2) < 0.03 or abs(ratio - 0.5) < 0.015:
                sup += 0.4 * rj.confidence
        return sup

    order = sorted(range(len(results)), key=lambda i: (-round(support(i), 2), i))
    ref_name, _, ref_r = results[order[0]]
    notes = []
    if ref_r.confidence < 0.2:
        notes.append("low tempo confidence: check BPM manually")
    for name, _, r in results:
        ratio = r.bpm_float / ref_r.bpm_float
        same = any(abs(ratio - k) < 0.02 for k in (1.0, 2.0, 0.5))
        if not same and r.confidence >= 0.3:
            notes.append(f"{name} suggests {r.bpm} BPM (chosen {ref_r.bpm})")
    tol = cfg.get("offset_tolerance_ms", 30)
    if abs(ref_r.offset_ms) > tol:
        notes.append(f"beat grid is {ref_r.offset_ms:+.0f} ms from file start (not moved)")
    if abs(ref_r.drift_ms_at_end) > 50:
        notes.append(f"integer BPM drifts ~{ref_r.drift_ms_at_end:+.0f} ms by the end "
                     f"(true tempo ~{ref_r.bpm_float}); adjust manually")
    return ref_r, ref_name, notes


def compute_key(tracks):
    """Key of the whole mix (all tracks summed with their rough-mix gains), plus detected tuning."""
    return keymod.analyse_mix([t for t in tracks if not t.error])


def apply_preset(tracks, preset):
    """(Re)compute names, colours, faders from current categories. Safe to call repeatedly."""
    presets.assign_names(tracks, preset)
    lv = preset["levels"]
    for t in tracks:
        t.color = presets.category_info(preset, t.category)["color"]
    if lv.get("mode", "balance") == "balance":
        balance.compute(tracks, preset, presets.category_info)
    else:                                                       # legacy: per-category peak target
        for t in tracks:
            info = presets.category_info(preset, t.category)
            fr = levels.compute_fader(t.peak_db, info["fader_target_db"], lv["min_db"], lv["max_db"],
                                      lv["max_fader_db"])
            t.fader_db, t.clip_gain_db = fr.fader_db, fr.clip_gain_db
            t.notes = [fr.note] if fr.note else []
    durs = [t.duration for t in tracks if t.duration > 0]
    if len(durs) >= 3:
        med = statistics.median(durs)
        for t in tracks:
            if t.duration > 0 and abs(t.duration - med) > 0.05:
                t.notes.append(f"length differs from others ({t.duration - med:+.2f}s)")
    tracks.sort(key=lambda t: (presets.category_info(preset, t.category)["order"],
                               presets.natural_key(t.file)))


def analyse_files(paths, preset, progress=None) -> Analysis:
    a = Analysis()
    paths = list(paths)
    results = [None] * len(paths)
    with ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 2))) as ex:
        futs = {ex.submit(analyse_track, p): i for i, p in enumerate(paths)}
        for n, fut in enumerate(as_completed(futs)):
            i = futs[fut]
            results[i] = fut.result()
            if progress:
                progress(n + 1, len(paths), Path(paths[i]).name)
    a.tracks.extend(results)
    if progress:
        progress(len(paths), len(paths), "tempo / key")
    a.tempo, a.tempo_ref, a.tempo_notes = compute_tempo(a.tracks, preset)
    apply_preset(a.tracks, preset)               # faders first: the key analysis weights tracks by them
    a.key = compute_key(a.tracks)
    return a


def refresh(a: Analysis, preset):
    """Call after the user changes categories."""
    a.tempo, a.tempo_ref, a.tempo_notes = compute_tempo(a.tracks, preset)
    apply_preset(a.tracks, preset)
    a.key = compute_key(a.tracks)
