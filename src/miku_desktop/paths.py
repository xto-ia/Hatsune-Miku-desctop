"""Resource and configuration path helpers (PyInstaller-ready)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "MikuDesktop"


def get_base_dir() -> Path:
    """Return project root, PyInstaller _MEIPASS, or Nuitka bundle directory."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    if "__compiled__" in globals():
        # In Nuitka standalone/onefile, miku_desktop/ sits directly in the bundle root
        return Path(__file__).resolve().parents[1]
    # src/miku_desktop/paths.py -> project root is 3 levels up
    return Path(__file__).resolve().parents[2]


def get_resource_path(*parts: str) -> Path:
    """Resolve a path inside the project/bundle root."""
    return get_base_dir().joinpath(*parts)


def get_assets_dir() -> Path:
    """Return path to the assets directory."""
    return get_resource_path("assets")


def get_sprites_dir() -> Path:
    """Return path to sprites directory."""
    return get_assets_dir() / "sprites"


def get_audio_dir() -> Path:
    """Return path to audio directory."""
    return get_assets_dir() / "audio"


def get_icons_dir() -> Path:
    """Return path to icons directory."""
    return get_assets_dir() / "icons"


def get_ui_dir() -> Path:
    """Return path to UI media directory."""
    return get_assets_dir() / "ui"


def get_fonts_dir() -> Path:
    """Return path to fonts directory."""
    return get_assets_dir() / "fonts"


def get_config_path() -> Path:
    """Return persistent user config.json path under %APPDATA% (with fallback)."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / APP_NAME / "config.json"
    return Path.home() / f".{APP_NAME.lower()}" / "config.json"
