"""Root launcher for Hatsune Miku Desktop Mascot.

Can be launched via double-click, `python main.py`, or `Start Miku.bat`.
Automatically adds `src/` to sys.path and delegates to `.venv` if launched
with the system Python where PySide6 is not installed.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"


def _ensure_venv_if_needed() -> None:
    """If PySide6 is missing in current interpreter, relaunch via .venv/Scripts/pythonw.exe."""
    try:
        import PySide6  # noqa: F401
        return
    except ImportError:
        pass

    for exe_name in ("pythonw.exe", "python.exe"):
        venv_python = ROOT_DIR / ".venv" / "Scripts" / exe_name
        if venv_python.exists():
            subprocess.Popen([str(venv_python), str(Path(__file__).resolve()), *sys.argv[1:]], cwd=str(ROOT_DIR))
            raise SystemExit(0)

    raise SystemExit(
        "PySide6 не знайдено. Спочатку встановіть залежності:\n"
        "  .venv\\Scripts\\pip.exe install -r requirements.txt"
    )


def main() -> int:
    _ensure_venv_if_needed()
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))
    from miku_desktop.main import main as run_app

    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
