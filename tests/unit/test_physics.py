"""Unit tests for throw/fall physics, edge bounce, and landing."""

from __future__ import annotations

from miku_desktop.core.geometry import Rect, WindowSnapshot
from miku_desktop.core.physics import DragVelocityTracker, GrabPendulum, PhysicsBody


def test_grab_pendulum_swings_and_settles() -> None:
    pend = GrabPendulum()
    pend.reset(grab_y_ratio=0.22)  # grabbed near head

    # Immediate horizontal drag delta swings Miku with zero lag
    angle1 = pend.apply_drag_delta(35.0)
    assert abs(angle1) > 1.0

    # Stepping with no further drag lets gravity & damping settle angle back toward 0
    for _ in range(150):
        angle = pend.step(0.03)
    assert abs(angle) < 1.5

    # Decay returns angle to upright 0
    pend.angle_rad = 0.5
    for _ in range(40):
        pend.decay_to_zero(0.03)
    assert abs(pend.angle_deg) < 0.2


def test_cartoon_physics_defaults() -> None:
    body = PhysicsBody()
    assert 2000.0 <= body.cfg.gravity <= 2600.0
    assert body.cfg.bounce_restitution >= 0.4
    assert 0.85 <= body.cfg.throw_mass_scale <= 1.0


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
