"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path
import pytest

from miku_desktop.core.geometry import Rect
from tools.generate_placeholders import generate_placeholder_assets


@pytest.fixture
def work_area() -> Rect:
    """Standard 1920x1080 screen with 40px bottom taskbar."""
    return Rect(left=0, top=0, right=1920, bottom=1040)


@pytest.fixture
def temp_assets_dir(tmp_path: Path) -> Path:
    """Generate lightweight placeholder sprites and WAVs in a temp directory."""
    assets = tmp_path / "assets"
    generate_placeholder_assets(assets, frame_size=64)
    return assets
