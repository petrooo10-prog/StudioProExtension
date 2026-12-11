"""Audio feature extraction for instrument classification (and for the learned classifier).

Everything is computed from the stem itself (no model download): harmonic/percussive separation
(HPSS), band energy, pitch range, onset rate, loudness-envelope shape and syllabic modulation.
"""
import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import medfilt2d

from .dsp import stft_mag

N_FFT, HOP = 2048, 512
BANDS = [(20, 80), (80, 200), (200, 500), (500, 1200), (1200, 3000), (3000, 6000), (6000, 11000)]
NAMES = ["b0", "b1", "b2", "b3", "b4", "b5", "b6", "centroid", "rolloff", "flatness", "hpr", "hpr_low",
         "onset_rate", "crest", "env_cv", "silence", "pitched", "f0_med", "f0_iqr", "syllabic"]
MAX_SECONDS = 120


def loudest_window(y, sr, secs=MAX_SECONDS):
    """The loudest `secs` seconds (instruments often enter late; silence tells us nothing)."""
    n = int(secs * sr)
    if len(y) <= n:
        return y
    starts = np.arange(0, len(y), sr)
    e = np.add.reduceat(y.astype(np.float64) ** 2, starts)
    k = int(secs)
    i = int(np.argmax(np.convolve(e, np.ones(k), "valid"))) * sr
    return y[i:i + n]


def extract(y, sr):
    """-> dict of features (see NAMES) or None if the file is silent / too short."""
    y = loudest_window(np.asarray(y, dtype=np.float32), sr)
    if len(y) < N_FFT * 8:
        return None
    pk = float(np.max(np.abs(y)))
    if pk < 1e-5:
        return None
    S = stft_mag(y / pk, N_FFT, HOP)
    P2 = S.astype(np.float64) ** 2
    energy = P2.sum(1)
    act = energy > energy.max() * 1e-5
    if act.sum() < 12:
        return None
    freqs = np.fft.rfftfreq(N_FFT, 1.0 / sr)

    # --- harmonic / percussive separation
    Hm = medfilt2d(S, (17, 1))
    Pm = medfilt2d(S, (1, 17))
    mask = Hm ** 2 / (Hm ** 2 + Pm ** 2 + 1e-12)
    Hp = mask * P2
    hpr = float(Hp.sum() / (P2.sum() + 1e-12))
    lo = (freqs >= 20) & (freqs < 200)
    hpr_low = float(Hp[:, lo].sum() / (P2[:, lo].sum() + 1e-12))

    # --- spectrum shape
    psd = P2[act].mean(0)
    tot = psd.sum() + 1e-12
    f = {f"b{i}": float(psd[(freqs >= a) & (freqs < b)].sum() / tot) for i, (a, b) in enumerate(BANDS)}
    cent = float((freqs * psd).sum() / tot)
    cum = np.cumsum(psd) / tot
    roll = float(freqs[min(int(np.searchsorted(cum, 0.85)), len(freqs) - 1)])
    band = (freqs >= 100) & (freqs <= 8000)
    flat = float(np.exp(np.mean(np.log(psd[band] + 1e-12))) / (psd[band].mean() + 1e-12))

    # --- onsets
    flux = np.maximum(0, np.diff(np.log1p(S * 10), axis=0)).sum(1)
    flux = flux - uniform_filter1d(flux, 21)
    thr = flux.mean() + 1.5 * flux.std()
    pk_idx = [i for i in range(1, len(flux) - 1)
              if flux[i] > thr and flux[i] >= flux[i - 1] and flux[i] > flux[i + 1]]
    last, cnt = -99, 0
    for i in pk_idx:                                  # >= 4 frames (~93 ms) apart
        if i - last >= 4:
            cnt += 1
            last = i
    onset_rate = cnt / (len(y) / sr)

    # --- loudness envelope
    rms = np.sqrt(energy / N_FFT)
    crest = float(np.percentile(rms, 99) / (rms[act].mean() + 1e-12))
    env_cv = float(rms[act].std() / (rms[act].mean() + 1e-12))
    silence = float(np.mean(rms < np.percentile(rms, 95) * 10 ** (-45 / 20)))

    # --- pitch (autocorrelation of the harmonic part)
    idx = np.flatnonzero(act)
    idx = idx[np.linspace(0, len(idx) - 1, min(160, len(idx))).astype(int)]
    ac = np.fft.irfft(Hp[idx], axis=1)
    ac = ac / (ac[:, :1] + 1e-12)
    l0, l1 = int(sr / 1000), int(sr / 35)
    seg = ac[:, l0:l1].copy()
    neg = seg < 0                                     # skip the central lobe: start after the first zero crossing
    first_neg = np.where(neg.any(1), neg.argmax(1), 0)
    seg[np.arange(seg.shape[1])[None, :] < first_neg[:, None]] = -1.0
    best, lag = seg.max(1), seg.argmax(1) + l0
    pitched = float(best.mean())
    good = best > 0.5
    if good.sum() >= 5:
        f0 = np.log2(sr / lag[good])
        f0_med = float(np.median(f0))
        f0_iqr = float(12 * (np.percentile(f0, 75) - np.percentile(f0, 25)))
    else:
        f0_med, f0_iqr = 0.0, 0.0

    # --- syllabic (2-8 Hz) loudness modulation
    env = np.log(rms + 1e-6)
    env = env - env.mean()
    sp = np.abs(np.fft.rfft(env)) ** 2
    ff = np.fft.rfftfreq(len(env), HOP / sr)
    syl = float(sp[(ff >= 2) & (ff <= 8)].sum() / (sp[(ff >= 0.3) & (ff <= 20)].sum() + 1e-12))

    f.update(centroid=float(np.log2(max(cent, 20))), rolloff=float(np.log2(max(roll, 20))),
             flatness=flat, hpr=hpr, hpr_low=hpr_low, onset_rate=float(onset_rate), crest=crest,
             env_cv=env_cv, silence=silence, pitched=pitched, f0_med=f0_med, f0_iqr=f0_iqr, syllabic=syl)
    return f


# scale so every feature is roughly in [0, 1.5]; used by the learned (k-NN) classifier
_SCALE = {"centroid": (9.0, 3.0), "rolloff": (10.0, 3.0), "onset_rate": (0.0, 6.0), "crest": (0.0, 5.0),
          "env_cv": (0.0, 1.5), "f0_med": (7.0, 2.5), "f0_iqr": (0.0, 12.0)}
_WEIGHT = {"hpr": 2.0, "hpr_low": 1.5, "pitched": 1.5, "syllabic": 1.5, "onset_rate": 1.5}


def vector(f):
    """Feature dict -> normalised weighted vector (list of floats)."""
    out = []
    for n in NAMES:
        v = float(f.get(n, 0.0))
        if n in _SCALE:
            o, s = _SCALE[n]
            v = (v - o) / s if (n != "f0_med" or v > 0) else 0.0
        out.append(min(max(v, -1.0), 2.0) * _WEIGHT.get(n, 1.0))
    return out
