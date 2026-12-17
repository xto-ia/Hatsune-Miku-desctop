"""Low-latency WAV sound effect and Miku voice line player."""

from __future__ import annotations

import json
import random
from pathlib import Path

from PySide6.QtCore import QUrl

try:
    from PySide6.QtMultimedia import QSoundEffect
except ImportError:  # pragma: no cover - fallback if QtMultimedia unavailable
    QSoundEffect = None  # type: ignore[assignment]


class SoundManager:
    """Loads audio_manifest.json and plays cheerful SFX / Miku voice clips via QSoundEffect."""

    def __init__(
        self,
        audio_dir: Path,
        volume: float = 0.7,
        muted: bool = False,
        rng: random.Random | None = None,
    ) -> None:
        self._audio_dir = audio_dir
        self._volume = max(0.0, min(1.0, float(volume)))
        self._muted = bool(muted)
        self._rng = rng or random.Random()
        self._manifest: dict[str, list[Path]] = {}
        self._effects: dict[Path, object] = {}
        self.last_played: Path | None = None

        self._load_manifest()

    def _load_manifest(self) -> None:
        manifest_path = self._audio_dir / "audio_manifest.json"
        if not manifest_path.exists():
            return
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        for event, files in data.items():
            if not isinstance(files, list):
                continue
            valid: list[Path] = []
            for fname in files:
                p = self._audio_dir / str(fname)
                if p.exists():
                    valid.append(p)
            if valid:
                self._manifest[str(event)] = valid

    @property
    def volume(self) -> float:
        return self._volume

    @property
    def muted(self) -> bool:
        return self._muted

    def set_volume(self, volume: float) -> None:
        self._volume = max(0.0, min(1.0, float(volume)))
        for eff in self._effects.values():
            if hasattr(eff, "setVolume"):
                eff.setVolume(self._volume)

    def set_muted(self, muted: bool) -> None:
        self._muted = bool(muted)
        for eff in self._effects.values():
            if hasattr(eff, "setMuted"):
                eff.setMuted(self._muted)

    def _get_effect(self, path: Path) -> object | None:
        if QSoundEffect is None:
            return None
        if path not in self._effects:
            eff = QSoundEffect()
            eff.setSource(QUrl.fromLocalFile(str(path)))
            eff.setVolume(self._volume)
            eff.setMuted(self._muted)
            self._effects[path] = eff
        return self._effects[path]

    def play(self, event: str) -> bool:
        """Play a random sound clip registered for the given event name."""
        if self._muted or self._volume <= 0.0:
            return False
        clips = self._manifest.get(event)
        if not clips:
            return False
        chosen = self._rng.choice(clips)
        self.last_played = chosen
        eff = self._get_effect(chosen)
        if eff is not None and hasattr(eff, "play"):
            eff.play()
            return True
        return False
