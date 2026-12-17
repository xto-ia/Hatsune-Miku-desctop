"""Lightweight 2D throw and fall physics with soft screen-edge bounce and window landing."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math

from miku_desktop.core.geometry import (
    Rect,
    WindowSnapshot,
    is_window_suitable_for_sitting,
)


@dataclass
class PhysicsConfig:
    gravity: float = 3200.0        # px / s^2 (heavier, grounded feel)
    air_drag: float = 0.985        # per-frame horizontal damping at 60Hz equivalent
    bounce_restitution: float = 0.22  # muted heavy wall thud instead of rubbery bounce
    max_throw_speed: float = 1350.0
    throw_mass_scale: float = 0.72    # heavier inertia on release
    snap_margin_y: float = 18.0       # vertical tolerance when crossing a window top edge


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


class GrabPendulum:
    """Damped 2D physical pendulum simulating Miku hanging & swinging from the exact grab point."""

    def __init__(
        self,
        gravity_torque: float = 42.0,
        damping: float = 5.2,
        accel_gain: float = 0.0022,
        max_angle_deg: float = 42.0,
    ) -> None:
        self.gravity_torque = gravity_torque
        self.damping = damping
        self.accel_gain = accel_gain
        self.max_angle_rad = math.radians(max_angle_deg)

        self.angle_rad: float = 0.0
        self.angular_vel: float = 0.0
        self._last_vx: float = 0.0
        self._lever_sign: float = 1.0  # +1 grabbed above CoM, smaller/inverted if grabbed low

    @property
    def angle_deg(self) -> float:
        return math.degrees(self.angle_rad)

    def reset(self, grab_y_ratio: float = 0.30) -> None:
        """Reset pendulum when grab starts; lever arm depends on grab height vs center of mass (0.56)."""
        self.angle_rad = 0.0
        self.angular_vel = 0.0
        self._last_vx = 0.0
        # Grabbing near head (0.2) -> strong downward lever (+1.0); near center (0.56) -> mild; below -> inverted
        delta = 0.56 - grab_y_ratio
        if abs(delta) < 0.08:
            self._lever_sign = 0.35 if delta >= 0 else -0.35
        else:
            self._lever_sign = max(-1.0, min(1.2, delta * 2.8))

    def step(self, dt: float, pointer_vx: float) -> float:
        """Advance pendulum by dt seconds using pointer horizontal velocity; return angle in degrees."""
        if dt <= 1e-4:
            return self.angle_deg
        dt = min(0.05, dt)

        # Horizontal acceleration of the pivot induces inertial torque on the hanging body
        ax = (pointer_vx - self._last_vx) / dt
        self._last_vx = pointer_vx
        ax = max(-9000.0, min(9000.0, ax))

        # Restoring gravity torque + inertial torque - viscous damping
        # Moving hand right (+ax) swings hanging body left (+angle in Qt clockwise coords -> body bottom goes left!)
        angular_acc = (
            -self.gravity_torque * math.sin(self.angle_rad)
            + (ax * self.accel_gain * self._lever_sign) * math.cos(self.angle_rad)
            - self.damping * self.angular_vel
        )
        self.angular_vel += angular_acc * dt
        self.angle_rad += self.angular_vel * dt

        if self.angle_rad > self.max_angle_rad:
            self.angle_rad = self.max_angle_rad
            self.angular_vel *= -0.25
        elif self.angle_rad < -self.max_angle_rad:
            self.angle_rad = -self.max_angle_rad
            self.angular_vel *= -0.25

        return self.angle_deg

    def decay_to_zero(self, dt: float, rate: float = 10.0) -> float:
        """Smoothly return angle back to upright 0 deg after releasing drag."""
        if abs(self.angle_rad) < 1e-3:
            self.angle_rad = 0.0
            self.angular_vel = 0.0
            return 0.0
        factor = math.exp(-rate * max(0.0, dt))
        self.angle_rad *= factor
        self.angular_vel *= factor
        return self.angle_deg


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
