"""Windows 10/11 DWM visual integration (dark title bar, rounded corners, system theme detection)."""
from __future__ import annotations

import ctypes
import winreg


def is_system_dark_mode() -> bool:
    """Read Windows AppsUseLightTheme; defaults to True (Dark) if unavailable."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return int(val) == 0
    except OSError:
        return True


def apply_window_dwm_style(hwnd: int, dark: bool = True, rounded: bool = True) -> None:
    """Apply authentic Windows 11/10 dark title bar and rounded corners safely."""
    try:
        dwmapi = ctypes.windll.dwmapi
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win10 2004+ & Win11)
        val = ctypes.c_int(1 if dark else 0)
        dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(20),
            ctypes.byref(val),
            ctypes.sizeof(val),
        )
        if rounded:
            # DWMWA_WINDOW_CORNER_PREFERENCE = 33, DWMWCP_ROUND = 2
            pref = ctypes.c_int(2)
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(33),
                ctypes.byref(pref),
                ctypes.sizeof(pref),
            )
    except Exception:
        pass
