"""Triad (major/minor) chord detection on the session's beat grid.

Input: per-track chroma timelines (from key.chroma_timeline). Output: chord events measured in
beats from time 0 (same unit Studio One's Chord track uses). Limits: major/minor triads only;
7ths/sus/dim are reported as the nearest triad. Accuracy depends on harmonic stems being clean.
"""
import numpy as np

from .classify import RHYTHM

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
WEIGHTS = {"Bass": 1.0, "Vocal": 0.35, "Other": 0.5}      # everything else harmonic = 1.0
SKIP = RHYTHM | {"FX"}

# triad templates (root, third, fifth)
_T = []
for q, third in (("maj", 4), ("min", 3)):
    for r in range(12):
        v = np.zeros(12)
        v[r], v[(r + third) % 12], v[(r + 7) % 12] = 1.0, 0.8, 0.85
        _T.append((r, q, v / np.linalg.norm(v)))

_DIATONIC = {
    "major": {(0, "maj"), (5, "maj"), (7, "maj"), (2, "min"), (4, "min"), (9, "min")},
    "minor": {(0, "min"), (5, "min"), (7, "min"), (7, "maj"), (3, "maj"), (8, "maj"), (10, "maj")},
}


def parse_key(key_str):
    """'A minor' -> (9, 'minor'); '' -> None."""
    if not key_str:
        return None
    parts = key_str.strip().split()
    if len(parts) != 2 or parts[0] not in NOTES:
        return None
    return NOTES.index(parts[0]), parts[1].lower()


def _combine(tracks):
    """Weighted sum of chroma timelines -> (all[T,12], bass[T,12] or None, hop_s)."""
    allc, bass, hop = None, None, None
    for t in tracks:
        c = getattr(t, "chroma_t", None)
        if c is None or t.category in SKIP:
            continue
        hop = t.chroma_hop
        w = WEIGHTS.get(t.category, 1.0)
        e = c / (c.sum(1, keepdims=True) + 1e-9)            # per-frame normalisation
        loud = (c.sum(1) > c.sum(1).max() * 0.02)[:, None]   # ignore near-silent frames
        e = e * loud
        for dst_name, ok in (("all", True), ("bass", t.category == "Bass")):
            if not ok:
                continue
            cur = allc if dst_name == "all" else bass
            n = max(len(e), 0 if cur is None else len(cur))
            buf = np.zeros((n, 12))
            if cur is not None:
                buf[: len(cur)] += cur
            buf[: len(e)] += e * w
            if dst_name == "all":
                allc = buf
            else:
                bass = buf
    return allc, bass, hop


def detect(tracks, bpm, key_str="", resolution_beats=4, switch_penalty=0.22):
    """Return list of dict(start, length [beats], root [0-11], quality 'maj'|'min')."""
    allc, bass, hop = _combine(tracks)
    if allc is None or bpm <= 0:
        return []
    beat = 60.0 / bpm
    seg_s = resolution_beats * beat
    total = (len(allc) - 1) * hop + 0.37          # last frame also covers an FFT window
    nseg = int(np.ceil(total / seg_s - 0.25))
    if nseg < 1:
        return []
    key = parse_key(key_str)
    dia = _DIATONIC.get(key[1], set()) if key else set()
    emis = np.zeros((nseg, 25))
    for k in range(nseg):
        a, b = int(k * seg_s / hop), max(int((k + 1) * seg_s / hop), int(k * seg_s / hop) + 1)
        c = allc[a:b].sum(0)
        if c.sum() < 1e-6:
            emis[k, 24] = 0.5
            continue
        c = c / np.linalg.norm(c)
        bc = None
        if bass is not None and b <= len(bass) and bass[a:b].sum() > 1e-6:
            bc = bass[a:b].sum(0)
            bc = bc / bc.sum()
        for i, (r, q, v) in enumerate(_T):
            s = float(c @ v)
            if bc is not None:
                s += 0.35 * bc[r]
            if key and ((r - key[0]) % 12, q) in dia:
                s += 0.05
            emis[k, i] = s
        emis[k, 24] = 0.2
    # Viterbi with a penalty for changing chord
    dp = emis[0].copy()
    back = np.zeros((nseg, 25), dtype=int)
    for k in range(1, nseg):
        stay = dp
        best_prev = int(np.argmax(dp))
        new = np.empty(25)
        for s in range(25):
            if stay[s] >= dp[best_prev] - switch_penalty:
                new[s], back[k, s] = stay[s], s
            else:
                new[s], back[k, s] = dp[best_prev] - switch_penalty, best_prev
        dp = new + emis[k]
    path = [int(np.argmax(dp))]
    for k in range(nseg - 1, 0, -1):
        path.append(back[k, path[-1]])
    path.reverse()
    events, cur = [], None
    for k, s in enumerate(path):
        if cur and cur["state"] == s:
            cur["length"] += resolution_beats
            continue
        cur = dict(state=s, start=k * resolution_beats, length=resolution_beats)
        events.append(cur)
    out = []
    for e in events:
        if e["state"] == 24:
            continue
        r, q, _ = _T[e["state"]]
        out.append(dict(start=float(e["start"]), length=float(e["length"]), root=r, quality=q))
    return out


def name(ev):
    return NOTES[ev["root"]] + ("m" if ev["quality"] == "min" else "")


def refine_key(key, events):
    """key: dict from keymod.estimate_key. If runner-up is the relative major/minor, let the chord
    sequence decide (tonic chord at start/end and its total duration). Returns a (possibly new) dict."""
    a, b = parse_key(key.get("key", "")), parse_key(key.get("runner_up", ""))
    if not a or not b or not events:
        return key
    rel = (a[1] != b[1]) and ((a[0] - b[0]) % 12 in (3, 9))
    if not rel:
        return key

    def score(k):
        tonic, mode = k
        q = "maj" if mode == "major" else "min"
        sc = 0.0
        total = sum(e["length"] for e in events)
        for e in events:
            if e["root"] == tonic and e["quality"] == q:
                sc += e["length"] / total
        if events[0]["root"] == tonic and events[0]["quality"] == q:
            sc += 0.5
        if events[-1]["root"] == tonic and events[-1]["quality"] == q:
            sc += 0.5
        return sc

    if score(b) > score(a) + 0.15:
        return dict(key=key["runner_up"], confidence=key.get("confidence", 0), runner_up=key["key"],
                    refined=True)
    return key
