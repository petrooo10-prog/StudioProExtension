"""Rough-mix fader calculation (fader only; clip gain is suggested, never applied here)."""
from dataclasses import dataclass


@dataclass
class FaderResult:
    fader_db: float
    clip_gain_db: float      # extra gain needed beyond what the fader can do (0 if none)
    resulting_peak_db: float
    note: str = ""


def compute_fader(peak_db, target_db, min_target=-12.0, max_target=-6.0,
                  max_fader=6.0, min_fader=-60.0) -> FaderResult:
    if peak_db <= -90:
        return FaderResult(0.0, 0.0, peak_db, "silent file")
    target = max(min_target, min(max_target, target_db))
    needed = target - peak_db
    fader = max(min_fader, min(max_fader, needed))
    extra = needed - fader
    note = ""
    if extra > 0.05:
        note = f"too quiet: needs {extra:+.1f} dB clip gain"
    elif extra < -0.05:
        note = f"too loud for fader range ({extra:+.1f} dB)"
    return FaderResult(round(fader, 1), round(extra, 1), round(peak_db + fader, 1), note)
