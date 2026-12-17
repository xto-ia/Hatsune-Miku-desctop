"""Lightweight 2D throw and fall physics with soft screen-edge bounce and window landing."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from miku_desktop.core.geometry import (
    Rect,
    WindowSnapshot,
    is_window_suitable_for_sitting,
)


@dataclass
class PhysicsConfig:
    gravity: float = 1750.0        # px / s^2
    air_drag: float = 0.992        # per-frame horizontal damping at 60Hz equivalent
    bounce_restitution: float = 0.42
    max_throw_speed: float = 1600.0
    snap_margin_y: float = 18.0    # vertical tolerance when crossing a window top edge


@dataclass
class StepResult:
    landed: bool = False
    landed_on_window: WindowSnapshot | None = None
    bounced: bool = False


class DragVelocityTracker:
    """Estimates smooth throw velocity from recent pointer samples."""

    def __init__(self, window_sec: float = 0.08, max_speed: float = 1600.0) -> None:
        self._window_sec = window_sec
        self._max_speed = max_speed
        self._samples: deque[tuple[float, float, float]] = deque(maxlen=12)

    def clear(self) -> None:
        self._samples.clear()

    def add_sample(self, x: float, y: float, timestamp: float) -> None:
        self._samples.append((x, y, timestamp))
        cutoff = timestamp - self._window_sec
        while len(self._samples) > 2 and self._samples[0][2] < cutoff:
            self._samples.popleft()

    def compute_velocity(self) -> tuple[float, float]:
        if len(self._samples) < 2:
            return (0.0, 0.0)
        x0, y0, t0 = self._samples[0]
        x1, y1, t1 = self._samples[-1]
        dt = t1 - t0
        if dt <= 1e-4:
            return (0.0, 0.0)
        vx = (x1 - x0) / dt
        vy = (y1 - y0) / dt
        speed_sq = vx * vx + vy * vy
        if speed_sq > self._max_speed * self._max_speed:
            scale = self._max_speed / (speed_sq ** 0.5)
            vx *= scale
            vy *= scale
        return (vx, vy)


class PhysicsBody:
    """Simple kinematic body for Miku's throw, fall, bounce, and landing."""

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        vx: float = 0.0,
        vy: float = 0.0,
        config: PhysicsConfig | None = None,
    ) -> None:
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.cfg = config or PhysicsConfig()

    def set_position(self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)

    def set_velocity(self, vx: float, vy: float) -> None:
        self.vx = float(vx)
        self.vy = float(vy)

    def step(
        self,
        dt: float,
        miku_width: int,
        miku_height: int,
        work_area: Rect,
        windows: list[WindowSnapshot] | None = None,
        ignore_hwnd: int | None = None,
        sit_hips_ratio: float = 1.0,
    ) -> StepResult:
        """Advance physics by dt seconds; detect bounces and landings."""
        if dt <= 0:
            return StepResult()

        prev_bottom = self.y + miku_height
        bounced = False

        # Gravity + light frame-rate-independent air drag
        self.vy += self.cfg.gravity * dt
        drag_factor = self.cfg.air_drag ** (dt * 60.0)
        self.vx *= drag_factor

        self.x += self.vx * dt
        self.y += self.vy * dt

        # Soft bounce off left/right screen edges
        min_x = float(work_area.left)
        max_x = float(work_area.right - miku_width)
        if self.x < min_x:
            self.x = min_x
            self.vx = abs(self.vx) * self.cfg.bounce_restitution
            bounced = True
        elif self.x > max_x:
            self.x = max_x
            self.vx = -abs(self.vx) * self.cfg.bounce_restitution
            bounced = True

        # Soft bounce off top edge
        min_y = float(work_area.top)
        if self.y < min_y:
            self.y = min_y
            self.vy = abs(self.vy) * self.cfg.bounce_restitution
            bounced = True

        new_bottom = self.y + miku_height

        # Check landing on top edge of a suitable window when falling downward
        if self.vy >= 0 and windows:
            center_x = self.x + miku_width / 2.0
            for win in windows:
                if ignore_hwnd is not None and win.hwnd == ignore_hwnd:
                    continue
                if not is_window_suitable_for_sitting(
                    win, miku_width, miku_height, work_area, sit_hips_ratio=sit_hips_ratio
                ):
                    continue
                win_top = float(win.rect.top)
                if (
                    win.rect.left <= center_x <= win.rect.right
                    and prev_bottom <= win_top + self.cfg.snap_margin_y
                    and new_bottom >= win_top
                ):
                    self.y = win_top - miku_height
                    self.vx = 0.0
                    self.vy = 0.0
                    return StepResult(landed=True, landed_on_window=win, bounced=bounced)

        # Check landing on taskbar (bottom of work_area)
        floor_y = float(work_area.bottom - miku_height)
        if self.y >= floor_y:
            self.y = floor_y
            self.vx = 0.0
            self.vy = 0.0
            return StepResult(landed=True, landed_on_window=None, bounced=bounced)

        return StepResult(landed=False, landed_on_window=None, bounced=bounced)
