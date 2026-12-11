"""WAV loading without hard dependencies (soundfile used if installed)."""
import struct
from math import gcd
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

ANALYSIS_SR = 22050


def _read_wav_manual(path):
    raw = Path(path).read_bytes()
    if raw[:4] not in (b"RIFF",) or raw[8:12] != b"WAVE":
        raise ValueError("Not a RIFF/WAVE file (RF64/other formats need soundfile)")
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(raw):
        cid = raw[pos:pos + 4]
        size = struct.unpack("<I", raw[pos + 4:pos + 8])[0]
        body = pos + 8
        if cid == b"fmt ":
            tag, ch, sr, _, _, bits = struct.unpack("<HHIIHH", raw[body:body + 16])
            if tag == 0xFFFE and size >= 26:  # extensible
                tag = struct.unpack("<H", raw[body + 24:body + 26])[0]
            fmt = (tag, ch, sr, bits)
        elif cid == b"data":
            data = raw[body:body + min(size, len(raw) - body)]
            break
        pos = body + size + (size & 1)
    if fmt is None or data is None:
        raise ValueError("Missing fmt/data chunk")
    tag, ch, sr, bits = fmt
    if tag == 1:
        if bits == 8:
            x = (np.frombuffer(data, np.uint8).astype(np.float32) - 128) / 128
        elif bits == 16:
            n = len(data) // 2
            x = np.frombuffer(data[:n * 2], "<i2").astype(np.float32) / 32768
        elif bits == 24:
            n = len(data) // 3
            b = np.frombuffer(data[:n * 3], np.uint8).reshape(-1, 3)
            v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8)
                 | (b[:, 2].astype(np.int8).astype(np.int32) << 16))
            x = v.astype(np.float32) / 8388608
        elif bits == 32:
            n = len(data) // 4
            x = np.frombuffer(data[:n * 4], "<i4").astype(np.float32) / 2147483648
        else:
            raise ValueError(f"Unsupported PCM bit depth {bits}")
    elif tag == 3:
        dt = "<f4" if bits == 32 else "<f8"
        n = len(data) // (bits // 8)
        x = np.frombuffer(data[:n * (bits // 8)], dt).astype(np.float32)
    else:
        raise ValueError(f"Unsupported WAV format tag {tag}")
    x = x[: (len(x) // ch) * ch].reshape(-1, ch)
    return x, sr


def load_audio(path):
    """Return (data[n, ch] float32, samplerate)."""
    try:
        import soundfile as sf
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
        return data, sr
    except ImportError:
        pass
    except Exception:
        pass
    return _read_wav_manual(path)


def to_mono_analysis(data, sr, target=ANALYSIS_SR):
    y = data.mean(axis=1) if data.ndim == 2 else data
    if sr != target:
        g = gcd(int(sr), int(target))
        y = resample_poly(y, target // g, sr // g)
    return np.ascontiguousarray(y, dtype=np.float32)


def peak_db(data) -> float:
    p = float(np.max(np.abs(data))) if data.size else 0.0
    return -200.0 if p <= 1e-9 else 20 * np.log10(p)


def wav_info(path):
    """Header-only WAV info: frames, sr, channels, bits, is_float. Falls back to soundfile."""
    with open(path, "rb") as f:
        head = f.read(12)
        if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            fmt = None
            while True:
                h = f.read(8)
                if len(h) < 8:
                    break
                cid, size = h[:4], struct.unpack("<I", h[4:])[0]
                if cid == b"fmt ":
                    body = f.read(size + (size & 1))
                    tag, ch, sr, _, _, bits = struct.unpack("<HHIIHH", body[:16])
                    if tag == 0xFFFE and size >= 26:
                        tag = struct.unpack("<H", body[24:26])[0]
                    fmt = (tag, ch, sr, bits)
                elif cid == b"data":
                    import os
                    avail = os.path.getsize(path) - f.tell()
                    n = min(size, avail)
                    if fmt is None:
                        break
                    tag, ch, sr, bits = fmt
                    return dict(frames=n // (ch * bits // 8), sr=sr, channels=ch, bits=bits,
                                is_float=(tag == 3))
                else:
                    f.seek(size + (size & 1), 1)
    import soundfile as sf
    i = sf.info(str(path))
    return dict(frames=i.frames, sr=i.samplerate, channels=i.channels,
                bits=int(i.subtype.split("_")[-1]) if "_" in i.subtype and i.subtype.split("_")[-1].isdigit() else 32,
                is_float=i.subtype in ("FLOAT", "DOUBLE"))
