"""Unit tests for Miku's autonomous FSM, window tracking, sit-only mode, and fullscreen."""

from __future__ import annotations

import random

from miku_desktop.core.fsm import MikuFSM, MikuState
from miku_desktop.core.geometry import Point, Rect, WindowSnapshot


def test_click_triggers_greet_and_sound(work_area: Rect) -> None:
    fsm = MikuFSM(x=500, y=work_area.bottom - 160, rng=random.Random(1))
    ev = fsm.on_click()
    assert fsm.state == MikuState.GREET
    assert "greet" in ev.sounds


def test_drag_and_gentle_drop_onto_window(work_area: Rect) -> None:
    win = WindowSnapshot(hwnd=10, rect=Rect(300, 400, 900, 800), title="Editor")
    fsm = MikuFSM(x=500, y=880, rng=random.Random(1))
    ev1 = fsm.on_drag_start()
    assert fsm.state == MikuState.DRAG
    assert "grab" in ev1.sounds

    # Move Miku's feet right onto window top (y = 400 - 160 = 240)
    fsm.on_drag_move(480.0, 240.0)
    ev2 = fsm.on_drag_release(0.0, 0.0, work_area, [win])
    assert fsm.state == MikuState.SIT_WINDOW
    assert fsm.target_window_hwnd == 10
    assert fsm.needs_topmost is False
    assert "land" in ev2.sounds


def test_window_move_rides_along_and_too_high_jumps_off(work_area: Rect) -> None:
    win = WindowSnapshot(hwnd=10, rect=Rect(300, 400, 900, 800))
    fsm = MikuFSM(x=480, y=240, rng=random.Random(1))
    fsm.on_drag_start()
    fsm.on_drag_move(480.0, 240.0)
    fsm.on_drag_release(0.0, 0.0, work_area, [win])
    assert fsm.state == MikuState.SIT_WINDOW

    # Move window smoothly to the right within allowed bounds -> Miku rides along
    moved_win = WindowSnapshot(hwnd=10, rect=Rect(400, 420, 1000, 820))
    fsm.update(0.03, work_area, [moved_win])
    assert fsm.state == MikuState.SIT_WINDOW
    assert fsm.x == 580.0
    assert fsm.y == 420.0 - 160.0

    # Move window too close to top of screen (y=80 < 168 headroom) -> Miku jumps off!
    too_high_win = WindowSnapshot(hwnd=10, rect=Rect(400, 80, 1000, 500))
    ev = fsm.update(0.03, work_area, [too_high_win])
    assert fsm.state == MikuState.FALL
    assert fsm.target_window_hwnd is None
    assert fsm.needs_topmost is True
    assert "jump" in ev.sounds


def test_sit_only_mode_prevents_wandering(work_area: Rect) -> None:
    fsm = MikuFSM(x=500, y=work_area.bottom - 160, sit_only_mode=True, rng=random.Random(7))
    win = WindowSnapshot(hwnd=20, rect=Rect(400, 400, 900, 800))
    for _ in range(100):
        fsm.update(0.2, work_area, [win])
    assert fsm.state == MikuState.SIT_TASKBAR


def test_autonomous_jump_onto_window(work_area: Rect) -> None:
    win = WindowSnapshot(hwnd=30, rect=Rect(450, 450, 950, 850))
    fsm = MikuFSM(x=500, y=work_area.bottom - 160, window_jump_chance=1.0, rng=random.Random(3))
    fsm.state_timer = 0.01
    ev = fsm.update(0.05, work_area, [win])
    assert fsm.state == MikuState.JUMP_TO_WINDOW
    assert "jump" in ev.sounds

    # Complete jump arc
    for _ in range(20):
        fsm.update(0.05, work_area, [win])
    assert fsm.state == MikuState.SIT_WINDOW
    assert fsm.target_window_hwnd == 30


def test_fullscreen_hides_and_restores(work_area: Rect) -> None:
    fsm = MikuFSM(x=500, y=work_area.bottom - 160, rng=random.Random(1))
    fsm.on_fullscreen_changed(True, work_area)
    assert fsm.state == MikuState.HIDDEN_FULLSCREEN

    fsm.on_fullscreen_changed(False, work_area)
    assert fsm.state == MikuState.IDLE


def test_mouse_proximity_enters_and_exits_track_mouse(work_area: Rect) -> None:
    fsm = MikuFSM(x=500, y=work_area.bottom - 160, rng=random.Random(1))
    # Cursor right near Miku's head
    near_cursor = Point(x=580, y=work_area.bottom - 120)
    fsm.update(0.05, work_area, [], cursor_pos=near_cursor)
    assert fsm.state == MikuState.TRACK_MOUSE

    # Move cursor far away
    far_cursor = Point(x=50, y=50)
    fsm.update(0.05, work_area, [], cursor_pos=far_cursor)
    assert fsm.state == MikuState.IDLE


def test_sit_hips_ratio_seats_hips_on_window_top(work_area: Rect) -> None:
    win = WindowSnapshot(hwnd=77, rect=Rect(300, 400, 900, 800), title="Browser")
    fsm = MikuFSM(
        x=480,
        y=266,
        miku_width=200,
        miku_height=200,
        sit_hips_ratio=0.67,
        rng=random.Random(1),
    )
    fsm.on_drag_start()
    fsm.on_drag_move(480.0, 266.0)
    fsm.on_drag_release(0.0, 0.0, work_area, [win])
    assert fsm.state == MikuState.SIT_WINDOW
    # Hips rest at win.rect.top (400), legs dangle 66px below!
    assert abs(fsm.y - (400.0 - 200.0 * 0.67)) < 1e-3

    # Clicking while on window enters standing GREET -> boots stand right on win.rect.top (400)
    fsm.on_click()
    fsm.update(0.05, work_area, [win])
    assert fsm.state == MikuState.GREET
    assert abs(fsm.y - (400.0 - 200.0)) < 1e-3

    # Raise window to top=160: NOT enough room to stand (200+8=208), but ENOUGH room to sit (134+8=142)
    higher_win = WindowSnapshot(hwnd=77, rect=Rect(300, 160, 900, 600), title="Browser")
    fsm.update(0.05, work_area, [higher_win])
    assert fsm.state == MikuState.SIT_WINDOW
    assert abs(fsm.y - (160.0 - 200.0 * 0.67)) < 1e-3

    # Cursor approaches seated Miku -> tracks cursor WHILE SEATED (TRACK_MOUSE_SIT)
    fsm.update(0.05, work_area, [higher_win], cursor_pos=Point(560, 120))
    assert fsm.state == MikuState.TRACK_MOUSE_SIT
    assert fsm.needs_topmost is False
    assert abs(fsm.y - (160.0 - 200.0 * 0.67)) < 1e-3

    # Cursor moves far away -> returns smoothly to SIT_WINDOW
    fsm.update(0.05, work_area, [higher_win], cursor_pos=Point(10, 10))
    assert fsm.state == MikuState.SIT_WINDOW

    # Raise window to top=100: NOT even enough room to sit -> jumps off!
    too_high_win = WindowSnapshot(hwnd=77, rect=Rect(300, 100, 900, 500), title="Browser")
    fsm.update(0.05, work_area, [too_high_win])
    assert fsm.state == MikuState.FALL


def test_fullscreen_restore_preserves_sit_taskbar_anchor(work_area: Rect) -> None:
    """Restoring from fullscreen overlay (e.g. Win+Shift+S) must keep seated Miku anchored at hips, not floating."""
    fsm = MikuFSM(x=1600, y=work_area.bottom - 200 * 0.67, miku_width=200, miku_height=200, sit_hips_ratio=0.67)
    fsm.state = MikuState.SIT_TASKBAR

    fsm.on_fullscreen_changed(True, work_area)
    assert fsm.state == MikuState.HIDDEN_FULLSCREEN

    fsm.on_fullscreen_changed(False, work_area)
    assert fsm.state == MikuState.SIT_TASKBAR
    assert abs(fsm.y - (work_area.bottom - 200 * 0.67)) < 1e-3

    # Also verify restoring from TRACK_MOUSE_SIT on taskbar does not float
    fsm.state = MikuState.TRACK_MOUSE_SIT
    fsm.on_fullscreen_changed(True, work_area)
    fsm.on_fullscreen_changed(False, work_area)
    assert fsm.state == MikuState.SIT_TASKBAR
    assert abs(fsm.y - (work_area.bottom - 200 * 0.67)) < 1e-3


def test_autonomous_fsm_does_not_trigger_dance_or_leek(work_area: Rect) -> None:
    fsm = MikuFSM(x=100, y=work_area.bottom - 160, rng=random.Random(42))
    seen: set[MikuState] = set()
    for _ in range(300):
        fsm.state_timer = 0.01
        fsm.update(0.05, work_area, [])
        seen.add(fsm.state)
    assert MikuState.DANCE_MIKU not in seen
    assert MikuState.SPECIAL_LEEK not in seen


def test_smooth_intermediate_transition_chains(work_area: Rect) -> None:
    from miku_desktop.core.fsm import TickEvents

    fsm = MikuFSM(x=200, y=work_area.bottom - 200, miku_width=200, miku_height=200, sit_hips_ratio=0.67, rng=random.Random(1))

    # IDLE -> WALK goes via TURN_TO_WALK -> WALK -> STOP_WALK -> IDLE
    fsm._route_smooth_transition(MikuState.WALK, TickEvents())
    assert fsm.state == MikuState.TURN_TO_WALK
    fsm.update(0.35, work_area, [])
    assert fsm.state == MikuState.WALK

    fsm._route_smooth_transition(MikuState.IDLE, TickEvents())
    assert fsm.state == MikuState.STOP_WALK
    fsm.update(0.35, work_area, [])
    assert fsm.state == MikuState.IDLE

    # IDLE -> SLEEP chains cleanly: SIT_DOWN -> FALL_ASLEEP -> SLEEP -> WAKE_UP -> STAND_UP -> IDLE
    fsm._route_smooth_transition(MikuState.SLEEP, TickEvents())
    assert fsm.state == MikuState.SIT_DOWN
    # Mid-way through SIT_DOWN, vertical anchor is smoothly interpolated between standing (200) and sitting (134)
    fsm.update(0.18, work_area, [])
    stand_y = work_area.bottom - 200.0
    sit_y = work_area.bottom - 200.0 * 0.67
    assert stand_y < fsm.y < sit_y

    fsm.update(0.25, work_area, [])
    assert fsm.state == MikuState.FALL_ASLEEP
    fsm.update(0.7, work_area, [])
    assert fsm.state == MikuState.SLEEP

    fsm._route_smooth_transition(MikuState.IDLE, TickEvents())
    assert fsm.state == MikuState.WAKE_UP
    fsm.update(0.6, work_area, [])
    assert fsm.state == MikuState.STAND_UP
    fsm.update(0.5, work_area, [])
    assert fsm.state == MikuState.IDLE


def test_music_dance_stands_up_from_sit_and_stops_immediately(work_area: Rect) -> None:
    fsm = MikuFSM(x=200, y=work_area.bottom - 134, miku_width=200, miku_height=200, sit_hips_ratio=0.67, rng=random.Random(2))
    fsm._enter_state(MikuState.SIT_TASKBAR)

    # Music starts while sitting -> must stand up first, then dance
    ev = fsm.set_music_playing(True)
    assert ev.state_changed is True
    assert fsm.state == MikuState.STAND_UP

    fsm.update(0.5, work_area, [])
    assert fsm.state == MikuState.DANCE_MIKU

    # Continues dancing even past default timer while music is playing
    fsm.update(10.0, work_area, [])
    assert fsm.state == MikuState.DANCE_MIKU

    # Music stops -> immediately stops dancing
    ev_stop = fsm.set_music_playing(False)
    assert ev_stop.state_changed is True
    assert fsm.state == MikuState.IDLE


def test_music_dance_wakes_up_and_stands_from_sleep(work_area: Rect) -> None:
    fsm = MikuFSM(x=200, y=work_area.bottom - 134, miku_width=200, miku_height=200, sit_hips_ratio=0.67, rng=random.Random(3))
    fsm._enter_state(MikuState.SLEEP)

    fsm.set_music_playing(True)
    assert fsm.state == MikuState.WAKE_UP
    fsm.update(0.6, work_area, [])
    assert fsm.state == MikuState.STAND_UP
    fsm.update(0.5, work_area, [])
    assert fsm.state == MikuState.DANCE_MIKU


def test_music_dance_blocked_in_do_not_disturb_mode(work_area: Rect) -> None:
    fsm = MikuFSM(x=200, y=work_area.bottom - 134, miku_width=200, miku_height=200, sit_only_mode=True, rng=random.Random(4))
    fsm._enter_state(MikuState.SIT_TASKBAR)

    fsm.set_music_playing(True)
    for _ in range(20):
        fsm.update(0.2, work_area, [])
        assert fsm.state != MikuState.DANCE_MIKU
        assert fsm.state != MikuState.STAND_UP


def test_music_dance_on_window_stands_up_and_resits_on_stop(work_area: Rect) -> None:
    win = WindowSnapshot(hwnd=77, title="Player", rect=Rect(300, 420, 1000, 900))
    fsm = MikuFSM(x=500, y=420 - 134, miku_width=200, miku_height=200, sit_hips_ratio=0.67, rng=random.Random(5))
    fsm._attach_to_window(win, work_area)
    fsm._enter_state(MikuState.SIT_WINDOW)

    fsm.set_music_playing(True)
    assert fsm.state == MikuState.STAND_UP
    assert fsm.target_window_hwnd == 77

    fsm.update(0.5, work_area, [win])
    assert fsm.state == MikuState.DANCE_MIKU
    assert fsm.target_window_hwnd == 77

    fsm.set_music_playing(False)
    assert fsm.state == MikuState.SIT_WINDOW
    assert fsm.target_window_hwnd == 77


def test_music_dance_disabled_blocks_and_stops_dancing(work_area: Rect) -> None:
    fsm = MikuFSM(
        x=200,
        y=work_area.bottom - 200,
        miku_width=200,
        miku_height=200,
        dance_enabled=False,
        rng=random.Random(6),
    )
    fsm.set_music_playing(True)
    for _ in range(10):
        fsm.update(0.2, work_area, [])
        assert fsm.state != MikuState.DANCE_MIKU

    # Enabling dancing while music is active starts dancing; disabling stops immediately
    fsm.set_dance_enabled(True)
    assert fsm.state == MikuState.DANCE_MIKU
    fsm.set_dance_enabled(False)
    assert fsm.state == MikuState.IDLE
