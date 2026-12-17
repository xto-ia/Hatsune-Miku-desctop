"""Option A mouse-tracking: 5x3 pre-rendered look-grid with smooth frame stepping."""

from __future__ import annotations

import math


class MouseLookTracker:
    """Maps cursor offset relative to Miku's head into a smooth (col, row) grid index."""

    def __init__(
        self,
        cols: int = 5,
        rows: int = 3,
        activate_radius: float = 250.0,
        deactivate_radius: float = 310.0,
        max_angle_x: float = 220.0,
        max_angle_y: float = 160.0,
        step_interval: float = 0.045,
    ) -> None:
        self.cols = max(1, cols)
        self.rows = max(1, rows)
        self.activate_radius = activate_radius
        self.deactivate_radius = max(activate_radius, deactivate_radius)
        self.max_angle_x = max(1.0, max_angle_x)
        self.max_angle_y = max(1.0, max_angle_y)
        self.step_interval = step_interval

        self.cur_col = self.cols // 2
        self.cur_row = self.rows // 2
        self._active = False
        self._accum = 0.0

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def frame_index(self) -> int:
        return self.cur_row * self.cols + self.cur_col

    def reset(self) -> None:
        self.cur_col = self.cols // 2
        self.cur_row = self.rows // 2
        self._active = False
        self._accum = 0.0

    def compute_target_cell(self, dx: float, dy: float) -> tuple[int, int]:
        """Convert (dx, dy) from head anchor to cursor into (col, row)."""
        nx = max(-1.0, min(1.0, dx / self.max_angle_x))
        ny = max(-1.0, min(1.0, dy / self.max_angle_y))

        col = int(round((nx + 1.0) * 0.5 * (self.cols - 1)))
        row = int(round((ny + 1.0) * 0.5 * (self.rows - 1)))
        col = max(0, min(self.cols - 1, col))
        row = max(0, min(self.rows - 1, row))
        return (col, row)

    def check_proximity(self, dx: float, dy: float) -> bool:
        """Update active state using hysteresis so Miku does not flicker at the radius edge."""
        dist = math.hypot(dx, dy)
        if self._active:
            if dist > self.deactivate_radius:
                self._active = False
        else:
            if dist <= self.activate_radius:
                self._active = True
        return self._active

    def update(self, dt: float, dx: float, dy: float) -> int:
        """Advance smooth stepping toward target cell and return current frame index."""
        self.check_proximity(dx, dy)
        target_col, target_row = (
            self.compute_target_cell(dx, dy)
            if self._active
            else (self.cols // 2, self.rows // 2)
        )

        self._accum += max(0.0, dt)
        while self._accum >= self.step_interval:
            self._accum -= self.step_interval
            if self.cur_col < target_col:
                self.cur_col += 1
            elif self.cur_col > target_col:
                self.cur_col -= 1
            if self.cur_row < target_row:
                self.cur_row += 1
            elif self.cur_row > target_row:
                self.cur_row -= 1

        return self.frame_index
