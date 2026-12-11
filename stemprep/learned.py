"""Learning from the user's corrections (stored locally in %APPDATA%\\StemPrep\\learned.json).

Two kinds of memory:
  * tokens  - words in file names ("kamanga", "sara", "tr12" ...) -> category the user chose
  * samples - audio feature vectors with the user's label, used by a k-nearest-neighbour vote
"""
import json
import re
from pathlib import Path

from . import features, paths

GENERIC = {"track", "audio", "stem", "stems", "mix", "final", "new", "wav", "bounce", "take", "comp", "edit",
           "copy", "master", "print", "dry", "wet", "raw", "file", "mono", "stereo", "left", "right", "st",
           "bus", "main", "export", "rendered", "render", "cubase", "logic", "pro", "tools"}
MAX_SAMPLES = 600


def tokens(stem):
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)
    out = []
    for t in re.split(r"[\W_]+", s.lower()):
        if len(t) >= 2 and not t.isdigit() and t not in GENERIC:
            out.append(re.sub(r"\d+$", "", t) or t)          # "kamanga2" -> "kamanga"
    return [t for t in dict.fromkeys(out) if len(t) >= 2]


class Store:
    def __init__(self, path=None):
        self.path = Path(path) if path else paths.app_data_dir() / "learned.json"
        self.data = {"version": 1, "tokens": {}, "samples": []}
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                self.data.update({k: d[k] for k in ("tokens", "samples") if k in d})
        except Exception:
            pass

    def save(self):
        try:
            self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    # ------------------------------------------------------------ learning
    def learn(self, name, category, feats=None, save=True):
        stem = Path(name).stem
        for t in tokens(stem):
            slot = self.data["tokens"].setdefault(t, {})
            slot[category] = slot.get(category, 0) + 1
        if feats:
            v = [round(x, 4) for x in features.vector(feats)]
            self.data["samples"] = [s for s in self.data["samples"] if s.get("name") != stem]
            self.data["samples"].append({"name": stem, "cat": category, "v": v})
            self.data["samples"] = self.data["samples"][-MAX_SAMPLES:]
        if save:
            self.save()

    def forget_all(self):
        self.data = {"version": 1, "tokens": {}, "samples": []}
        self.save()

    # ---------------------------------------------------------- prediction
    def predict_tokens(self, stem):
        best = None
        for t in tokens(stem):
            slot = self.data["tokens"].get(t)
            if not slot:
                continue
            tot = sum(slot.values())
            cat, n = max(slot.items(), key=lambda kv: kv[1])
            if n / tot >= 0.7 and (best is None or n > best[1]):
                best = (cat, n, n / tot, t)
        if best:
            return best[0], (0.92 if best[2] >= 0.85 else 0.78), best[3]
        return None

    def predict_vec(self, vec, k=5, max_dist=1.4):
        samples = self.data["samples"]
        if not samples:
            return None
        import math
        scored = sorted(((math.dist(vec, s["v"]), s["cat"]) for s in samples if len(s["v"]) == len(vec)))
        if not scored or scored[0][0] > max_dist:
            return None
        near = [x for x in scored[:k] if x[0] <= max_dist * 1.3]
        votes = {}
        for d, c in near:
            votes[c] = votes.get(c, 0.0) + 1.0 / (d + 0.1)
        cat = max(votes, key=votes.get)
        agree = votes[cat] / sum(votes.values())
        conf = 0.45 + 0.4 * agree * (1.0 - min(scored[0][0] / max_dist, 1.0) * 0.6)
        return cat, round(min(conf, 0.85), 2)


_store = None


def get_store():
    global _store
    if _store is None:
        _store = Store()
    return _store


def set_store(store):
    global _store
    _store = store
