"""Tempo (integer BPM) + beat-grid phase offset from a rhythmic track."""
from dataclasses import dataclass, field

import numpy as np
from scipy.ndimage import gaussian_filter1d, uniform_filter1d

from .dsp import stft_mag

N_FFT = 512
HOP = 128
# Spectral-flux peaks appear slightly before the true onset sample; calibrated on synthetic data.
ONSET_BIAS_S = 0.014


def onset_envelope(y, sr):
    """Onset strength envelope. Returns (env, frames_per_second)."""
    y = np.asarray(y, dtype=np.float32)
    pk = float(np.max(np.abs(y))) if len(y) else 0.0
    if pk < 1e-6:
        return np.zeros(8, dtype=np.float32), sr / HOP
    y = y / pk
    mag = stft_mag(y, N_FFT, HOP)
    S = np.log1p(mag)
    flux = np.maximum(0, np.diff(S, axis=0, prepend=S[:1])).sum(axis=1)
    fr = sr / HOP
    flux = flux - uniform_filter1d(flux, int(0.4 * fr) | 1)
    flux = np.maximum(flux, 0)
    p = np.percentile(flux, 95)
    if p > 0:
        flux = flux / p
    return flux.astype(np.float32), fr


def _autocorr(x):
    n = len(x)
    f = np.fft.rfft(x - x.mean(), 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    return ac / (ac[0] + 1e-12)


def _grid_score(env, bpm, fr):
    """Best phase for a beat grid at `bpm`. Returns (score, offset_in_frames)."""
    period = 60.0 * fr / bpm
    n_off = max(8, int(round(period)))
    offs = np.arange(n_off) * (period / n_off)
    K = int((len(env) - 1) / period) + 1
    pos = offs[:, None] + np.arange(K)[None, :] * period
    valid = pos <= (len(env) - 1)
    vals = np.interp(pos.ravel(), np.arange(len(env)), env).reshape(pos.shape)
    sc = (vals * valid).sum(1) / np.maximum(valid.sum(1), 1)
    j = int(np.argmax(sc))
    # parabolic refinement (circular)
    a, b, c = sc[j - 1], sc[j], sc[(j + 1) % n_off]
    den = a - 2 * b + c
    d = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
    return float(b), float((offs[j] + d * (period / n_off)) % period)


@dataclass
class TempoResult:
    bpm: int = 0
    bpm_float: float = 0.0
    offset_ms: float = 0.0          # beat-grid phase vs file start (signed, ms)
    confidence: float = 0.0
    drift_ms_at_end: float = 0.0    # drift if integer BPM is used for the whole file
    alternatives: list = field(default_factory=list)   # e.g. half/double time
    duration_s: float = 0.0


def estimate_tempo(env, fr, duration_s, lo=60, hi=180, prior_center=105.0) -> TempoResult:
    if len(env) < int(fr * 4) or not np.any(env > 0):
        return TempoResult()
    ac = _autocorr(env)
    idx = np.arange(len(ac))
    bpms = np.arange(lo, hi + 1e-6, 0.25)
    lags = 60.0 * fr / bpms
    ok = 2 * lags < len(ac) - 1
    bpms, lags = bpms[ok], lags[ok]
    vals = np.interp(lags, idx, ac) + 0.5 * np.interp(2 * lags, idx, ac)
    prior = np.exp(-0.5 * (np.log2(bpms / prior_center) / 0.5) ** 2)
    score = vals * prior

    # top distinct peaks
    order = np.argsort(score)[::-1]
    peaks = []
    for i in order:
        if all(abs(bpms[i] - p) > 3 for p in peaks):
            peaks.append(float(bpms[i]))
        if len(peaks) == 4:
            break

    smooth = gaussian_filter1d(env, 1.5)
    best = None
    for p in peaks:
        for b in np.arange(p - 1.5, p + 1.5001, 0.05):
            if b < lo - 2 or b > hi + 2:
                continue
            s, off = _grid_score(smooth, b, fr)
            pr = np.exp(-0.5 * (np.log2(b / prior_center) / 0.5) ** 2)
            tot = s * (0.5 + 0.5 * pr)
            if best is None or tot > best[0]:
                best = (tot, float(b), s, off)
    _, bpm_f, raw_s, _ = best
    bpm_i = int(round(bpm_f))

    # offset measured on the INTEGER grid the session will actually use
    s_i, off_frames = _grid_score(smooth, bpm_i, fr)
    period_s = 60.0 / bpm_i
    phase = off_frames / fr + ONSET_BIAS_S
    phase = phase % period_s
    if phase > period_s / 2:
        phase -= period_s

    base = float(env.mean()) + 1e-9
    conf = float(np.clip((s_i / base - 1.0) / 3.0, 0, 1))
    drift = duration_s * (bpm_i / bpm_f - 1.0) * 1000.0
    alts = [a for a in (bpm_i / 2, bpm_i * 2) if 50 <= a <= 200]
    return TempoResult(bpm=bpm_i, bpm_float=round(bpm_f, 2), offset_ms=round(phase * 1000, 1),
                       confidence=round(conf, 2), drift_ms_at_end=round(drift, 1),
                       alternatives=[round(a, 1) for a in alts], duration_s=duration_s)
