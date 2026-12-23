"""Persistent application configuration with validation and JSON storage."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from miku_desktop.paths import get_config_path

MIN_SCALE = 0.5
MAX_SCALE = 2.0
MIN_VOLUME = 0.0
MAX_VOLUME = 1.0
MIN_ZONE_PCT = 5
MAX_ZONE_PCT = 100
DEFAULT_ZONE_PCT = 25
MIN_DANCE_VOLUME_THRESHOLD = 0
MAX_DANCE_VOLUME_THRESHOLD = 100
DEFAULT_DANCE_VOLUME_THRESHOLD = 25


def clamp(value: float, lo: float, hi: float) -> float:
    """Clamp numeric value into [lo, hi]."""
    return max(lo, min(hi, float(value)))


@dataclass
class AppConfig:
    """User-configurable settings persisted in JSON."""

    enabled: bool = True
    scale: float = 1.0
    volume: float = 0.7
    muted: bool = False
    sit_only_mode: bool = False
    dance_enabled: bool = True
    dance_volume_threshold: int = DEFAULT_DANCE_VOLUME_THRESHOLD
    autostart: bool = False
    zone_full_screen: bool = False
    zone_left_enabled: bool = True
    zone_right_enabled: bool = True
    zone_left_pct: int = DEFAULT_ZONE_PCT
    zone_right_pct: int = DEFAULT_ZONE_PCT
    last_x: int | None = None
    last_y: int | None = None

    def __post_init__(self) -> None:
        self.enabled = bool(self.enabled)
        self.scale = round(clamp(self.scale, MIN_SCALE, MAX_SCALE), 2)
        self.volume = round(clamp(self.volume, MIN_VOLUME, MAX_VOLUME), 2)
        self.muted = bool(self.muted)
        self.sit_only_mode = bool(self.sit_only_mode)
        self.dance_enabled = bool(self.dance_enabled)
        self.dance_volume_threshold = int(
            round(clamp(self.dance_volume_threshold, MIN_DANCE_VOLUME_THRESHOLD, MAX_DANCE_VOLUME_THRESHOLD))
        )
        self.autostart = bool(self.autostart)
        self.zone_full_screen = bool(self.zone_full_screen)
        self.zone_left_enabled = bool(self.zone_left_enabled)
        self.zone_right_enabled = bool(self.zone_right_enabled)
        self.zone_left_pct = int(round(clamp(self.zone_left_pct, MIN_ZONE_PCT, MAX_ZONE_PCT)))
        self.zone_right_pct = int(round(clamp(self.zone_right_pct, MIN_ZONE_PCT, MAX_ZONE_PCT)))

        # Auto-enable full-screen zone mode if both zones are disabled or they overlap
        if not self.zone_full_screen:
            both_disabled = not self.zone_left_enabled and not self.zone_right_enabled
            overlapping = (
                self.zone_left_enabled
                and self.zone_right_enabled
                and (self.zone_left_pct + self.zone_right_pct) >= 100
            )
            single_full = (
                (self.zone_left_enabled and self.zone_left_pct >= 100)
                or (self.zone_right_enabled and self.zone_right_pct >= 100)
            )
            if both_disabled or overlapping or single_full:
                self.zone_full_screen = True

        if self.last_x is not None:
            self.last_x = int(self.last_x)
        if self.last_y is not None:
            self.last_y = int(self.last_y)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        if not isinstance(data, dict):
            return cls()
        allowed = {
            "enabled",
            "scale",
            "volume",
            "muted",
            "sit_only_mode",
            "dance_enabled",
            "dance_volume_threshold",
            "autostart",
            "zone_full_screen",
            "zone_left_enabled",
            "zone_right_enabled",
            "zone_left_pct",
            "zone_right_pct",
            "last_x",
            "last_y",
        }
        filtered: dict[str, Any] = {}
        for key in allowed:
            if key in data:
                filtered[key] = data[key]
        try:
            return cls(**filtered)
        except (TypeError, ValueError):
            return cls()


def load_config(path: Path | None = None) -> AppConfig:
    """Load AppConfig from JSON file, falling back cleanly to defaults."""
    cfg_path = path or get_config_path()
    if not cfg_path.exists():
        return AppConfig()
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        return AppConfig.from_dict(raw)
    except (OSError, json.JSONDecodeError, ValueError):
        return AppConfig()


def save_config(config: AppConfig, path: Path | None = None) -> Path:
    """Persist AppConfig atomically to JSON file."""
    cfg_path = path or get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = cfg_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(config.to_dict(), indent=2), encoding="utf-8")
    tmp_path.replace(cfg_path)
    return cfg_path
