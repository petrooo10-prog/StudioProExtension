import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from synth import *

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
bpm = int(sys.argv[2]) if len(sys.argv) > 2 else 93
write_wav(out / "Kick.wav", kick(bpm))
write_wav(out / "hats_loop.wav", hats(bpm) * 0.5)
write_wav(out / "Bass DI.wav", bassline(bpm), bits=24)
write_wav(out / "Lead Vox 1.wav", tone([220, 261.63], amp=0.08))
write_wav(out / "Lead Vox 2.wav", tone([220, 329.63], amp=0.2))
write_wav(out / "Gtr_acoustic.wav", tone([110, 164.81, 220, 261.63, 329.63], amp=0.3))
write_wav(out / "track_07.wav", bassline(bpm, notes=(55, 55, 65.41, 49.0)) * 0.8)
