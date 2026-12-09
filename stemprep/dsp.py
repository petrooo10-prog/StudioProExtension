import numpy as np


def stft_mag(y, n_fft, hop, block=4096):
    """Magnitude STFT, frames x bins (float32). Frame i covers samples [i*hop, i*hop+n_fft)."""
    if len(y) < n_fft:
        y = np.pad(y, (0, n_fft - len(y)))
    win = np.hanning(n_fft).astype(np.float32)
    view = np.lib.stride_tricks.sliding_window_view(y, n_fft)[::hop]
    out = np.empty((view.shape[0], n_fft // 2 + 1), dtype=np.float32)
    for i in range(0, view.shape[0], block):
        out[i:i + block] = np.abs(np.fft.rfft(view[i:i + block] * win, axis=1))
    return out
