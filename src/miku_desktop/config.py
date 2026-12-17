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
    last_x: int | None = None
    last_y: int | None = None

    def __post_init__(self) -> None:
        self.enabled = bool(self.enabled)
        self.scale = round(clamp(self.scale, MIN_SCALE, MAX_SCALE), 2)
        self.volume = round(clamp(self.volume, MIN_VOLUME, MAX_VOLUME), 2)
        self.muted = bool(self.muted)
        self.sit_only_mode = bool(self.sit_only_mode)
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
