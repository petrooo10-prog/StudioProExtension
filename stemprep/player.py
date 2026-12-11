"""Track preview playback with seeking, using only the standard library (winsound, Windows).

winsound cannot play from memory asynchronously, so each (re)start writes the audio from the
requested position to a small temp WAV and plays that file. Previews are mono 16-bit, at most
44.1 kHz, optionally normalised so quiet stems are audible.
"""
import os
import tempfile
import time
import wave
from collections import OrderedDict
from math import gcd

import numpy as np
from scipy.signal import resample_poly

from . import audio_io

try:
    import winsound
except ImportError:                       # not Windows: preview disabled
    winsound = None

PREVIEW_MAX_SR = 44100
CACHE_SIZE = 3


def to_preview(data, sr):
    """-> (mono float32, sr, peak)."""
    mono = data.mean(axis=1) if data.ndim == 2 and data.shape[1] > 1 else np.asarray(data).reshape(-1)
    if sr > PREVIEW_MAX_SR:
        g = gcd(int(sr), PREVIEW_MAX_SR)
        mono = resample_poly(mono, PREVIEW_MAX_SR // g, int(sr) // g)
        sr = PREVIEW_MAX_SR
    mono = np.ascontiguousarray(mono, dtype=np.float32)
    return mono, int(sr), float(np.max(np.abs(mono))) if mono.size else 0.0


def write_preview_wav(path, samples, sr, gain=1.0):
    pcm = (np.clip(samples * gain, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


class Player:
    available = winsound is not None

    def __init__(self):
        self._cache = OrderedDict()           # path -> (mono, sr, peak)
        self.playing = False
        self.path = None
        self._start = 0.0
        self._len = 0.0
        self._t0 = 0.0
        self._tmp = None
        self._n = 0

    # ---------------------------------------------------------------- data
    def is_ready(self, path):
        return path in self._cache

    def prepare(self, path):
        """Decode once (call from a worker thread). Keeps the last few tracks in memory."""
        if path in self._cache:
            self._cache.move_to_end(path)
            return
        data, sr = audio_io.load_audio(path)
        self._cache[path] = to_preview(data, sr)
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)

    # ------------------------------------------------------------ transport
    def play(self, path, start_s, normalize=True):
        """Start playing `path` from `start_s`. Returns False if there is nothing left to play."""
        if not self.available:
            return False
        mono, sr, peak = self._cache[path]
        i = max(0, int(start_s * sr))
        seg = mono[i:]
        if len(seg) < int(0.05 * sr):
            self.stop()
            return False
        gain = (0.89 / peak) if (normalize and peak > 1e-6) else 1.0
        self._silence()
        self._n += 1
        tmp = os.path.join(tempfile.gettempdir(), f"stemprep_preview_{os.getpid()}_{self._n}.wav")
        write_preview_wav(tmp, seg, sr, gain)
        self._tmp = tmp
        winsound.PlaySound(tmp, winsound.SND_FILENAME | winsound.SND_ASYNC)
        self.path, self._start, self._len = path, float(start_s), len(seg) / sr
        self._t0 = time.perf_counter()
        self.playing = True
        return True

    def position(self):
        """Current position in seconds (the start position when stopped)."""
        if not self.playing:
            return self._start
        el = time.perf_counter() - self._t0
        if el >= self._len:
            self.playing = False
            self._start += self._len
            return self._start
        return self._start + el

    def stop(self):
        """Stop and return the position where playback stopped."""
        pos = self.position() if self.playing else self._start
        self._silence()
        self.playing = False
        self._start = pos
        return pos

    def _silence(self):
        if winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        if self._tmp:
            try:
                os.remove(self._tmp)
            except OSError:
                pass
            self._tmp = None

    def close(self):
        self.stop()
