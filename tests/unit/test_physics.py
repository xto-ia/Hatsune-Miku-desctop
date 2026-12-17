"""Unit tests for throw/fall physics, edge bounce, and landing."""

from __future__ import annotations

from miku_desktop.core.geometry import Rect, WindowSnapshot
from miku_desktop.core.physics import DragVelocityTracker, PhysicsBody


def test_drag_velocity_tracker_computes_and_clamps() -> None:
    tracker = DragVelocityTracker(max_speed=1000.0)
    tracker.add_sample(100.0, 200.0, 0.0)
    tracker.add_sample(150.0, 180.0, 0.05)
    vx, vy = tracker.compute_velocity()
    assert abs(vx - 1000.0) < 100.0
    assert vy < 0

    # Extreme speed should be clamped to max_speed
    tracker.clear()
    tracker.add_sample(0.0, 0.0, 0.0)
    tracker.add_sample(5000.0, 0.0, 0.01)
    vx, vy = tracker.compute_velocity()
    assert abs(vx - 1000.0) < 1e-3
    assert abs(vy) < 1e-3


def test_body_falls_and_lands_on_taskbar(work_area: Rect) -> None:
    body = PhysicsBody(x=500.0, y=500.0, vx=0.0, vy=0.0)
    landed = False
    for _ in range(120):
        res = body.step(1 / 60, 160, 160, work_area)
        if res.landed:
            landed = True
            assert res.landed_on_window is None
            break
    assert landed is True
    assert body.y == work_area.bottom - 160
    assert body.vy == 0.0


def test_body_bounces_off_left_and_right_edges(work_area: Rect) -> None:
    body = PhysicsBody(x=5.0, y=300.0, vx=-900.0, vy=0.0)
    res = body.step(0.05, 160, 160, work_area)
    assert res.bounced is True
    assert body.x == work_area.left
    assert body.vx > 0  # reversed direction


def test_body_lands_on_suitable_window_top(work_area: Rect) -> None:
    win = WindowSnapshot(hwnd=42, rect=Rect(300, 500, 900, 900), title="Browser")
    body = PhysicsBody(x=500.0, y=320.0, vx=0.0, vy=200.0)
    landed_win = None
    for _ in range(60):
        res = body.step(1 / 60, 160, 160, work_area, windows=[win])
        if res.landed:
            landed_win = res.landed_on_window
            break
    assert landed_win is not None
    assert landed_win.hwnd == 42
    assert body.y == win.rect.top - 160
