"""Triad (major/minor) chord detection on the session's beat grid, from the whole mix.

All tracks are summed (energy domain, rough-mix gains, harmonic part only), so the result does not
depend on any single stem or on track labels. Limits: major/minor triads only (7ths/sus/dim are
reported as the nearest triad); modal/maqam music can map to unexpected triads -- set the key
yourself and the detector will favour chords of that key.
"""
import numpy as np

from . import key as keymod

NOTES = keymod.NOTES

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
    if len(parts) != 2 or parts[0] not in NOTES or parts[1].lower() not in ("major", "minor"):
        return None
    return NOTES.index(parts[0]), parts[1].lower()


def detect(tracks, bpm, key_str="", resolution_beats=4, switch_penalty=0.22, key_weight=0.05,
           tuning_cents=None):
    """Return list of dict(start, length [beats], root [0-11], quality 'maj'|'min').
    key_weight: bonus for chords that belong to the key (raise it when the user fixed the key)."""
    mix, low, hop = keymod.mix_fine(tracks)
    if mix is None or bpm <= 0 or mix.sum() <= 0:
        return []
    tune = keymod.estimate_tuning(mix.sum(0)) if tuning_cents is None else tuning_cents
    allc = np.sqrt(keymod.fold(mix, tune))
    bassc = np.sqrt(keymod.fold(low, tune))
    seg_s = resolution_beats * 60.0 / bpm
    total = (len(allc) - 1) * hop + 0.37
    nseg = int(np.ceil(total / seg_s - 0.25))
    if nseg < 1:
        return []
    key = parse_key(key_str)
    dia = _DIATONIC.get(key[1], set()) if key else set()
    emis = np.zeros((nseg, 25))
    loud = allc.sum(1)
    floor = loud.max() * 0.03
    for k in range(nseg):
        a = int(k * seg_s / hop)
        b = max(int((k + 1) * seg_s / hop), a + 1)
        c = allc[a:b].sum(0)
        if allc[a:b].sum() < floor * (b - a):
            emis[k, 24] = 0.5
            continue
        c = c / np.linalg.norm(c)
        bc = bassc[a:b].sum(0)
        bc = bc / bc.sum() if bc.sum() > 1e-9 else None
        for i, (r, q, v) in enumerate(_T):
            s = float(c @ v)
            if bc is not None:
                s += 0.35 * bc[r]
            if key and ((r - key[0]) % 12, q) in dia:
                s += key_weight
            emis[k, i] = s
        emis[k, 24] = 0.2
    dp = emis[0].copy()
    back = np.zeros((nseg, 25), dtype=int)
    for k in range(1, nseg):
        bp = int(np.argmax(dp))
        new = np.empty(25)
        for s in range(25):
            if dp[s] >= dp[bp] - switch_penalty:
                new[s], back[k, s] = dp[s], s
            else:
                new[s], back[k, s] = dp[bp] - switch_penalty, bp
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
    """If the key and its runner-up are relative major/minor, let the chord sequence decide."""
    a, b = parse_key(key.get("key", "")), parse_key(key.get("runner_up", ""))
    if not a or not b or not events:
        return key
    if not ((a[1] != b[1]) and ((a[0] - b[0]) % 12 in (3, 9))):
        return key
    total = sum(e["length"] for e in events)

    def score(k):
        tonic, mode = k
        q = "maj" if mode == "major" else "min"
        sc = sum(e["length"] for e in events if e["root"] == tonic and e["quality"] == q) / total
        sc += 0.5 * (events[0]["root"] == tonic and events[0]["quality"] == q)
        sc += 0.5 * (events[-1]["root"] == tonic and events[-1]["quality"] == q)
        return sc

    if score(b) > score(a) + 0.15:
        return dict(key=key["runner_up"], confidence=key.get("confidence", 0), runner_up=key["key"],
                    refined=True)
    return key
