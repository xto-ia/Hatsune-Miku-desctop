"""Pure screen-zoning geometry helpers (left/right allowed bands vs full-screen mode)."""

from __future__ import annotations

from dataclasses import dataclass

from miku_desktop.core.geometry import Rect


@dataclass(frozen=True)
class ZoneSettings:
    """Immutable snapshot of screen zoning parameters."""

    full_screen: bool = False
    left_enabled: bool = True
    right_enabled: bool = True
    left_pct: int = 25
    right_pct: int = 25


def get_allowed_ranges(work_area: Rect, zones: ZoneSettings) -> list[tuple[float, float]]:
    """Return list of allowed horizontal [left_x, right_x] bands on the screen."""
    if zones.full_screen:
        return [(float(work_area.left), float(work_area.right))]

    ranges: list[tuple[float, float]] = []
    width = float(work_area.width)
    if zones.left_enabled:
        left_end = work_area.left + width * (zones.left_pct / 100.0)
        ranges.append((float(work_area.left), min(float(work_area.right), left_end)))
    if zones.right_enabled:
        right_start = work_area.right - width * (zones.right_pct / 100.0)
        ranges.append((max(float(work_area.left), right_start), float(work_area.right)))

    if not ranges:
        return [(float(work_area.left), float(work_area.right))]
    return ranges


def is_x_in_allowed_zone(
    miku_x: float,
    miku_width: int,
    work_area: Rect,
    zones: ZoneSettings,
) -> bool:
    """Return True if Miku's horizontal center lies inside any allowed zone."""
    if zones.full_screen:
        return True
    cx = miku_x + miku_width / 2.0
    for lo, hi in get_allowed_ranges(work_area, zones):
        if lo <= cx <= hi:
            return True
    return False


def get_edge_overhangs(
    work_area: Rect,
    miku_width: int,
    zones: ZoneSettings,
) -> tuple[float, float]:
    """Return (left_overhang, right_overhang) in pixels for narrow edge zones (< miku_width).

    Allows Miku's transparent sprite margins to extend slightly past the screen edge so her
    body center can walk into and be seated inside narrow zones (down to 5%).
    """
    if zones.full_screen or miku_width <= 0:
        return (0.0, 0.0)

    width = float(work_area.width)
    max_oh = miku_width * 0.42
    left_oh = 0.0
    right_oh = 0.0

    if zones.left_enabled:
        left_w = width * (zones.left_pct / 100.0)
        if left_w < miku_width:
            left_oh = min(max_oh, (miku_width - left_w) / 2.0 + 4.0)

    if zones.right_enabled:
        right_w = width * (zones.right_pct / 100.0)
        if right_w < miku_width:
            right_oh = min(max_oh, (miku_width - right_w) / 2.0 + 4.0)

    return (left_oh, right_oh)


def get_walk_bounds_for_x(
    miku_x: float,
    miku_width: int,
    work_area: Rect,
    zones: ZoneSettings,
) -> tuple[float, float]:
    """Return [min_left_x, max_left_x] walk bounds for the zone containing Miku (or nearest zone)."""
    left_oh, right_oh = get_edge_overhangs(work_area, miku_width, zones)
    screen_min = float(work_area.left) - left_oh
    screen_max = float(max(work_area.left, work_area.right - miku_width)) + right_oh
    if zones.full_screen:
        return (screen_min, screen_max)

    cx = miku_x + miku_width / 2.0
    ranges = get_allowed_ranges(work_area, zones)
    chosen = ranges[0]
    best_dist = float("inf")
    for lo, hi in ranges:
        if lo <= cx <= hi:
            chosen = (lo, hi)
            break
        dist = min(abs(cx - lo), abs(cx - hi))
        if dist < best_dist:
            best_dist = dist
            chosen = (lo, hi)

    lo, hi = chosen
    min_x = max(screen_min, lo)
    max_x = min(screen_max, hi - miku_width)
    if max_x < min_x:
        # Zone is narrower than Miku's sprite -> center her body inside the zone
        mid = max(screen_min, min(screen_max, (lo + hi) / 2.0 - miku_width / 2.0))
        return (mid, mid)
    return (min_x, max_x)


def nearest_zone_target_x(
    miku_x: float,
    miku_width: int,
    work_area: Rect,
    zones: ZoneSettings,
) -> float:
    """Compute the closest valid left-x coordinate inside the nearest allowed zone."""
    if is_x_in_allowed_zone(miku_x, miku_width, work_area, zones):
        return miku_x

    left_oh, right_oh = get_edge_overhangs(work_area, miku_width, zones)
    screen_min = float(work_area.left) - left_oh
    screen_max = float(max(work_area.left, work_area.right - miku_width)) + right_oh
    cx = miku_x + miku_width / 2.0

    best_target = miku_x
    best_dist = float("inf")
    for lo, hi in get_allowed_ranges(work_area, zones):
        min_x = max(screen_min, lo)
        max_x = min(screen_max, hi - miku_width)
        if max_x < min_x:
            cand = max(screen_min, min(screen_max, (lo + hi) / 2.0 - miku_width / 2.0))
        else:
            # Target just inside the near edge of the zone so she doesn't stop right on the border
            inset = min(20.0, (max_x - min_x) * 0.25)
            cand = min_x + inset if cx < lo else max_x - inset
        dist = abs((cand + miku_width / 2.0) - cx)
        if dist < best_dist:
            best_dist = dist
            best_target = cand
    return best_target
