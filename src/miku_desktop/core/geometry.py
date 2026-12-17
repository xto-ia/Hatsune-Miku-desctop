"""Pure geometry helpers for screen bounds, window suitability, and headroom checks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: float
    y: float


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    @property
    def center_x(self) -> float:
        return (self.left + self.right) / 2.0

    @property
    def center_y(self) -> float:
        return (self.top + self.bottom) / 2.0

    def contains_x(self, x: float, margin: float = 0.0) -> bool:
        return (self.left + margin) <= x <= (self.right - margin)


@dataclass(frozen=True)
class WindowSnapshot:
    """Platform-independent snapshot of a desktop window."""

    hwnd: int
    rect: Rect
    title: str = ""
    is_visible: bool = True
    is_minimized: bool = False
    is_maximized: bool = False
    is_fullscreen: bool = False


def has_sufficient_headroom(
    window_rect: Rect,
    miku_height: int,
    screen_top: int = 0,
    top_margin: int = 8,
) -> bool:
    """Check whether there is enough vertical space above the window for Miku's animations."""
    available = window_rect.top - screen_top
    return available >= (miku_height + top_margin)


def is_window_suitable_for_sitting(
    window: WindowSnapshot,
    miku_width: int,
    miku_height: int,
    work_area: Rect,
    top_margin: int = 8,
    min_width_ratio: float = 0.8,
    sit_hips_ratio: float = 1.0,
) -> bool:
    """Determine if Miku can safely sit on the top edge of the given window."""
    if not window.is_visible or window.is_minimized or window.is_maximized or window.is_fullscreen:
        return False

    rect = window.rect
    if rect.width < int(miku_width * min_width_ratio) or rect.height <= 0:
        return False

    # Must have enough headroom above the window for Miku's seated upper body
    required_sit_height = int(round(miku_height * max(0.3, min(1.0, sit_hips_ratio))))
    if not has_sufficient_headroom(rect, required_sit_height, screen_top=work_area.top, top_margin=top_margin):
        return False

    # Window top edge must lie inside visible vertical area (not below taskbar)
    if rect.top >= work_area.bottom - 10:
        return False

    # Visible horizontal overlap with work_area must be wide enough for Miku
    visible_left = max(rect.left, work_area.left)
    visible_right = min(rect.right, work_area.right)
    if (visible_right - visible_left) < int(miku_width * min_width_ratio):
        return False

    return True


def can_stand_on_window(
    window: WindowSnapshot,
    miku_height: int,
    work_area: Rect,
    top_margin: int = 8,
) -> bool:
    """Check whether there is enough headroom above the window for Miku's full standing height."""
    return has_sufficient_headroom(
        window.rect,
        miku_height,
        screen_top=work_area.top,
        top_margin=top_margin,
    )


def clamp_x_on_window(
    miku_x: float,
    miku_width: int,
    window_rect: Rect,
    work_area: Rect,
    edge_inset: int = 4,
) -> float:
    """Clamp Miku's left x coordinate so she stays within both the window top edge and screen."""
    min_x = max(window_rect.left + edge_inset, work_area.left)
    max_x = min(window_rect.right - miku_width - edge_inset, work_area.right - miku_width)
    if max_x < min_x:
        return float(min_x)
    return max(float(min_x), min(float(max_x), miku_x))


def is_miku_within_window_bounds(
    miku_x: float,
    miku_width: int,
    window_rect: Rect,
    work_area: Rect,
    tolerance: float = 12.0,
) -> bool:
    """Check whether Miku's current horizontal position is still supported by the window & screen."""
    miku_center = miku_x + miku_width / 2.0
    on_window = (window_rect.left - tolerance) <= miku_center <= (window_rect.right + tolerance)
    on_screen = work_area.left <= miku_center <= work_area.right
    return on_window and on_screen
