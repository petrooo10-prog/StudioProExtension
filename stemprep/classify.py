"""Instrument classification: filename rules first, audio heuristics as fallback.

NOTE: the audio heuristics only separate broad classes (bass / kick / drums / percussion /
vocal-like). Telling guitar from keys from synth reliably needs an ML model -- see
`ml_hook` below for where one can be plugged in.
"""
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .dsp import stft_mag

KEYWORDS = {
    "Kick": ["kick", "kik", "bd", "bass drum", "bassdrum", "كيك"],
    "Snare": ["snare", "snr", "rimshot", "rim", "سنير"],
    "Clap": ["clap", "claps"],
    "HiHat": ["hihat", "hi hat", "hat", "hats", "hh"],
    "Toms": ["tom", "toms", "floor tom"],
    "Overheads": ["overhead", "overheads", "oh", "room", "rooms", "cymbal", "cymbals", "crash", "ride"],
    "Vocal": ["vocal", "vocals", "vox", "voc", "vocs", "singer", "bv", "bvs", "backing", "harmony",
              "harmonies", "choir", "adlib", "ad lib", "rap", "acapella", "فوكال", "غناء", "كورس", "صوت"],
    "Oud": ["oud", "aoud", "3oud", "عود"],
    "Qanun": ["qanun", "kanun", "qanoon", "قانون"],
    "Ney": ["ney", "nay", "ناي"],
    "Bass": ["bass", "bassline", "808", "sub", "باص", "بيس"],
    "Guitar": ["guitar", "guitars", "gtr", "gtrs", "ukulele", "strum", "جيتار", "جيتارة"],
    "Keys": ["keys", "piano", "pno", "rhodes", "wurli", "wurlitzer", "organ", "keyboard", "kb",
             "clav", "epiano", "e piano", "harpsichord", "بيانو", "اورج", "أورج"],
    "Synth": ["synth", "synths", "arp", "pluck", "سينث"],
    "Pad": ["pad", "pads", "atmos", "drone", "texture"],
    "Strings": ["string", "strings", "violin", "viola", "cello", "kaman", "orchestra", "orch", "كمان", "وتريات"],
    "Brass": ["brass", "trumpet", "trombone", "horn", "horns", "sax", "saxophone", "flute", "clarinet"],
    "Percussion": ["perc", "percs", "percussion", "tabla", "darbuka", "doumbek", "riq", "daf", "shaker",
                   "tambourine", "tamb", "conga", "bongo", "cajon", "طبلة", "دربكة", "رق", "دف", "ايقاع", "إيقاع"],
    "Drums": ["drum", "drums", "kit", "beat", "beats", "درامز", "دروم"],
    "FX": ["fx", "sfx", "riser", "sweep", "impact", "noise", "effect", "effects", "whoosh", "reverse"],
}
PRIORITY = ["Kick", "Snare", "Clap", "HiHat", "Toms", "Overheads", "Vocal", "Oud", "Qanun", "Ney",
            "Bass", "Guitar", "Keys", "Synth", "Pad", "Strings", "Brass", "Percussion", "Drums", "FX"]

DRUM_FAMILY = {"Kick", "Snare", "Clap", "HiHat", "Toms", "Overheads", "Drums", "Drum Loop"}
PERC_FAMILY = {"Percussion", "Perc Loop"}
RHYTHM = DRUM_FAMILY | PERC_FAMILY

_COMPILED = {
    cat: [re.compile(rf"(?<![a-z]){re.escape(k)}s?(?![a-z])") for k in kws]
    for cat, kws in KEYWORDS.items()
}
_LOOP = re.compile(r"(?<![a-z])loops?(?![a-z])")


def normalise(stem: str) -> str:
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)
    s = re.sub(r"[_\-.+()\[\]]", " ", s)
    return s.lower()


def classify_filename(stem: str):
    """-> (category or None, confidence, matched_keyword, loop_flag)."""
    n = normalise(stem)
    loop = bool(_LOOP.search(n))
    hits = []
    for cat in PRIORITY:
        for rx in _COMPILED[cat]:
            m = rx.search(n)
            if m:
                hits.append((cat, m.group(0)))
                break
    if not hits:
        return None, 0.0, "", loop
    cat, kw = hits[0]
    conf = 0.9 if len(hits) == 1 else 0.8
    return cat, conf, kw, loop


# ---------------- audio heuristics ----------------

@dataclass
class AudioFeatures:
    sub: float = 0.0
    low: float = 0.0
    centroid: float = 0.0
    high: float = 0.0
    pitched: float = 0.0
    crest: float = 0.0
    syllabic: float = 0.0
    active: bool = False


def audio_features(y, sr) -> AudioFeatures:
    n_fft, hop = 2048, 512
    if len(y) < n_fft * 4:
        return AudioFeatures()
    mag = stft_mag(y, n_fft, hop)
    pw = mag.astype(np.float64) ** 2
    energy = pw.sum(1)
    if energy.max() <= 0:
        return AudioFeatures()
    act = energy > energy.max() * 1e-5
    if act.sum() < 4:
        return AudioFeatures()
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    psd = pw[act].mean(0)
    tot = psd.sum() + 1e-12

    def band(lo, hi):
        return psd[(freqs >= lo) & (freqs < hi)].sum() / tot

    sub, low, high = band(20, 120), band(120, 300), band(2000, 11000)
    centroid = float((freqs * psd).sum() / tot)

    # pitchedness: normalised autocorrelation peak in 35-1000 Hz, on a sample of active frames
    idx = np.flatnonzero(act)
    idx = idx[np.linspace(0, len(idx) - 1, min(150, len(idx))).astype(int)]
    ac = np.fft.irfft(pw[idx], axis=1)
    ac = ac / (ac[:, :1] + 1e-12)
    lo_lag, hi_lag = int(sr / 1000), int(sr / 35)
    pitched = float(np.mean(ac[:, lo_lag:hi_lag].max(1)))

    rms = np.sqrt(energy / n_fft)
    crest = float(np.percentile(rms, 99) / (rms[act].mean() + 1e-12))

    # syllabic (2-8 Hz) modulation of the loudness envelope (speech/singing-like)
    env = np.log(rms + 1e-6)
    env = env - env.mean()
    spec = np.abs(np.fft.rfft(env)) ** 2
    f = np.fft.rfftfreq(len(env), hop / sr)
    syl = spec[(f >= 2) & (f <= 8)].sum() / (spec[(f >= 0.3) & (f <= 20)].sum() + 1e-12)
    return AudioFeatures(sub, low, centroid, high, pitched, crest, float(syl), True)


def guess_from_audio(f: AudioFeatures):
    """-> (category, confidence). Broad classes only."""
    if not f.active:
        return "Other", 0.0
    lowshare = f.sub + f.low
    if f.pitched > 0.6 and f.sub > 0.4 and lowshare > 0.6 and f.centroid < 500 and f.crest < 2.2:
        return "Bass", 0.55
    if f.pitched < 0.5 or f.crest >= 2.2:
        if lowshare > 0.6:
            return "Kick", 0.5
        if f.high > 0.6 and lowshare < 0.1:
            return "HiHat", 0.45
        if lowshare > 0.1 and f.high > 0.15:
            return "Drums", 0.5
        return "Percussion", 0.4
    if f.pitched > 0.5 and 250 < f.centroid < 3500 and f.syllabic > 0.35:
        return "Vocal", 0.4
    return "Other", 0.2


def ml_hook(path, y, sr):
    """Optional: plug a trained model here (YAMNet/PANNs). Return (category, conf) or None."""
    return None


@dataclass
class Classification:
    category: str
    confidence: float
    source: str          # filename | audio | user
    keyword: str = ""
    audio_guess: str = ""
    audio_conf: float = 0.0
    flags: tuple = ()


def _family(cat):
    if cat in RHYTHM:
        return "rhythm"
    if cat == "Bass":
        return "bass"
    if cat == "Vocal":
        return "vocal"
    return "other"


def classify_track(path, feats: AudioFeatures | None, y=None, sr=None) -> Classification:
    cat, conf, kw, loop = classify_filename(Path(path).stem)
    a_cat, a_conf = guess_from_audio(feats) if feats else ("Other", 0.0)
    if y is not None:
        m = ml_hook(path, y, sr)
        if m:
            a_cat, a_conf = m
    flags = []
    if cat is None:
        if loop:
            if a_cat in PERC_FAMILY:
                cat, conf = "Perc Loop", max(a_conf, 0.4)
            elif a_cat in DRUM_FAMILY:
                cat, conf = "Drum Loop", max(a_conf, 0.4)
            else:
                cat, conf = a_cat, a_conf
                flags.append("loop in name but audio not rhythmic")
        else:
            cat, conf = a_cat, a_conf
        return Classification(cat, round(conf, 2), "audio", "", a_cat, a_conf, tuple(flags))
    if loop and cat in ("Drums",):
        cat = "Drum Loop"
    elif loop and cat in ("Percussion",):
        cat = "Perc Loop"
    if a_conf >= 0.5 and _family(a_cat) in ("rhythm", "bass", "vocal") and _family(a_cat) != _family(cat):
        conf = min(conf, 0.55)
        flags.append(f"audio suggests {a_cat}")
    return Classification(cat, round(conf, 2), "filename", kw, a_cat, a_conf, tuple(flags))
