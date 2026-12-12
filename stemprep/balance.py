"""Loudness-based rough-mix balance.

Every stem gets a target loudness relative to the lead vocal (the `balance_db` of its category in the
preset: kick/bass/drums strong, guitars/keys behind the voice, pads/strings further back). The
vocal anchor level is chosen so the whole mix lands on `mix_lufs`, then each fader is the gain
that moves the stem from its measured loudness to its target. Peaks are guarded so nothing clips.
"""
import math

from . import learned
from . import levels as lv_mod

LEAD_WORDS = {"lead", "main", "ld", "lv", "lead vocal"}


def _is_lead_name(stem):
    return any(t in LEAD_WORDS for t in learned.tokens(stem))


def compute(tracks, preset, category_info):
    """Sets fader_db / clip_gain_db / notes on every track (notes are appended by the caller)."""
    cfg = preset["levels"]
    target = float(cfg.get("mix_lufs", -20.0))
    max_fader = float(cfg.get("max_fader_db", 6.0))
    ceiling = float(cfg.get("peak_ceiling_db", -3.0))
    backing = float(cfg.get("backing_vocal_db", -6.0))

    active = [t for t in tracks if not t.error and t.lufs > -90 and t.peak_db > -90]
    for t in tracks:
        t.fader_db, t.clip_gain_db, t.notes = 0.0, 0.0, []
        if t not in active and not t.error:
            t.notes.append("silent file")

    rel = {id(t): float(category_info(preset, t.category).get("balance_db", -10.0)) for t in active}
    vocals = [t for t in active if t.category == "Vocal"]
    if len(vocals) > 1:
        leads = [t for t in vocals if _is_lead_name(t.file.rsplit(".", 1)[0])] or vocals
        lead = max(leads, key=lambda t: t.lufs)
        for t in vocals:
            if t is not lead:
                rel[id(t)] += backing
    if not active:
        return None
    anchor = target - 10 * math.log10(sum(10 ** (r / 10.0) for r in rel.values()))
    for t in active:
        gain = anchor + rel[id(t)] - t.lufs
        if t.peak_db + gain > ceiling:
            gain = ceiling - t.peak_db
            t.notes.append("peak-limited")
        fader = max(-60.0, min(max_fader, gain))
        extra = gain - fader
        t.fader_db, t.clip_gain_db = round(fader, 1), (round(extra, 1) if extra > 0.05 else 0.0)
        if t.clip_gain_db:
            t.notes.append(f"too quiet: needs {t.clip_gain_db:+.1f} dB clip gain")
    return round(anchor, 1)


def mix_lufs_estimate(tracks):
    """Energy-sum estimate of the loudness of the whole mix (uncorrelated stems)."""
    e = [10 ** ((t.lufs + t.fader_db) / 10.0) for t in tracks if not t.error and t.lufs > -90]
    return round(10 * math.log10(sum(e)), 1) if e else None
