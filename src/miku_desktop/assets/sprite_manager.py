"""Pre-rendered sprite-sheet loader with lazy decoding and pre-scaled QPixmap cache."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap, QTransform


@dataclass(frozen=True)
class AnimationMeta:
    name: str
    file: str
    frame_count: int
    fps: int
    loop: bool
    grid_cols: int | None = None
    grid_rows: int | None = None


class SpriteManager:
    """Loads sprite sheets from animations.json and caches pre-scaled QPixmaps."""

    def __init__(
        self,
        sprites_dir: Path,
        scale: float = 1.0,
        device_pixel_ratio: float = 1.0,
    ) -> None:
        self._sprites_dir = sprites_dir
        self._scale = float(scale)
        self._dpr = max(1.0, float(device_pixel_ratio))
        self.base_width = 160
        self.base_height = 160
        self.display_width = 160
        self.display_height = 160
        self.head_anchor: tuple[float, float] = (0.5, 0.30)
        self.sit_head_anchor: tuple[float, float] = (0.5, 0.36)
        self.sit_hips_ratio: float = 1.0
        self._meta: dict[str, AnimationMeta] = {}

        # Raw unscaled QImages per animation (decoded once lazily)
        self._raw_frames: dict[str, list[QImage]] = {}
        # Pre-scaled QPixmaps keyed by (anim_name, flip_x)
        self._scaled_cache: dict[tuple[str, bool], list[QPixmap]] = {}
        self.rescale_count = 0  # telemetry for optimization tests

        self._load_manifest()

    def _load_manifest(self) -> None:
        manifest_path = self._sprites_dir / "animations.json"
        if not manifest_path.exists():
            return
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.base_width = int(data.get("frame_width", 160))
        self.base_height = int(data.get("frame_height", 160))
        self.display_width = int(data.get("display_width", self.base_width))
        self.display_height = int(data.get("display_height", self.base_height))
        self.sit_hips_ratio = float(data.get("sit_hips_ratio", 1.0))
        anchor = data.get("head_anchor", [0.5, 0.30])
        if isinstance(anchor, list) and len(anchor) == 2:
            self.head_anchor = (float(anchor[0]), float(anchor[1]))
        sit_anchor = data.get("sit_head_anchor", [0.5, 0.36])
        if isinstance(sit_anchor, list) and len(sit_anchor) == 2:
            self.sit_head_anchor = (float(sit_anchor[0]), float(sit_anchor[1]))

        for name, entry in data.get("animations", {}).items():
            self._meta[name] = AnimationMeta(
                name=name,
                file=str(entry["file"]),
                frame_count=max(1, int(entry.get("frames", 1))),
                fps=max(1, int(entry.get("fps", 24))),
                loop=bool(entry.get("loop", True)),
                grid_cols=entry.get("grid_cols"),
                grid_rows=entry.get("grid_rows"),
            )

    @property
    def scale(self) -> float:
        return self._scale

    def scaled_size(self) -> tuple[int, int]:
        return (
            max(16, int(round(self.display_width * self._scale))),
            max(16, int(round(self.display_height * self._scale))),
        )

    def set_scale(self, new_scale: float) -> None:
        new_scale = round(float(new_scale), 2)
        if abs(new_scale - self._scale) < 1e-3:
            return
        self._scale = new_scale
        self._scaled_cache.clear()

    def get_meta(self, name: str) -> AnimationMeta | None:
        return self._meta.get(name) or self._meta.get("idle")

    def has_animation(self, name: str) -> bool:
        return name in self._meta

    def _ensure_raw_frames(self, name: str) -> list[QImage]:
        if name in self._raw_frames:
            return self._raw_frames[name]

        meta = self.get_meta(name)
        if meta is None:
            return []

        sheet_path = self._sprites_dir / meta.file
        sheet = QImage(str(sheet_path))
        if sheet.isNull():
            return []

        frames: list[QImage] = []
        fw = self.base_width
        fh = self.base_height
        for i in range(meta.frame_count):
            x = i * fw
            if x + fw <= sheet.width():
                frames.append(sheet.copy(x, 0, fw, fh))
        if not frames:
            frames.append(sheet)
        self._raw_frames[name] = frames
        return frames

    def _ensure_scaled_frames(self, name: str, flip_x: bool = False) -> list[QPixmap]:
        key = (name, flip_x)
        if key in self._scaled_cache:
            return self._scaled_cache[key]

        raw = self._ensure_raw_frames(name)
        if not raw:
            return []

        w, h = self.scaled_size()
        phys_w = max(16, int(round(w * self._dpr)))
        phys_h = max(16, int(round(h * self._dpr)))
        pixmaps: list[QPixmap] = []
        flip_transform = QTransform().scale(-1.0, 1.0)
        for img in raw:
            scaled_img = (
                img.scaled(
                    phys_w,
                    phys_h,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                if (img.width() != phys_w or img.height() != phys_h)
                else img
            )
            if flip_x:
                scaled_img = scaled_img.transformed(flip_transform)
            pm = QPixmap.fromImage(scaled_img)
            if self._dpr != 1.0:
                pm.setDevicePixelRatio(self._dpr)
            pixmaps.append(pm)

        self._scaled_cache[key] = pixmaps
        self.rescale_count += 1
        return pixmaps

    def get_frame(self, name: str, index: int, flip_x: bool = False) -> QPixmap | None:
        """Return pre-scaled QPixmap for animation frame index (wraps safely)."""
        resolved = name if name in self._meta else "idle"
        frames = self._ensure_scaled_frames(resolved, flip_x=flip_x)
        if not frames:
            return None
        return frames[index % len(frames)]

    def preload(self, names: tuple[str, ...] = ("idle", "drag", "fall", "land", "greet", "sit_taskbar")) -> None:
        """Pre-decode and pre-scale interactive animations so grabbing/clicking never hitches."""
        for name in names:
            if name in self._meta:
                self._ensure_scaled_frames(name, flip_x=False)
