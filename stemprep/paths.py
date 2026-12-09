"""Locations: Studio One default songs folder, app data, presets."""
import json
import os
import sys
import uuid
from pathlib import Path


def documents_folder() -> Path:
    """Real 'Documents' folder (follows OneDrive redirection on Windows)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                            ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]

            u = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")  # FOLDERID_Documents
            guid = GUID(u.time_low, u.time_mid, u.time_hi_version,
                        (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            fn = ctypes.windll.shell32.SHGetKnownFolderPath
            fn.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE,
                           ctypes.POINTER(ctypes.c_wchar_p)]
            ptr = ctypes.c_wchar_p()
            if fn(ctypes.byref(guid), 0, None, ctypes.byref(ptr)) == 0:
                p = ptr.value
                ctypes.windll.ole32.CoTaskMemFree(ctypes.cast(ptr, ctypes.c_void_p))
                if p:
                    return Path(p)
        except Exception:
            pass
    return Path.home() / "Documents"


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA")
    d = Path(base) / "StemPrep" if base else Path.home() / ".stemprep"
    d.mkdir(parents=True, exist_ok=True)
    return d


def presets_dir() -> Path:
    d = app_data_dir() / "presets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _settings_path() -> Path:
    return app_data_dir() / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(_settings_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(s: dict) -> None:
    _settings_path().write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")


def default_songs_folder() -> Path:
    """Studio One's default location: Documents/Studio One/Songs (user can override)."""
    override = load_settings().get("songs_folder")
    if override:
        return Path(override)
    return documents_folder() / "Studio One" / "Songs"
