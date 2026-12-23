"""Windows per-user autostart helper using HKCU\\...\\CurrentVersion\\Run."""

from __future__ import annotations

import sys
from pathlib import Path

from miku_desktop.paths import get_base_dir

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "MikuDesktop"


def build_startup_command() -> str:
    """Build the command line that launches Miku Desktop silently on login."""
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        # sys.argv[0] resolves to the real .exe path in both PyInstaller and Nuitka onefile
        return f'"{Path(sys.argv[0]).resolve()}"'

    base_dir = get_base_dir()
    main_script = (base_dir / "main.py").resolve()
    venv_pythonw = base_dir / ".venv" / "Scripts" / "pythonw.exe"
    if venv_pythonw.exists():
        exe = venv_pythonw.resolve()
    else:
        py_dir = Path(sys.executable).resolve().parent
        sibling_pythonw = py_dir / "pythonw.exe"
        exe = sibling_pythonw if sibling_pythonw.exists() else Path(sys.executable).resolve()

    return f'"{exe}" "{main_script}"'


def is_autostart_enabled(value_name: str = RUN_VALUE_NAME) -> bool:
    """Return True if the HKCU Run entry currently exists."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return bool(str(val).strip())
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_autostart_enabled(enabled: bool, value_name: str = RUN_VALUE_NAME) -> bool:
    """Add or remove Miku Desktop from Windows per-user autostart.

    Returns True if the operation succeeded (or is a no-op off Windows).
    """
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY_PATH,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, build_startup_command())
            else:
                try:
                    winreg.DeleteValue(key, value_name)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
