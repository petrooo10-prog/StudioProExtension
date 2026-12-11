"""Instrument classification: filename rules first, audio heuristics as fallback.

NOTE: the audio heuristics only separate broad classes (bass / kick / drums / percussion /
vocal-like). Telling guitar from keys from synth reliably needs an ML model -- see
`ml_hook` below for where one can be plugged in.
"""
import re
from dataclasses import dataclass
from pathlib import Path


KEYWORDS = {
    "Kick": ["kick", "kik", "bd", "bass drum", "bassdrum", "كيك"],
    "Snare": ["snare", "snr", "rimshot", "rim", "سنير"],
    "Clap": ["clap", "claps"],
    "HiHat": ["hihat", "hi hat", "hat", "hats", "hh"],
    "Toms": ["tom", "toms", "floor tom"],
    "Overheads": ["overhead", "overheads", "oh", "room", "rooms", "cymbal", "cymbals", "crash", "ride"],
    "Vocal": ["vocal", "vocals", "vox", "voc", "vocs", "vx", "bvox", "singer", "bv", "bvs", "bgv", "bgvs",
              "backing", "harmony", "harmonies", "choir", "adlib", "ad lib", "rap", "acapella",
              "فوكال", "غناء", "كورس", "كورال", "صوت", "مطرب", "مطربة"],
    "Qanun": ["qanun", "kanun", "qanoon", "kanoon", "qanon", "qanoun", "kanoun", "قانون"],
    "Oud": ["oud", "aoud", "3oud", "ud", "3ud", "bouzouki", "saz", "buzuq", "baglama", "عود", "سازة"],
    "Ney": ["ney", "nay", "nai", "kawala", "ناي", "كولة"],
    "Bass": ["bass", "bassline", "808", "sub", "bss", "باص", "بيس"],
    "Guitar": ["guitar", "guitars", "gtr", "gtrs", "egtr", "agtr", "ukulele", "strum", "جيتار", "جيتارة"],
    "Keys": ["keys", "piano", "pno", "rhodes", "wurli", "wurlitzer", "organ", "keyboard", "kb", "keyb",
             "kbd", "clav", "epiano", "e piano", "harpsichord", "accordion", "mellotron", "celesta",
             "بيانو", "اورج", "أورج", "اكورديون"],
    "Synth": ["synth", "synths", "syn", "arp", "pluck", "سينث"],
    "Pad": ["pad", "pads", "atmos", "drone", "texture"],
    "Strings": ["string", "strings", "violin", "violins", "vln", "vlns", "viola", "cello", "kaman",
                "kamanga", "kamancha", "orchestra", "orch", "كمان", "كمنجة", "كمنجات", "وتريات"],
    "Brass": ["brass", "trumpet", "trombone", "horn", "horns", "sax", "saxophone", "flute", "clarinet",
              "oboe", "bassoon", "mizmar", "mijwiz", "ناي"],
    "Percussion": ["perc", "percs", "percussion", "tabla", "tbl", "darbuka", "doumbek", "riq", "req", "daf",
                   "duff", "dof", "mazhar", "bendir", "tar", "shaker", "tambourine", "tamb", "conga",
                   "bongo", "cajon", "طبلة", "دربكة", "رق", "دف", "ايقاع", "إيقاع"],
    "Drums": ["drum", "drums", "kit", "beat", "beats", "drm", "drms", "درامز", "دروم"],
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


# ---------------- audio rules (features.py dict -> category) ----------------

def rule_guess(f):
    """Rule-based guess from audio features -> (category, confidence, note). Deliberately modest:
    only the rhythm / bass / kick split is reliable; the rest is flagged for review (and learned)."""
    if not f:
        return "Other", 0.0, ""
    low, hi = f["b0"] + f["b1"], f["b5"] + f["b6"]
    f0 = 2 ** f["f0_med"] if f["f0_med"] > 0 else 0.0
    cent = 2 ** f["centroid"]
    if f["hpr"] < 0.5:                                           # mostly percussive
        if low > 0.45 and f["hpr_low"] < 0.65:
            return "Kick", 0.6, ""
        if hi > 0.5 and low < 0.1:
            return "HiHat", 0.5, ""
        if low > 0.1 and (f["b4"] + hi) > 0.15:
            return "Drums", 0.5, ""
        return "Percussion", 0.45, ""
    if low > 0.5:                                                # tonal and low
        if f["hpr_low"] < 0.7:
            return "Kick", 0.45, "low but percussive"
        return "Bass", 0.65, ""
    if f["syllabic"] > 0.3 and f["pitched"] > 0.5 and 120 <= f0 <= 900:
        return "Vocal", 0.45, "voice-like phrasing"
    sustained = f["env_cv"] < 0.5 and f["silence"] < 0.05 and f["crest"] < 2.5 and f["onset_rate"] < 3.5
    if sustained:
        return ("Strings", 0.35, "sustained: Strings/Pad?") if 600 <= cent <= 3500 else ("Pad", 0.35, "sustained")
    if f["pitched"] > 0.6:
        if f0 >= 250 and cent >= 1000:
            return "Qanun", 0.3, "plucked, high register: Qanun/Keys?"
        if 90 <= f0 < 250:
            return "Oud", 0.3, "plucked, mid register: Oud/Guitar?"
    return "Other", 0.2, ""


@dataclass
class Classification:
    category: str
    confidence: float
    source: str          # learned | filename | knn | audio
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


def classify_track(path, feats=None, store=None) -> Classification:
    """Order of trust: what the user taught -> built-in file-name words -> learned audio look-alikes
    -> audio rules. `feats` is the dict from features.extract (or None)."""
    from . import features, learned
    stem = Path(path).stem
    store = store if store is not None else learned.get_store()
    a_cat, a_conf, note = rule_guess(feats)
    flags = [note] if note else []
    knn = store.predict_vec(features.vector(feats)) if feats else None
    cat, conf, kw, loop = classify_filename(stem)

    taught = store.predict_tokens(stem)
    if taught:
        t_cat, t_conf, tok = taught
        return Classification(t_cat, t_conf, "learned", tok, a_cat, a_conf, tuple(flags))
    if cat is None:
        if loop:
            base = knn[0] if knn and knn[1] >= 0.55 else a_cat
            if base in PERC_FAMILY:
                return Classification("Perc Loop", max(a_conf, 0.4), "audio", "", a_cat, a_conf, tuple(flags))
            if base in DRUM_FAMILY:
                return Classification("Drum Loop", max(a_conf, 0.4), "audio", "", a_cat, a_conf, tuple(flags))
            flags.append("loop in name but audio not rhythmic")
        if knn and knn[1] >= 0.55:
            return Classification(knn[0], knn[1], "knn", "", a_cat, a_conf, tuple(flags))
        return Classification(a_cat, round(a_conf, 2), "audio", "", a_cat, a_conf, tuple(flags))
    if loop and cat == "Drums":
        cat = "Drum Loop"
    elif loop and cat == "Percussion":
        cat = "Perc Loop"
    if a_conf >= 0.5 and _family(a_cat) in ("rhythm", "bass", "vocal") and _family(a_cat) != _family(cat):
        conf = min(conf, 0.55)
        flags.append(f"audio suggests {a_cat}")
    return Classification(cat, round(conf, 2), "filename", kw, a_cat, a_conf, tuple(flags))
