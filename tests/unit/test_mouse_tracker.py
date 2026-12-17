"""Unit tests for Option A 5x3 mouse look-grid tracker."""

from __future__ import annotations

from miku_desktop.core.mouse_tracker import MouseLookTracker


def test_target_cell_mapping_corners_and_center() -> None:
    tracker = MouseLookTracker(cols=5, rows=3)
    assert tracker.compute_target_cell(0.0, 0.0) == (2, 1)
    assert tracker.compute_target_cell(-300.0, -200.0) == (0, 0)
    assert tracker.compute_target_cell(300.0, 200.0) == (4, 2)
    assert tracker.compute_target_cell(300.0, 0.0) == (4, 1)


def test_smooth_stepping_moves_one_cell_per_interval() -> None:
    tracker = MouseLookTracker(cols=5, rows=3, step_interval=0.05, activate_radius=300.0)
    assert (tracker.cur_col, tracker.cur_row) == (2, 1)

    # One step toward right-up (4, 0) should move to (3, 0), not teleport to (4, 0)
    tracker.update(0.05, dx=250.0, dy=-150.0)
    assert (tracker.cur_col, tracker.cur_row) == (3, 0)

    # Next step reaches (4, 0)
    tracker.update(0.05, dx=250.0, dy=-150.0)
    assert (tracker.cur_col, tracker.cur_row) == (4, 0)
    assert tracker.frame_index == 4


def test_proximity_hysteresis() -> None:
    tracker = MouseLookTracker(activate_radius=200.0, deactivate_radius=260.0)
    assert tracker.is_active is False

    # Inside activate radius -> activates
    tracker.check_proximity(150.0, 0.0)
    assert tracker.is_active is True

    # Between activate and deactivate radius -> stays active
    tracker.check_proximity(230.0, 0.0)
    assert tracker.is_active is True

    # Outside deactivate radius -> deactivates
    tracker.check_proximity(280.0, 0.0)
    assert tracker.is_active is False
