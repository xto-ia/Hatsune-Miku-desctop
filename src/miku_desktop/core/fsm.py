"""Rule-based Finite State Machine (FSM) for Hatsune Miku's autonomous desktop behavior."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from enum import Enum

from miku_desktop.core.geometry import (
    Point,
    Rect,
    WindowSnapshot,
    can_stand_on_window,
    clamp_x_on_window,
    is_miku_within_window_bounds,
    is_window_suitable_for_sitting,
)
from miku_desktop.core.mouse_tracker import MouseLookTracker
from miku_desktop.core.physics import PhysicsBody
from miku_desktop.core.zones import (
    ZoneSettings,
    get_walk_bounds_for_x,
    is_x_in_allowed_zone,
    nearest_zone_target_x,
)


class MikuState(str, Enum):
    IDLE = "idle"
    WALK = "walk"
    SIT_TASKBAR = "sit_taskbar"
    SIT_WINDOW = "sit_window"
    DRAG = "drag"
    FALL = "fall"
    LAND = "land"
    JUMP_TO_WINDOW = "jump_to_window"
    JUMP_OFF_WINDOW = "jump_off_window"
    GREET = "greet"
    DANCE_MIKU = "dance_miku"
    SPECIAL_LEEK = "special_leek"
    SLEEP = "sleep"
    TRACK_MOUSE = "track_mouse"
    TRACK_MOUSE_SIT = "track_mouse_sit"
    HIDDEN_FULLSCREEN = "hidden_fullscreen"


@dataclass
class TickEvents:
    """Events emitted during a single FSM update step."""

    sounds: list[str] = field(default_factory=list)
    state_changed: bool = False
    zorder_changed: bool = False


class MikuFSM:
    """Autonomous desktop mascot behavior controller (rule-based, no AI/LLM)."""

    WALK_SPEED = 85.0  # px / sec
    JUMP_DURATION = 0.45  # seconds for autonomous jump arc onto window

    def __init__(
        self,
        x: float = 400.0,
        y: float = 800.0,
        miku_width: int = 160,
        miku_height: int = 160,
        sit_only_mode: bool = False,
        window_jump_chance: float = 0.14,
        sit_hips_ratio: float = 1.0,
        zones: ZoneSettings | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.body = PhysicsBody(x=x, y=y)
        self.miku_width = miku_width
        self.miku_height = miku_height
        self.sit_only_mode = sit_only_mode
        self.window_jump_chance = window_jump_chance
        self.sit_hips_ratio = max(0.3, min(1.0, float(sit_hips_ratio)))
        self.zones: ZoneSettings = zones or ZoneSettings(full_screen=True)
        self._rng = rng or random.Random()

        # Screen-zone return tracking (when dropped or fallen into center)
        self._center_return_timer: float | None = None
        self._returning_to_zone: bool = False
        self._return_target_x: float = x

        self.state: MikuState = MikuState.IDLE
        self._pre_fullscreen_state: MikuState = MikuState.IDLE
        self._pre_track_state: MikuState = MikuState.IDLE

        self.facing_right: bool = True
        self.walk_dir: int = 1
        self.state_timer: float = 3.0

        # Attached window state
        self.target_window_hwnd: int | None = None
        self._window_offset_x: float = 0.0
        self._ignore_hwnd_until_land: int | None = None
        self._can_stand_on_target_window: bool = True

        # Jump arc interpolation state
        self._jump_start: tuple[float, float] = (x, y)
        self._jump_end: tuple[float, float] = (x, y)
        self._jump_elapsed: float = 0.0
        self._jump_target_hwnd: int | None = None

        # Option A 5x3 mouse look tracker
        self.mouse_tracker = MouseLookTracker()

    @property
    def x(self) -> float:
        return self.body.x

    @property
    def y(self) -> float:
        return self.body.y

    @property
    def sit_anchor_height(self) -> float:
        """Vertical offset from sprite top down to Miku's hips when sitting (so legs dangle over edges)."""
        return self.miku_height * self.sit_hips_ratio

    def _current_anchor_height(self) -> float:
        """Return vertical anchor height: hips when sitting/sleeping, boots when standing."""
        if self.state in (
            MikuState.SIT_WINDOW,
            MikuState.SIT_TASKBAR,
            MikuState.SLEEP,
            MikuState.TRACK_MOUSE_SIT,
        ):
            return self.sit_anchor_height
        return float(self.miku_height)

    @property
    def needs_topmost(self) -> bool:
        """True when Miku should stay HWND_TOPMOST; False when bound behind other windows on target_window."""
        if self.target_window_hwnd is not None and self.state in (
            MikuState.SIT_WINDOW,
            MikuState.TRACK_MOUSE_SIT,
            MikuState.TRACK_MOUSE,
            MikuState.GREET,
        ):
            return False
        return True

    def set_size(self, width: int, height: int, work_area: Rect) -> None:
        """Update Miku's bounding box when scale changes, keeping her grounded."""
        old_bottom = self.body.y + self.miku_height
        self.miku_width = width
        self.miku_height = height
        self.body.y = min(old_bottom - height, float(work_area.bottom - height))
        self.body.x = max(float(work_area.left), min(float(work_area.right - width), self.body.x))

    def set_zones(self, zones: ZoneSettings) -> None:
        self.zones = zones
        if zones.full_screen:
            self._center_return_timer = None
            self._returning_to_zone = False

    def set_sit_only_mode(self, enabled: bool) -> None:
        self.sit_only_mode = bool(enabled)
        if self.sit_only_mode and self.state in (
            MikuState.WALK,
            MikuState.DANCE_MIKU,
            MikuState.SPECIAL_LEEK,
            MikuState.JUMP_TO_WINDOW,
        ):
            self._enter_state(MikuState.SIT_TASKBAR if self.target_window_hwnd is None else MikuState.SIT_WINDOW)

    def _enter_state(self, new_state: MikuState, duration: float | None = None) -> tuple[bool, bool]:
        """Transition to new_state and return (state_changed, zorder_changed)."""
        old_topmost = self.needs_topmost
        changed = self.state != new_state
        self.state = new_state

        if new_state != MikuState.SIT_WINDOW:
            if new_state not in (
                MikuState.TRACK_MOUSE,
                MikuState.TRACK_MOUSE_SIT,
                MikuState.GREET,
                MikuState.HIDDEN_FULLSCREEN,
            ):
                self.target_window_hwnd = None

        if duration is not None:
            self.state_timer = duration
        else:
            self.state_timer = self._default_duration(new_state)

        zorder_changed = old_topmost != self.needs_topmost
        return changed, zorder_changed

    def _default_duration(self, state: MikuState) -> float:
        if state == MikuState.IDLE:
            return self._rng.uniform(2.5, 5.5)
        if state == MikuState.WALK:
            return self._rng.uniform(2.0, 4.5)
        if state in (MikuState.SIT_TASKBAR, MikuState.SIT_WINDOW):
            return self._rng.uniform(5.0, 11.0)
        if state == MikuState.DANCE_MIKU:
            return self._rng.uniform(4.0, 7.0)
        if state == MikuState.SPECIAL_LEEK:
            return self._rng.uniform(3.0, 5.0)
        if state == MikuState.SLEEP:
            return self._rng.uniform(8.0, 15.0)
        if state == MikuState.GREET:
            return 0.9
        if state == MikuState.LAND:
            return 0.22
        if state == MikuState.JUMP_OFF_WINDOW:
            return 0.15
        return 3.0

    def on_click(self) -> TickEvents:
        """Handle single LMB click -> play greeting animation + sound."""
        events = TickEvents()
        if self.state in (MikuState.DRAG, MikuState.FALL, MikuState.HIDDEN_FULLSCREEN):
            return events
        if self.target_window_hwnd is not None and not self._can_stand_on_target_window:
            # Not enough headroom to stand on this window -> stay seated and still say hi!
            events.sounds.append("greet")
            return events
        changed, zch = self._enter_state(MikuState.GREET, duration=0.95)
        events.state_changed = changed
        events.zorder_changed = zch
        events.sounds.append("greet")
        return events

    def on_drag_start(self) -> TickEvents:
        """Handle LMB press+drag -> grab Miku."""
        events = TickEvents()
        self.target_window_hwnd = None
        self._ignore_hwnd_until_land = None
        self._center_return_timer = None
        self._returning_to_zone = False
        self.body.set_velocity(0.0, 0.0)
        changed, zch = self._enter_state(MikuState.DRAG)
        events.state_changed = changed
        events.zorder_changed = zch
        events.sounds.append("grab")
        return events

    def on_drag_move(self, x: float, y: float) -> None:
        if self.state == MikuState.DRAG:
            self.body.set_position(x, y)

    def on_drag_release(
        self,
        vx: float,
        vy: float,
        work_area: Rect,
        windows: list[WindowSnapshot],
    ) -> TickEvents:
        """Release Miku from drag: snap onto window top if dropped gently on one, else throw/fall."""
        events = TickEvents()
        if self.state != MikuState.DRAG:
            return events

        speed = math.hypot(vx, vy)
        # Gentle drop directly near a suitable window top edge -> sit immediately
        if speed < 280.0:
            win = self._find_snap_window(work_area, windows)
            if win is not None:
                self._attach_to_window(win, work_area)
                changed, zch = self._enter_state(MikuState.SIT_WINDOW)
                events.state_changed = changed
                events.zorder_changed = True or zch
                events.sounds.append("land")
                return events

        self.body.set_velocity(vx, vy)
        changed, zch = self._enter_state(MikuState.FALL)
        events.state_changed = changed
        events.zorder_changed = zch
        return events

    def on_fullscreen_changed(self, is_fullscreen: bool, work_area: Rect) -> TickEvents:
        """Auto-hide Miku on fullscreen apps and restore cleanly afterwards."""
        events = TickEvents()
        if is_fullscreen and self.state != MikuState.HIDDEN_FULLSCREEN:
            self._pre_fullscreen_state = self.state
            changed, zch = self._enter_state(MikuState.HIDDEN_FULLSCREEN)
            events.state_changed = changed
            events.zorder_changed = zch
        elif not is_fullscreen and self.state == MikuState.HIDDEN_FULLSCREEN:
            restore = self._pre_fullscreen_state
            if restore in (MikuState.DRAG, MikuState.FALL, MikuState.JUMP_TO_WINDOW, MikuState.HIDDEN_FULLSCREEN):
                restore = MikuState.IDLE
            if restore != MikuState.SIT_WINDOW:
                self.body.y = float(work_area.bottom - self.miku_height)
            changed, zch = self._enter_state(restore)
            events.state_changed = changed
            events.zorder_changed = zch
        return events

    def _find_snap_window(self, work_area: Rect, windows: list[WindowSnapshot]) -> WindowSnapshot | None:
        """Find a suitable window whose top edge is near Miku's hips or feet."""
        feet_y = self.body.y + self.miku_height
        hips_y = self.body.y + self.sit_anchor_height
        center_x = self.body.x + self.miku_width / 2.0
        for win in windows:
            if not is_window_suitable_for_sitting(
                win, self.miku_width, self.miku_height, work_area, sit_hips_ratio=self.sit_hips_ratio
            ):
                continue
            if win.rect.left <= center_x <= win.rect.right and (
                abs(hips_y - win.rect.top) <= 46 or abs(feet_y - win.rect.top) <= 46
            ):
                return win
        return None

    def _attach_to_window(self, win: WindowSnapshot, work_area: Rect) -> None:
        self.target_window_hwnd = win.hwnd
        self._center_return_timer = None
        self._returning_to_zone = False
        self._can_stand_on_target_window = can_stand_on_window(win, self.miku_height, work_area)
        clamped_x = clamp_x_on_window(self.body.x, self.miku_width, win.rect, work_area)
        self.body.set_position(clamped_x, float(win.rect.top - self.sit_anchor_height))
        self._window_offset_x = clamped_x - win.rect.left

    def _find_jump_candidate(self, work_area: Rect, windows: list[WindowSnapshot]) -> WindowSnapshot | None:
        """Find a nearby suitable window for an autonomous jump."""
        candidates: list[WindowSnapshot] = []
        miku_cx = self.body.x + self.miku_width / 2.0
        for win in windows:
            if not is_window_suitable_for_sitting(
                win, self.miku_width, self.miku_height, work_area, sit_hips_ratio=self.sit_hips_ratio
            ):
                continue
            # Do not autonomously jump onto windows located in the forbidden center zone
            if not is_x_in_allowed_zone(
                win.rect.center_x - self.miku_width / 2.0, self.miku_width, work_area, self.zones
            ):
                continue
            if abs(win.rect.center_x - miku_cx) <= 520:
                candidates.append(win)
        if not candidates:
            return None
        return self._rng.choice(candidates)

    def _start_jump_to_window(self, win: WindowSnapshot, work_area: Rect) -> None:
        target_x = clamp_x_on_window(
            win.rect.center_x - self.miku_width / 2.0,
            self.miku_width,
            win.rect,
            work_area,
        )
        target_y = float(win.rect.top - self.sit_anchor_height)
        self._jump_start = (self.body.x, self.body.y)
        self._jump_end = (target_x, target_y)
        self._jump_elapsed = 0.0
        self._jump_target_hwnd = win.hwnd
        self.facing_right = target_x >= self.body.x

    def _choose_next_autonomous_state(
        self,
        work_area: Rect,
        windows: list[WindowSnapshot],
        events: TickEvents,
    ) -> None:
        if self.sit_only_mode:
            target = MikuState.SIT_WINDOW if self.target_window_hwnd is not None else MikuState.SIT_TASKBAR
            changed, zch = self._enter_state(target)
            events.state_changed |= changed
            events.zorder_changed |= zch
            return

        # If currently sitting on a window, either keep sitting or jump off occasionally
        if self.target_window_hwnd is not None:
            roll = self._rng.random()
            if roll < 0.70:
                self.state_timer = self._default_duration(MikuState.SIT_WINDOW)
            else:
                self._trigger_jump_off(events)
            return

        # Small chance to jump onto a nearby suitable window from the taskbar
        if (
            windows
            and is_x_in_allowed_zone(self.body.x, self.miku_width, work_area, self.zones)
            and self._rng.random() < self.window_jump_chance
        ):
            candidate = self._find_jump_candidate(work_area, windows)
            if candidate is not None:
                self._start_jump_to_window(candidate, work_area)
                changed, zch = self._enter_state(MikuState.JUMP_TO_WINDOW, duration=self.JUMP_DURATION)
                events.state_changed |= changed
                events.zorder_changed |= zch
                events.sounds.append("jump")
                return

        # If currently waiting in the forbidden center, stay calm instead of wandering further away
        # Note: DANCE_MIKU and SPECIAL_LEEK are intentionally disabled for autonomous triggers (kept for later use)
        in_allowed = is_x_in_allowed_zone(self.body.x, self.miku_width, work_area, self.zones)
        choices = [
            (MikuState.IDLE, 0.34),
            (MikuState.WALK, 0.34 if in_allowed else 0.0),
            (MikuState.SIT_TASKBAR, 0.22),
            (MikuState.SLEEP, 0.10),
        ]
        total = sum(w for _, w in choices)
        pick = self._rng.random() * total
        acc = 0.0
        selected = MikuState.IDLE
        for st, w in choices:
            acc += w
            if pick <= acc:
                selected = st
                break

        if selected == MikuState.WALK:
            self.walk_dir = self._rng.choice([-1, 1])
            self.facing_right = self.walk_dir > 0
        elif selected == MikuState.DANCE_MIKU:
            events.sounds.append("dance")

        changed, zch = self._enter_state(selected)
        events.state_changed |= changed
        events.zorder_changed |= zch

    def _trigger_jump_off(self, events: TickEvents) -> None:
        self._ignore_hwnd_until_land = self.target_window_hwnd
        self.target_window_hwnd = None
        self.body.set_velocity(self._rng.uniform(-110.0, 110.0), -260.0)
        changed, zch = self._enter_state(MikuState.FALL)
        events.state_changed |= changed
        events.zorder_changed |= True or zch
        events.sounds.append("jump")

    def update(
        self,
        dt: float,
        work_area: Rect,
        windows: list[WindowSnapshot],
        cursor_pos: Point | None = None,
        head_anchor: tuple[float, float] = (0.5, 0.30),
    ) -> TickEvents:
        """Advance FSM state by dt seconds."""
        events = TickEvents()
        if dt <= 0 or self.state in (MikuState.DRAG, MikuState.HIDDEN_FULLSCREEN):
            return events

        # 1. If attached to a window, validate window state & sync position
        if self.target_window_hwnd is not None and self.state in (
            MikuState.SIT_WINDOW,
            MikuState.TRACK_MOUSE,
            MikuState.TRACK_MOUSE_SIT,
            MikuState.GREET,
        ):
            win = next((w for w in windows if w.hwnd == self.target_window_hwnd), None)
            if win is None or not is_window_suitable_for_sitting(
                win, self.miku_width, self.miku_height, work_area, sit_hips_ratio=self.sit_hips_ratio
            ):
                self._trigger_jump_off(events)
                return events

            new_x = win.rect.left + self._window_offset_x
            if not is_miku_within_window_bounds(new_x, self.miku_width, win.rect, work_area):
                self._trigger_jump_off(events)
                return events

            self._can_stand_on_target_window = can_stand_on_window(win, self.miku_height, work_area)
            # If window moved up so there's room to sit but NOT to stand -> sit down instead of clipping!
            if not self._can_stand_on_target_window and self.state in (MikuState.TRACK_MOUSE, MikuState.GREET):
                changed, zch = self._enter_state(MikuState.SIT_WINDOW)
                events.state_changed |= changed
                events.zorder_changed |= zch

            self.body.set_position(new_x, float(win.rect.top - self._current_anchor_height()))

        # 2. Active physics fall
        if self.state == MikuState.FALL:
            res = self.body.step(
                dt,
                self.miku_width,
                self.miku_height,
                work_area,
                windows=windows,
                ignore_hwnd=self._ignore_hwnd_until_land,
                sit_hips_ratio=self.sit_hips_ratio,
            )
            if res.landed:
                self._ignore_hwnd_until_land = None
                events.sounds.append("land")
                if res.landed_on_window is not None:
                    self._attach_to_window(res.landed_on_window, work_area)
                    changed, zch = self._enter_state(MikuState.SIT_WINDOW)
                    events.state_changed |= changed
                    events.zorder_changed |= True or zch
                else:
                    changed, zch = self._enter_state(MikuState.LAND)
                    events.state_changed |= changed
                    events.zorder_changed |= zch
            return events

        # 3. Autonomous jump arc onto target window
        if self.state == MikuState.JUMP_TO_WINDOW:
            self._jump_elapsed += dt
            t = min(1.0, self._jump_elapsed / self.JUMP_DURATION)
            sx, sy = self._jump_start
            ex, ey = self._jump_end
            arc_height = 75.0 * math.sin(t * math.pi)
            self.body.set_position(sx + (ex - sx) * t, sy + (ey - sy) * t - arc_height)
            if t >= 1.0:
                win = next((w for w in windows if w.hwnd == self._jump_target_hwnd), None)
                if win is not None and is_window_suitable_for_sitting(
                    win, self.miku_width, self.miku_height, work_area, sit_hips_ratio=self.sit_hips_ratio
                ):
                    self._attach_to_window(win, work_area)
                    changed, zch = self._enter_state(MikuState.SIT_WINDOW)
                    events.state_changed |= changed
                    events.zorder_changed |= True or zch
                    events.sounds.append("land")
                else:
                    changed, zch = self._enter_state(MikuState.FALL)
                    events.state_changed |= changed
                    events.zorder_changed |= zch
            return events

        # 4. Mouse proximity tracking (Option A look-grid: seated when sitting, standing when idle)
        if cursor_pos is not None and self.state in (
            MikuState.IDLE,
            MikuState.SIT_TASKBAR,
            MikuState.SIT_WINDOW,
            MikuState.TRACK_MOUSE,
            MikuState.TRACK_MOUSE_SIT,
        ):
            hx = self.body.x + self.miku_width * head_anchor[0]
            hy = self.body.y + self.miku_height * head_anchor[1]
            dx = cursor_pos.x - hx
            dy = cursor_pos.y - hy
            was_active = self.mouse_tracker.is_active
            self.mouse_tracker.update(dt, dx, dy)
            if self.mouse_tracker.is_active and self.state not in (
                MikuState.TRACK_MOUSE,
                MikuState.TRACK_MOUSE_SIT,
            ):
                self._pre_track_state = self.state
                is_sitting = self.state in (MikuState.SIT_TASKBAR, MikuState.SIT_WINDOW)
                next_track = MikuState.TRACK_MOUSE_SIT if is_sitting else MikuState.TRACK_MOUSE
                changed, zch = self._enter_state(next_track)
                events.state_changed |= changed
                events.zorder_changed |= zch
                return events
            if (
                not self.mouse_tracker.is_active
                and was_active
                and self.state in (MikuState.TRACK_MOUSE, MikuState.TRACK_MOUSE_SIT)
            ):
                restore = (
                    MikuState.SIT_WINDOW
                    if self.target_window_hwnd is not None
                    else self._pre_track_state
                )
                changed, zch = self._enter_state(restore)
                events.state_changed |= changed
                events.zorder_changed |= zch
                return events
            if self.state in (MikuState.TRACK_MOUSE, MikuState.TRACK_MOUSE_SIT):
                return events

        # 5. Grounding alignment & screen-zone return logic on taskbar
        if self.target_window_hwnd is None:
            if self.state in (MikuState.SIT_TASKBAR, MikuState.SLEEP, MikuState.TRACK_MOUSE_SIT):
                # Seat hips right on the top edge of the taskbar so legs dangle naturally
                self.body.y = float(work_area.bottom - self.sit_anchor_height)
            elif self.state in (
                MikuState.IDLE,
                MikuState.LAND,
                MikuState.GREET,
                MikuState.DANCE_MIKU,
                MikuState.SPECIAL_LEEK,
                MikuState.TRACK_MOUSE,
            ):
                self.body.y = float(work_area.bottom - self.miku_height)

            # Check whether Miku is outside allowed zones on the taskbar (moved or fallen to center)
            if not self._returning_to_zone:
                if is_x_in_allowed_zone(self.body.x, self.miku_width, work_area, self.zones):
                    self._center_return_timer = None
                else:
                    if self._center_return_timer is None:
                        self._center_return_timer = self._rng.uniform(5.0, 15.0)
                    else:
                        self._center_return_timer -= dt
                        if self._center_return_timer <= 0.0:
                            self._center_return_timer = None
                            self._return_target_x = nearest_zone_target_x(
                                self.body.x, self.miku_width, work_area, self.zones
                            )
                            self._returning_to_zone = True
                            self.walk_dir = 1 if self._return_target_x >= self.body.x else -1
                            self.facing_right = self.walk_dir > 0
                            changed, zch = self._enter_state(MikuState.WALK, duration=30.0)
                            events.state_changed |= changed
                            events.zorder_changed |= zch

        # 5b. Walking along taskbar (either returning to nearest zone, or patrolling inside allowed zone)
        if self.state == MikuState.WALK:
            if self._returning_to_zone:
                step = self.WALK_SPEED * dt
                diff = self._return_target_x - self.body.x
                if abs(diff) <= step:
                    self.body.set_position(self._return_target_x, float(work_area.bottom - self.miku_height))
                    self._returning_to_zone = False
                    self._center_return_timer = None
                    target = MikuState.SIT_TASKBAR if self.sit_only_mode else MikuState.IDLE
                    changed, zch = self._enter_state(target)
                    events.state_changed |= changed
                    events.zorder_changed |= zch
                    return events
                self.walk_dir = 1 if diff > 0 else -1
                self.facing_right = self.walk_dir > 0
                next_x = self.body.x + self.walk_dir * step
                self.body.set_position(next_x, float(work_area.bottom - self.miku_height))
                return events

            min_x, max_x = get_walk_bounds_for_x(self.body.x, self.miku_width, work_area, self.zones)
            if max_x <= min_x + 2.0:
                self.body.set_position(min_x, float(work_area.bottom - self.miku_height))
                changed, zch = self._enter_state(MikuState.IDLE)
                events.state_changed |= changed
                events.zorder_changed |= zch
                return events

            next_x = self.body.x + self.walk_dir * self.WALK_SPEED * dt
            if next_x <= min_x:
                next_x = min_x
                self.walk_dir = 1
                self.facing_right = True
            elif next_x >= max_x:
                next_x = max_x
                self.walk_dir = -1
                self.facing_right = False
            self.body.set_position(next_x, float(work_area.bottom - self.miku_height))

        # 6. Timed state expiration
        self.state_timer -= dt
        if self.state_timer <= 0.0:
            if self.state == MikuState.LAND:
                target = MikuState.SIT_TASKBAR if self.sit_only_mode else MikuState.IDLE
                changed, zch = self._enter_state(target)
                events.state_changed |= changed
                events.zorder_changed |= zch
            elif self.state == MikuState.GREET:
                target = (
                    MikuState.SIT_WINDOW
                    if self.target_window_hwnd is not None
                    else (MikuState.SIT_TASKBAR if self.sit_only_mode else MikuState.IDLE)
                )
                changed, zch = self._enter_state(target)
                events.state_changed |= changed
                events.zorder_changed |= zch
            else:
                self._choose_next_autonomous_state(work_area, windows, events)

        return events
