"""Bundled display font loader.

The page titles use a Kai (楷书) display face.  The bundled file is a renamed,
glyph-subset version of LXGW WenKai (SIL OFL 1.1) so the application looks the
same on machines that do not have a Chinese Kai font installed.  The subset
covers every character currently used by the UI sources; anything new falls
back to the system CJK face instead of breaking the layout.

Loading needs to happen before Tk enumerates families:
* Windows: AddFontResourceExW with FR_PRIVATE (process-local, no install)
* Linux/X11: fontconfig's FcConfigAppFontAddFile (what Tk 8.6 Xft uses)
* macOS: fall back to a system Kai face (Kaiti SC / STKaiti)
"""
from __future__ import annotations

import ctypes
import platform
import sys
from pathlib import Path

DISPLAY_FAMILY = "Pulses Kai Display"
FONT_FILENAME = "PulsesKaiDisplay-Regular.ttf"
_ATTEMPTED = False
_LOADED = False


def display_font_path() -> Path | None:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "fonts" / FONT_FILENAME)
    candidates.append(Path(__file__).resolve().parent.parent / "assets" / "fonts" / FONT_FILENAME)
    candidates.append(Path.cwd() / "assets" / "fonts" / FONT_FILENAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _register_windows(path: Path) -> bool:
    try:
        from ctypes import wintypes

        gdi32 = ctypes.WinDLL("gdi32")
        gdi32.AddFontResourceExW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
        gdi32.AddFontResourceExW.restype = ctypes.c_int
        added = gdi32.AddFontResourceExW(str(path), 0x10, None)  # FR_PRIVATE
        if not added:
            return False
        # Tell Tk and other windows that the font list changed.  Timeout avoids
        # hanging the UI while a busy window is being painted.
        try:
            user32 = ctypes.WinDLL("user32")
            user32.SendMessageTimeoutW.argtypes = [
                wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
            ]
            result = ctypes.c_size_t()
            user32.SendMessageTimeoutW(0xFFFF, 0x001D, 0, 0, 0x2, 100, ctypes.byref(result))
        except Exception:
            pass
        return True
    except Exception:
        return False


def _register_linux(path: Path) -> bool:
    try:
        fontconfig = ctypes.CDLL("libfontconfig.so.1")
        fontconfig.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        fontconfig.FcConfigAppFontAddFile.restype = ctypes.c_int
        return bool(fontconfig.FcConfigAppFontAddFile(None, str(path).encode()))
    except Exception:
        return False


def register_bundled_display_font() -> bool:
    """Register the bundled font once; never raise into UI startup."""
    global _ATTEMPTED, _LOADED
    if _ATTEMPTED:
        return _LOADED
    _ATTEMPTED = True
    path = display_font_path()
    if path is None:
        return False
    system = platform.system()
    if system == "Windows":
        _LOADED = _register_windows(path)
    elif system == "Linux":
        _LOADED = _register_linux(path)
    else:
        _LOADED = False
    return _LOADED
