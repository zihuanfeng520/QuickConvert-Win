"""User configuration and runtime path resolution (zero hardcoded local paths)."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List

from .rules import CATEGORIES
from .version import APP_NAME


def get_app_dir() -> Path:
    """Return the root installation directory containing executables and assets."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_resource_dir() -> Path:
    """Return directory containing bundled read-only assets."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass = Path(getattr(sys, "_MEIPASS"))
        if (meipass / "assets").exists():
            return meipass
    return get_app_dir()


def get_user_data_dir() -> Path:
    """Return per-user writable data directory (%APPDATA%\\QuickConvert)."""
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_settings_path() -> Path:
    return get_user_data_dir() / "settings.json"


def get_menu_rules_ini_path() -> Path:
    return get_user_data_dir() / "menu_rules.ini"


def get_app_icon_path() -> Path:
    for candidate in (
        get_app_dir() / "assets" / "app_icon.ico",
        get_resource_dir() / "assets" / "app_icon.ico",
    ):
        if candidate.exists():
            return candidate
    return get_app_dir() / "assets" / "app_icon.ico"


@dataclass
class AppSettings:
    enabled_categories: List[str] = field(default_factory=lambda: [c.id for c in CATEGORIES])
    menu_style: str = "scheme2"        # "scheme2" (1-click favorite + hover submenu) or "scheme1" (single hover submenu)
    jpg_quality: int = 92
    webp_quality: int = 85
    mp3_bitrate: str = "320k"
    video_crf_small: int = 28
    pdf_dpi: int = 200
    auto_close_toast: bool = True
    toast_close_seconds: int = 4
    libreoffice_path: str = ""
    check_updates_on_launch: bool = True
    skipped_update_version: str = ""

    def save(self) -> None:
        path = get_settings_path()
        path.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @classmethod
    def load(cls) -> "AppSettings":
        path = get_settings_path()
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            valid_fields = cls.__dataclass_fields__.keys()
            filtered = {k: v for k, v in raw.items() if k in valid_fields}
            return cls(**filtered)
        except Exception:
            return cls()
