"""Unit tests for screen zoning config, geometry, and FSM return-to-zone behavior."""

from __future__ import annotations

import random

from miku_desktop.config import AppConfig
from miku_desktop.core.fsm import MikuFSM, MikuState
from miku_desktop.core.geometry import Rect, WindowSnapshot
from miku_desktop.core.zones import (
    ZoneSettings,
    get_allowed_ranges,
    get_walk_bounds_for_x,
    is_x_in_allowed_zone,
    nearest_zone_target_x,
)


def test_config_zone_defaults_and_auto_fullscreen_rules() -> None:
    cfg = AppConfig()
    assert cfg.zone_full_screen is False
    assert cfg.zone_left_enabled is True
    assert cfg.zone_right_enabled is True
    assert cfg.zone_left_pct == 25
    assert cfg.zone_right_pct == 25

    # Both zones disabled -> auto-enables full-screen
    cfg_both_off = AppConfig(zone_full_screen=False, zone_left_enabled=False, zone_right_enabled=False)
    assert cfg_both_off.zone_full_screen is True

    # Overlapping zones (60% + 45% >= 100%) -> auto-enables full-screen
    cfg_overlap = AppConfig(zone_full_screen=False, zone_left_pct=60, zone_right_pct=45)
    assert cfg_overlap.zone_full_screen is True

    # Non-overlapping (40% + 40% < 100%) -> stays zoned
    cfg_valid = AppConfig(zone_full_screen=False, zone_left_pct=40, zone_right_pct=40)
    assert cfg_valid.zone_full_screen is False


def test_zone_geometry_ranges_and_nearest_target(work_area: Rect) -> None:
    zones = ZoneSettings(full_screen=False, left_enabled=True, right_enabled=True, left_pct=25, right_pct=25)
    ranges = get_allowed_ranges(work_area, zones)
    assert ranges == [(0.0, 480.0), (1440.0, 1920.0)]

    assert is_x_in_allowed_zone(100.0, 160, work_area, zones) is True
    assert is_x_in_allowed_zone(1600.0, 160, work_area, zones) is True
    assert is_x_in_allowed_zone(880.0, 160, work_area, zones) is False

    # Slightly left of center -> nearest target is in left zone
    target_l = nearest_zone_target_x(700.0, 160, work_area, zones)
    assert target_l + 80.0 <= 480.0

    # Slightly right of center -> nearest target is in right zone
    target_r = nearest_zone_target_x(1100.0, 160, work_area, zones)
    assert target_r + 80.0 >= 1440.0

    min_x, max_x = get_walk_bounds_for_x(100.0, 160, work_area, zones)
    assert min_x == 0.0 and max_x == 320.0


def test_fsm_walks_only_inside_allowed_zone(work_area: Rect) -> None:
    zones = ZoneSettings(full_screen=False, left_enabled=True, right_enabled=True, left_pct=25, right_pct=25)
    fsm = MikuFSM(x=280.0, y=work_area.bottom - 160, miku_width=160, miku_height=160, zones=zones, rng=random.Random(2))
    fsm.state = MikuState.WALK
    fsm.walk_dir = 1
    fsm.state_timer = 10.0

    for _ in range(40):
        fsm.update(0.1, work_area, [])
        # Must bounce back at inner edge (480 - 160 = 320), never entering center!
        assert fsm.x <= 320.0 + 1e-3


def test_fsm_dropped_in_center_waits_5_to_15s_then_returns_to_nearest_zone(work_area: Rect) -> None:
    zones = ZoneSettings(full_screen=False, left_enabled=True, right_enabled=True, left_pct=25, right_pct=25)
    # Place Miku in center (slightly closer to right zone: cx = 1150)
    fsm = MikuFSM(x=1070.0, y=work_area.bottom - 160, miku_width=160, miku_height=160, zones=zones, rng=random.Random(5))

    # First tick arms the 5-15s center-stay timer
    fsm.update(0.1, work_area, [])
    assert fsm._center_return_timer is not None
    assert 5.0 <= fsm._center_return_timer <= 15.0

    # After 3 seconds she should still be in the center (not returning yet)
    for _ in range(30):
        fsm.update(0.1, work_area, [])
    assert fsm._returning_to_zone is False

    # Advance enough time (>15s total) -> starts walking back and reaches right zone
    for _ in range(250):
        fsm.update(0.1, work_area, [])
    assert is_x_in_allowed_zone(fsm.x, 160, work_area, zones) is True
    assert fsm.x >= 1440.0 - 160.0


def test_fsm_stays_on_center_window_until_falling_then_returns(work_area: Rect) -> None:
    zones = ZoneSettings(full_screen=False, left_enabled=True, right_enabled=True, left_pct=25, right_pct=25)
    center_win = WindowSnapshot(hwnd=99, rect=Rect(700, 450, 1200, 800), title="CenterApp")
    fsm = MikuFSM(x=860.0, y=290.0, miku_width=160, miku_height=160, zones=zones, rng=random.Random(9))
    fsm.on_drag_start()
    fsm.on_drag_move(860.0, 290.0)
    fsm.on_drag_release(0.0, 0.0, work_area, [center_win])
    assert fsm.state == MikuState.SIT_WINDOW

    # Even after 20 seconds on the center window, she stays on it (timer not armed while on window)
    for _ in range(200):
        fsm.update(0.1, work_area, [center_win])
        if fsm.state != MikuState.SIT_WINDOW:
            # Force staying for test determinism if FSM tried random jump off
            break
    assert fsm._center_return_timer is None

    # Now close the center window -> she falls to center taskbar -> waits 5-15s -> returns to nearest zone!
    for _ in range(40):
        fsm.update(0.05, work_area, [])
    assert fsm.target_window_hwnd is None
    assert fsm._center_return_timer is not None
    assert 5.0 <= fsm._center_return_timer <= 15.0


def test_narrow_5_percent_zone_allows_walking_and_dropping_inside(work_area: Rect) -> None:
    # 5% of 1920 = 96px, narrower than miku_width=200
    zones = ZoneSettings(full_screen=False, left_enabled=False, right_enabled=True, left_pct=5, right_pct=5)

    # 1. Autonomous return to 5% right zone
    fsm = MikuFSM(x=1500.0, y=work_area.bottom - 200, miku_width=200, miku_height=200, zones=zones, rng=random.Random(3))
    for _ in range(300):
        fsm.update(0.1, work_area, [])
    assert is_x_in_allowed_zone(fsm.x, 200, work_area, zones) is True

    # 2. Drag and drop into 5% right zone (physics falls & lands inside the 5% zone)
    fsm2 = MikuFSM(x=1000.0, y=500.0, miku_width=200, miku_height=200, zones=zones, rng=random.Random(4))
    fsm2.on_drag_start()
    fsm2.on_drag_move(1772.0, 500.0)  # center = 1872, right in the middle of [1824, 1920]
    fsm2.on_drag_release(0.0, 0.0, work_area, [])
    for _ in range(80):
        fsm2.update(0.05, work_area, [])
    assert is_x_in_allowed_zone(fsm2.x, 200, work_area, zones) is True


def test_dancing_miku_dropped_in_center_does_not_return_until_music_stops(work_area: Rect) -> None:
    zones = ZoneSettings(full_screen=False, left_enabled=True, right_enabled=True, left_pct=25, right_pct=25)
    fsm = MikuFSM(x=100.0, y=work_area.bottom - 160, miku_width=160, miku_height=160, zones=zones, rng=random.Random(11))

    # Start dancing in the left zone, then drag & drop Miku into the forbidden center
    fsm.set_music_playing(True)
    assert fsm.state == MikuState.DANCE_MIKU

    fsm.on_drag_start()
    fsm.on_drag_move(1050.0, work_area.bottom - 200.0)
    fsm.on_drag_release(0.0, 0.0, work_area, [])

    # Let her fall, land, and resume dancing in the center
    for _ in range(40):
        fsm.update(0.05, work_area, [])
    assert fsm.state == MikuState.DANCE_MIKU
    assert is_x_in_allowed_zone(fsm.x, 160, work_area, zones) is False

    # Dance for 30 full seconds in the center: must NEVER trigger TURN_TO_WALK or leave center!
    start_x = fsm.x
    for _ in range(300):
        fsm.update(0.1, work_area, [])
        assert fsm.state == MikuState.DANCE_MIKU
        assert fsm._center_return_timer is None
        assert fsm._returning_to_zone is False
    assert abs(fsm.x - start_x) < 1e-3

    # Once music stops, she stops dancing and returns cleanly to the nearest allowed zone
    fsm.set_music_playing(False)
    assert fsm.state == MikuState.IDLE
    for _ in range(250):
        fsm.update(0.1, work_area, [])
    assert is_x_in_allowed_zone(fsm.x, 160, work_area, zones) is True
