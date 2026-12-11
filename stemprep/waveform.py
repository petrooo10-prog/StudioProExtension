"""Waveform overview + 'where does the sound actually start' detection."""
import numpy as np

BUCKETS = 1600


def envelope(mono, buckets=BUCKETS):
    """Per-bucket (min, max) of the signal -> float32 array (buckets x 2)."""
    n = len(mono)
    if n == 0:
        return np.zeros((1, 2), dtype=np.float32)
    buckets = max(1, min(buckets, n))
    size = n // buckets
    body = np.asarray(mono[: size * buckets], dtype=np.float32).reshape(buckets, size)
    out = np.stack([body.min(axis=1), body.max(axis=1)], axis=1)
    rest = mono[size * buckets:]
    if len(rest):                                    # fold the tail into the last bucket
        out[-1, 0] = min(out[-1, 0], float(rest.min()))
        out[-1, 1] = max(out[-1, 1], float(rest.max()))
    return out.astype(np.float32)


def first_sound(mono, sr, peak=None, rel=0.03, block=512):
    """Time (s) of the first block whose peak exceeds `rel` x file peak (~ -30 dB). 0 if silent."""
    n = (len(mono) // block) * block
    if n == 0:
        return 0.0
    a = np.abs(np.asarray(mono[:n], dtype=np.float32)).reshape(-1, block).max(axis=1)
    pk = float(peak) if peak else float(a.max())
    if pk <= 1e-6:
        return 0.0
    hit = np.flatnonzero(a > max(pk * rel, 1e-4))
    return float(hit[0] * block / sr) if len(hit) else 0.0
