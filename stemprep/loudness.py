"""Loudness measurement (ITU-R BS.1770 style: K-weighting, 400 ms blocks, absolute + relative gate).

Used to balance a rough mix by how loud each stem SOUNDS while it plays, not by its peak:
sustained material (pads, strings) has a low peak but a lot of energy, drums are the opposite.
"""
import numpy as np
from scipy.signal import sosfilt

NO_SIGNAL = -120.0


def k_weight_sos(sr):
    """Two biquads: high shelf (+4 dB @ ~1.7 kHz) and 38 Hz high-pass (RBJ forms of the BS.1770 filters)."""
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    A = 10 ** (G / 40)
    w = 2 * np.pi * f0 / sr
    cw, al = np.cos(w), np.sin(w) / (2 * Q)
    sa = 2 * np.sqrt(A) * al
    b = np.array([A * ((A + 1) + (A - 1) * cw + sa), -2 * A * ((A - 1) + (A + 1) * cw),
                  A * ((A + 1) + (A - 1) * cw - sa)])
    a = np.array([(A + 1) - (A - 1) * cw + sa, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sa])
    shelf = np.concatenate([b / a[0], a / a[0]])
    f1, Q1 = 38.13547087602444, 0.5003270373238773
    w = 2 * np.pi * f1 / sr
    cw, al = np.cos(w), np.sin(w) / (2 * Q1)
    b = np.array([(1 + cw) / 2, -(1 + cw), (1 + cw) / 2])
    a = np.array([1 + al, -2 * cw, 1 - al])
    hp = np.concatenate([b / a[0], a / a[0]])
    return np.vstack([shelf, hp])


def block_energies(data, sr):
    """Mean-square per 400 ms block (100 ms hop), channels summed. data: (n, ch) float."""
    sos = k_weight_sos(sr)
    x = np.asarray(data, dtype=np.float32)
    if x.ndim == 1:
        x = x[:, None]
    p = None
    for c in range(x.shape[1]):
        y = sosfilt(sos, x[:, c].astype(np.float64))
        p = y * y if p is None else p + y * y
    block, hop = int(0.4 * sr), int(0.1 * sr)
    if len(p) < block:
        return np.array([p.mean()]) if len(p) else np.zeros(1)
    c = np.concatenate([[0.0], np.cumsum(p)])
    starts = np.arange(0, len(p) - block + 1, hop)
    return (c[starts + block] - c[starts]) / block


def gated_lufs(ms):
    """Integrated loudness over the blocks where the stem is actually playing."""
    l = -0.691 + 10 * np.log10(ms + 1e-12)
    g1 = ms[l > -70]
    if len(g1) == 0:
        return NO_SIGNAL
    rel = -0.691 + 10 * np.log10(g1.mean()) - 10
    g2 = ms[(l > -70) & (l > rel)]
    return float(-0.691 + 10 * np.log10(g2.mean())) if len(g2) else NO_SIGNAL


def measure(data, sr):
    """-> gated integrated loudness in LUFS (NO_SIGNAL if silent)."""
    return round(gated_lufs(block_energies(data, sr)), 1)
