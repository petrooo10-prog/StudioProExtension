"""Synthetic stems for testing (no real music needed)."""
import numpy as np
import wave

SR = 44100


def write_wav(path, x, sr=SR, bits=16):
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if x.ndim == 1 else x.shape[1])
        w.setsampwidth(bits // 8)
        w.setframerate(sr)
        if bits == 16:
            w.writeframes((x * 32767).astype("<i2").tobytes())
        elif bits == 24:
            v = (x * 8388607).astype(np.int32).reshape(-1)
            b = np.stack([v & 255, (v >> 8) & 255, (v >> 16) & 255], 1).astype(np.uint8)
            w.writeframes(b.tobytes())


def kick(bpm=93, dur=30, offset=0.0, sr=SR, pattern=(1, 0, 1, 0)):
    n = int(dur * sr)
    y = np.zeros(n)
    beat = 60 / bpm
    k = 0
    while offset + k * beat < dur - 0.3:
        if pattern[k % len(pattern)]:
            s = int((offset + k * beat) * sr)
            t = np.arange(int(0.3 * sr)) / sr
            f = 50 + 90 * np.exp(-t * 30)
            ph = 2 * np.pi * np.cumsum(f) / sr
            seg = np.sin(ph) * np.exp(-t * 12)
            y[s:s + len(seg)] += seg[: n - s]
        k += 1
    return 0.9 * y


def hats(bpm=93, dur=30, offset=0.0, sr=SR):
    rng = np.random.default_rng(1)
    n = int(dur * sr)
    y = np.zeros(n)
    step = 60 / bpm / 2
    k = 0
    while offset + k * step < dur - 0.1:
        s = int((offset + k * step) * sr)
        L = int(0.05 * sr)
        seg = np.diff(rng.standard_normal(L + 1)) * np.exp(-np.arange(L) / sr * 80)
        y[s:s + L] += seg[: n - s]
        k += 1
    return 0.3 * y / max(1e-9, np.abs(y).max())


def tone(freqs, dur=30, sr=SR, harm=4, amp=0.5):
    t = np.arange(int(dur * sr)) / sr
    y = np.zeros_like(t)
    for f in freqs:
        for h in range(1, harm + 1):
            y += np.sin(2 * np.pi * f * h * t) / h
    return amp * y / max(1e-9, np.abs(y).max())


def bassline(bpm=93, dur=30, notes=(55.0, 55.0, 65.41, 82.41), sr=SR):
    n = int(dur * sr)
    y = np.zeros(n)
    beat = 60 / bpm
    k = 0
    while k * beat < dur - beat:
        f = notes[k % len(notes)]
        s = int(k * beat * sr)
        L = int(beat * 0.9 * sr)
        t = np.arange(L) / sr
        seg = (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * 2 * f * t)) * np.minimum(1, t * 200) * np.minimum(1, (L / sr - t) * 50)
        y[s:s + L] += seg[: n - s]
        k += 1
    return 0.7 * y


def chord_stem(bpm, chords, beats_per_chord=4, sr=SR, bass=False, amp=0.3):
    """chords: list of (root_hz, 'maj'|'min'). Sustained triads (or roots only for bass)."""
    seg = beats_per_chord * 60 / bpm
    out = []
    for root, q in chords:
        third = root * (2 ** ((4 if q == 'maj' else 3) / 12))
        fifth = root * 2 ** (7 / 12)
        freqs = [root] if bass else [root, third, fifth]
        out.append(tone(freqs, dur=seg, sr=sr, harm=3, amp=amp))
    return np.concatenate(out)


def plucked(dur=40, sr=SR, bpm=140, notes=(440, 523.25, 587.33, 659.25, 783.99), seed=3):
    """qanun-like: fast decaying plucked harmonic notes."""
    n = int(dur * sr)
    y = np.zeros(n)
    rng = np.random.default_rng(seed)
    k = 0
    while k * 60 / bpm / 2 < dur - 1:
        f = notes[rng.integers(0, len(notes))]
        s = int(k * 60 / bpm / 2 * sr)
        t = np.arange(int(0.8 * sr)) / sr
        seg = sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, 6)) * np.exp(-t * 6)
        y[s:s + len(seg)] += seg[: n - s]
        k += 1
    return 0.5 * y / np.abs(y).max()


def vox(dur=40, sr=SR):
    """voice-like: gliding pitch + vibrato, syllabic amplitude modulation, pauses."""
    t = np.arange(int(dur * sr)) / sr
    f0 = 300 + 60 * np.sin(2 * np.pi * .3 * t) + 8 * np.sin(2 * np.pi * 5.5 * t)
    ph = 2 * np.pi * np.cumsum(f0) / sr
    y = sum(np.sin(h * ph) / h for h in range(1, 12))
    am = np.clip(np.sin(2 * np.pi * 4 * t), 0, 1) ** .7
    gate = (np.sin(2 * np.pi * t / 4.5) > -0.4).astype(float)
    return 0.5 * y * am * gate / np.abs(y).max()


def strings(dur=40, sr=SR, freqs=(440, 554.37, 659.25)):
    """bowed section: sustained chord with vibrato."""
    t = np.arange(int(dur * sr)) / sr
    y = 0
    for f in freqs:
        v = f * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t))
        y = y + sum(np.sin(2 * np.pi * np.cumsum(v * h) / sr) / h ** 1.2 for h in range(1, 10))
    return 0.4 * y / np.abs(y).max()
