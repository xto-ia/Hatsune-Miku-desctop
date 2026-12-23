"""Unit tests for configuration persistence and validation."""

from __future__ import annotations

from pathlib import Path

from miku_desktop.config import AppConfig, load_config, save_config


def test_default_config_values() -> None:
    cfg = AppConfig()
    assert cfg.enabled is True
    assert cfg.scale == 1.0
    assert cfg.volume == 0.7
    assert cfg.muted is False
    assert cfg.sit_only_mode is False
    assert cfg.dance_enabled is True
    assert cfg.dance_volume_threshold == 25
    assert cfg.autostart is False
    assert cfg.zone_full_screen is False
    assert cfg.zone_left_enabled is True
    assert cfg.zone_right_enabled is True
    assert cfg.zone_left_pct == 25
    assert cfg.zone_right_pct == 25
    assert cfg.last_x is None
    assert cfg.last_y is None


def test_config_clamps_out_of_range_values() -> None:
    cfg = AppConfig(scale=5.0, volume=-0.5, dance_volume_threshold=150)
    assert cfg.scale == 2.0
    assert cfg.volume == 0.0
    assert cfg.dance_volume_threshold == 100

    cfg_low = AppConfig(scale=0.1, volume=3.0, dance_volume_threshold=-20)
    assert cfg_low.scale == 0.5
    assert cfg_low.volume == 1.0
    assert cfg_low.dance_volume_threshold == 0


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "subdir" / "config.json"
    original = AppConfig(
        enabled=False,
        scale=1.35,
        volume=0.45,
        muted=True,
        sit_only_mode=True,
        dance_enabled=False,
        dance_volume_threshold=62,
        last_x=320,
        last_y=880,
    )
    save_config(original, cfg_path)
    loaded = load_config(cfg_path)
    assert loaded == original


def test_load_corrupted_json_returns_defaults(tmp_path: Path) -> None:
    cfg_path = tmp_path / "broken.json"
    cfg_path.write_text("{not valid json", encoding="utf-8")
    loaded = load_config(cfg_path)
    assert loaded == AppConfig()


def test_load_missing_file_returns_defaults(tmp_path: Path) -> None:
    loaded = load_config(tmp_path / "does_not_exist.json")
    assert loaded == AppConfig()
