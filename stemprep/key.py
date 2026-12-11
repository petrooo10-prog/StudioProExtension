"""Musical key estimation (Krumhansl-Schmuckler) from melodic/bass tracks."""
import numpy as np

from .dsp import stft_mag

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
N_FFT = 8192
HOP = 4096


def chroma_vector(y, sr):
    """Energy-weighted 12-bin chroma for one track (normalised), or None if silent."""
    if len(y) < N_FFT:
        return None
    mag = stft_mag(y, N_FFT, HOP)
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / sr)
    sel = (freqs >= 55) & (freqs <= 2000)
    f = freqs[sel]
    pc = (np.round(12 * np.log2(f / 440.0)).astype(int) + 9) % 12   # 0 = C
    m = np.sqrt(mag[:, sel])
    frame_e = m.sum(1)
    keep = frame_e > frame_e.max() * 0.05
    if not keep.any():
        return None
    chroma = np.zeros(12)
    for k in range(12):
        chroma[k] = m[keep][:, pc == k].sum()
    s = chroma.sum()
    return chroma / s if s > 0 else None


def estimate_key(chromas, weights=None):
    """chromas: list of 12-vectors. Returns dict(key, confidence, runner_up)."""
    vecs = [(c, (weights[i] if weights else 1.0)) for i, c in enumerate(chromas) if c is not None]
    if not vecs:
        return {"key": "", "confidence": 0.0, "runner_up": ""}
    total = sum(c * w for c, w in vecs)
    scores = []
    for tonic in range(12):
        for name, prof in (("major", MAJOR), ("minor", MINOR)):
            r = np.corrcoef(total, np.roll(prof, tonic))[0, 1]
            scores.append((r, f"{NOTES[tonic]} {name}"))
    scores.sort(reverse=True)
    conf = float(np.clip((scores[0][0] - scores[1][0]) / 0.15, 0, 1))
    return {"key": scores[0][1], "confidence": round(conf, 2), "runner_up": scores[1][1]}


def chroma_timeline(y, sr, n_fft=8192, hop=2048):
    """Time-resolved chroma: (frames x 12 float32, hop in seconds)."""
    if len(y) < n_fft:
        return None, hop / sr
    mag = stft_mag(y, n_fft, hop)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    sel = (freqs >= 55) & (freqs <= 2000)
    f = freqs[sel]
    pc = (np.round(12 * np.log2(f / 440.0)).astype(int) + 9) % 12
    m = np.sqrt(mag[:, sel])
    out = np.zeros((m.shape[0], 12), dtype=np.float32)
    for k in range(12):
        out[:, k] = m[:, pc == k].sum(1)
    return out, hop / sr
