"""Integration tests for SoundManager volume, mute, and missing-file safety."""

from __future__ import annotations

from pathlib import Path

from miku_desktop.audio.sound_manager import SoundManager


def test_sound_manager_respects_mute_and_volume(qapp, temp_assets_dir: Path) -> None:
    sm = SoundManager(temp_assets_dir / "audio", volume=0.5, muted=False)
    assert sm.play("greet") is True
    assert sm.last_played is not None
    assert sm.last_played.exists()

    sm.set_muted(True)
    assert sm.play("greet") is False

    sm.set_muted(False)
    sm.set_volume(0.0)
    assert sm.play("greet") is False


def test_sound_manager_handles_missing_event_and_missing_dir(qapp, tmp_path: Path) -> None:
    sm = SoundManager(tmp_path / "nonexistent")
    assert sm.play("greet") is False
    assert sm.play("unknown_event") is False
