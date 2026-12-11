"""Pitch-class analysis of the WHOLE mix: key, tuning and the data chord detection uses.

Per track we store a fine (20-cent) harmonic pitch-class timeline. Tracks are then summed in the
energy domain, weighted by their rough-mix gain, exactly as if they were playing together, so no
single stem (or a mislabelled one) decides the key or the chords.
"""
import numpy as np
from scipy.signal import medfilt2d

from .classify import RHYTHM
from .dsp import stft_mag

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
SUB = 5                         # fine bins per semitone (20 cents); bin 0 = A
NB = 12 * SUB
N_FFT, HOP = 8192, 2048


def fine_chroma_timeline(y, sr, fmin=55.0, fmax=2000.0, low_max=250.0):
    """-> (full[T,60], low[T,60], hop_s). Harmonic power only (HPSS mask), so drums/noise are removed."""
    if len(y) < N_FFT:
        return None, None, HOP / sr
    mag = stft_mag(y, N_FFT, HOP)
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    sel = (freqs >= fmin) & (freqs <= fmax)
    M = np.ascontiguousarray(mag[:, sel], dtype=np.float32)
    H = medfilt2d(M, (9, 1))
    Pm = medfilt2d(M, (1, 31))
    P = ((H ** 2 / (H ** 2 + Pm ** 2 + 1e-12)) * M) ** 2
    f = freqs[sel]
    fb = np.round(12 * np.log2(f / 440.0) * SUB).astype(int) % NB
    full = np.zeros((P.shape[0], NB), dtype=np.float32)
    low = np.zeros_like(full)
    is_low = f <= low_max
    for b in range(NB):
        m = fb == b
        if m.any():
            full[:, b] = P[:, m].sum(1)
            ml = m & is_low
            if ml.any():
                low[:, b] = P[:, ml].sum(1)
    return full, low, HOP / sr


def _pc_map(offset_cents):
    """fine bin -> pitch class (C=0) after removing a global tuning offset (cents)."""
    cents = ((np.arange(NB) * (100 // SUB) + 600) % 1200) - 600
    semis = np.round((cents - offset_cents) / 100.0).astype(int)
    return (semis + 9) % 12


def fold(fine, offset_cents=0.0):
    """fine[..., 60] -> chroma[..., 12]."""
    out = np.zeros(fine.shape[:-1] + (12,))
    m = _pc_map(offset_cents)
    for k in range(12):
        out[..., k] = fine[..., m == k].sum(-1)
    return out


def estimate_tuning(fine_hist):
    """Global tuning offset in cents (-50..+50) from the summed fine histogram (60 bins)."""
    cents = ((np.arange(NB) * (100 // SUB) + 600) % 1200) - 600
    best, best_o = None, 0
    base = None
    for o in range(-50, 51, 10):
        d = ((cents - o + 50) % 100) - 50
        sc = float((fine_hist * np.cos(2 * np.pi * d / 100.0)).sum())
        if o == 0:
            base = sc
        if best is None or sc > best:
            best, best_o = sc, o
    return float(best_o) if best > base * 1.03 else 0.0


# categories that hardly carry pitch: counted at reduced weight (not removed - labels can be wrong)
_QUIET = RHYTHM | {"FX"}


def track_weight(t):
    g = 10 ** (getattr(t, "fader_db", 0.0) / 20.0)
    return g * g * (0.3 if t.category in _QUIET else 1.0)


def mix_fine(tracks):
    """Weighted energy sum of all tracks -> (mix[T,60], low[T,60], hop) or (None, None, None)."""
    mix = low = None
    hop = None
    for t in tracks:
        if getattr(t, "fine_t", None) is None:
            continue
        w = track_weight(t)
        hop = t.chroma_hop
        n = len(t.fine_t)
        if mix is None:
            mix, low = np.zeros((n, NB)), np.zeros((n, NB))
        if n > len(mix):
            pad = n - len(mix)
            mix = np.vstack([mix, np.zeros((pad, NB))])
            low = np.vstack([low, np.zeros((pad, NB))])
        mix[:n] += t.fine_t * w
        low[:n] += t.low_t * w
    return mix, low, hop


def estimate_key_from_chroma(c12):
    c = np.sqrt(np.maximum(c12, 0))
    if c.sum() <= 0:
        return {"key": "", "confidence": 0.0, "runner_up": ""}
    scores = []
    for tonic in range(12):
        for name, prof in (("major", MAJOR), ("minor", MINOR)):
            r = np.corrcoef(c, np.roll(prof, tonic))[0, 1]
            scores.append((r, f"{NOTES[tonic]} {name}"))
    scores.sort(reverse=True)
    conf = float(np.clip((scores[0][0] - scores[1][0]) / 0.15, 0, 1))
    return {"key": scores[0][1], "confidence": round(conf, 2), "runner_up": scores[1][1]}


def analyse_mix(tracks):
    """-> dict(key, confidence, runner_up, tuning_cents) for the whole mix."""
    mix, _, _ = mix_fine(tracks)
    if mix is None or mix.sum() <= 0:
        return {"key": "", "confidence": 0.0, "runner_up": "", "tuning_cents": 0.0}
    tuning = estimate_tuning(mix.sum(0))
    res = estimate_key_from_chroma(fold(mix.sum(0), tuning))
    res["tuning_cents"] = tuning
    return res
