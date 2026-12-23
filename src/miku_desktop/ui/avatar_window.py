"""Frameless transparent desktop avatar window with adaptive FPS, drag/throw, and no RMB menu."""

from __future__ import annotations

import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QContextMenuEvent, QCursor, QMouseEvent, QPainter, QPaintEvent, QRadialGradient
from PySide6.QtWidgets import QWidget

from miku_desktop.assets.sprite_manager import SpriteManager
from miku_desktop.audio.music_monitor import WasapiMusicMonitor
from miku_desktop.audio.sound_manager import SoundManager
from miku_desktop.config import AppConfig
from miku_desktop.core.fsm import MikuFSM, MikuState
from miku_desktop.core.geometry import Point, Rect, WindowSnapshot
from miku_desktop.core.physics import DragVelocityTracker, GrabPendulum
from miku_desktop.core.zones import ZoneSettings, get_edge_overhangs
from miku_desktop.win32.types import WindowProvider
from miku_desktop.win32.zorder import ZOrderManager


class AvatarWindow(QWidget):
    """Transparent always-on-top / Z-order-aware widget rendering Hatsune Miku."""

    ACTIVE_TICK_MS = 33       # ~30 FPS for calm desktop animations (minimal CPU)
    MOTION_TICK_MS = 16       # ~60 FPS ONLY while dragging or falling for zero-stutter motion
    FULLSCREEN_POLL_MS = 450  # lightweight check when enabled
    WINDOW_SCAN_INTERVAL = 0.25
    ZORDER_CHECK_INTERVAL = 0.40
    DRAG_THRESHOLD_PX = 6

    def __init__(
        self,
        config: AppConfig,
        sprite_manager: SpriteManager,
        sound_manager: SoundManager,
        window_provider: WindowProvider,
        zorder_manager: ZOrderManager,
        music_monitor: WasapiMusicMonitor | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._sprites = sprite_manager
        self._audio = sound_manager
        self._win_provider = window_provider
        self._zorder = zorder_manager
        self._music_monitor = music_monitor
        self._last_music_playing: bool = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        w, h = self._sprites.scaled_size()
        self.resize(w, h)

        work_area = self._win_provider.get_work_area()
        zones = ZoneSettings(
            full_screen=config.zone_full_screen,
            left_enabled=config.zone_left_enabled,
            right_enabled=config.zone_right_enabled,
            left_pct=config.zone_left_pct,
            right_pct=config.zone_right_pct,
        )
        left_oh, right_oh = get_edge_overhangs(work_area, w, zones)
        start_x = float(config.last_x) if config.last_x is not None else float(work_area.right - w - 120)
        start_y = float(config.last_y) if config.last_y is not None else float(work_area.bottom - h)
        start_x = max(float(work_area.left) - left_oh, min(float(work_area.right - w) + right_oh, start_x))
        start_y = max(float(work_area.top), min(float(work_area.bottom - h), start_y))

        self.fsm = MikuFSM(
            x=start_x,
            y=start_y,
            miku_width=w,
            miku_height=h,
            sit_only_mode=config.sit_only_mode,
            dance_enabled=config.dance_enabled,
            sit_hips_ratio=self._sprites.sit_hips_ratio,
            zones=zones,
        )
        self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))

        # Animation playback state
        self._anim_frame_idx = 0
        self._anim_accum = 0.0
        self._current_pixmap = self._sprites.get_frame(self.fsm.state.value, 0)

        # Pointer drag/click & physical pendulum swing state
        self._lmb_pressed = False
        self._is_dragging = False
        self._press_global_pos = QPoint()
        self._drag_offset = QPoint()
        self._pending_drag_pos: QPoint | None = None
        self._grab_pivot = QPoint(w // 2, int(h * 0.30))
        self._last_drag_global_x: int = 0
        self._vel_tracker = DragVelocityTracker(max_speed=1550.0)
        self._pendulum = GrabPendulum()
        self._render_angle_deg: float = 0.0

        # Cached desktop windows to avoid scanning every frame
        self._cached_windows: list[WindowSnapshot] = []
        self._last_window_scan = 0.0
        self._last_zorder_check = 0.0
        self._last_tick_time = time.perf_counter()
        self._last_painted_pos = (int(round(self.fsm.x)), int(round(self.fsm.y)))
        self._last_painted_key: tuple[str, int, bool] | None = None
        self._last_painted_angle: float = 0.0
        self._last_shadow_visible: bool = False
        self._high_fps_mode: bool = False

        # Pre-warm interactive sprites at startup so grabbing/clicking never stalls on PNG decode
        self._sprites.preload()

        # Main render/logic timer (stopped completely when hidden)
        self._tick_timer = QTimer(self)
        self._tick_timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._tick_timer.timeout.connect(self._on_tick)

        # Lightweight fullscreen monitor timer (only active while enabled)
        self._fs_timer = QTimer(self)
        self._fs_timer.setTimerType(Qt.TimerType.VeryCoarseTimer)
        self._fs_timer.timeout.connect(self._check_fullscreen)

    @property
    def tick_timer(self) -> QTimer:
        return self._tick_timer

    def _own_hwnds(self) -> set[int]:
        try:
            return {int(self.winId())}
        except Exception:
            return set()

    def _sync_music_monitor_pause(self) -> None:
        if self._music_monitor is None:
            return
        self._music_monitor.set_volume_threshold_pct(self._config.dance_volume_threshold)
        should_pause = (
            not self._config.enabled
            or self._config.sit_only_mode
            or not self._config.dance_enabled
            or self.fsm.state == MikuState.HIDDEN_FULLSCREEN
        )
        self._music_monitor.set_paused(should_pause)
        if should_pause and self._last_music_playing:
            self._last_music_playing = False
            self.fsm.set_music_playing(False)

    def start(self) -> None:
        if self._config.enabled:
            self.show()
            self._last_tick_time = time.perf_counter()
            self._tick_timer.start(self.ACTIVE_TICK_MS)
            self._fs_timer.start(self.FULLSCREEN_POLL_MS)
            self._sync_zorder(force=True)
            self._sync_music_monitor_pause()
        else:
            self.stop_and_hide()

    def stop_and_hide(self) -> None:
        self._tick_timer.stop()
        self._fs_timer.stop()
        if self._music_monitor is not None:
            self._music_monitor.set_paused(True)
        self._last_music_playing = False
        self.fsm.set_music_playing(False)
        self.hide()

    def apply_config(self, cfg: AppConfig) -> None:
        """Apply updated settings immediately (scale, volume, mute, sit_only, enabled)."""
        self._config = cfg
        self._sprites.set_scale(cfg.scale)
        self._audio.set_volume(cfg.volume)
        self._audio.set_muted(cfg.muted)
        self.fsm.set_sit_only_mode(cfg.sit_only_mode)
        self.fsm.set_dance_enabled(cfg.dance_enabled)
        if self._music_monitor is not None:
            self._music_monitor.set_volume_threshold_pct(cfg.dance_volume_threshold)
        self.fsm.set_zones(
            ZoneSettings(
                full_screen=cfg.zone_full_screen,
                left_enabled=cfg.zone_left_enabled,
                right_enabled=cfg.zone_right_enabled,
                left_pct=cfg.zone_left_pct,
                right_pct=cfg.zone_right_pct,
            )
        )

        w, h = self._sprites.scaled_size()
        if self.width() != w or self.height() != h:
            work_area = self._win_provider.get_work_area()
            self.fsm.set_size(w, h, work_area)
            self.resize(w, h)
            self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))
            self._sprites.preload()
            self._last_painted_key = None

        if cfg.enabled:
            if not self.isVisible() and self.fsm.state != MikuState.HIDDEN_FULLSCREEN:
                self.show()
            if self.fsm.state != MikuState.HIDDEN_FULLSCREEN and not self._tick_timer.isActive():
                self._last_tick_time = time.perf_counter()
                self._tick_timer.start(self.ACTIVE_TICK_MS)
            if not self._fs_timer.isActive():
                self._fs_timer.start(self.FULLSCREEN_POLL_MS)
            self._sync_zorder(force=True)
            self._sync_music_monitor_pause()
            self.update()
        else:
            self.stop_and_hide()

    def notify_window_event(self, hwnd: int, force_zorder: bool = False) -> None:
        """Called by WinEventHookManager when a window moves/activates/closes."""
        if not self._config.enabled:
            return
        if self.fsm.target_window_hwnd == hwnd or force_zorder:
            self._last_window_scan = 0.0
            if self.fsm.target_window_hwnd is not None and not self.fsm.needs_topmost:
                self._sync_zorder(force=force_zorder)
            elif force_zorder and self.fsm.needs_topmost and self.fsm.state != MikuState.HIDDEN_FULLSCREEN:
                # Foreground switch (e.g. clicking taskbar / Alt-Tab) can raise Shell_TrayWnd
                # above Miku; immediately re-assert topmost so her legs stay above the taskbar.
                self._sync_zorder(force=True)

    def _sync_zorder(self, force: bool = False) -> None:
        try:
            hwnd = int(self.winId())
        except Exception:
            return
        self._zorder.sync(
            miku_hwnd=hwnd,
            needs_topmost=self.fsm.needs_topmost,
            target_hwnd=self.fsm.target_window_hwnd,
            force=force,
        )

    def _check_fullscreen(self) -> None:
        if not self._config.enabled:
            return
        is_fs = self._win_provider.is_fullscreen_app_active(exclude_hwnds=self._own_hwnds())
        work_area = self._win_provider.get_work_area()
        ev = self.fsm.on_fullscreen_changed(is_fs, work_area)
        if not ev.state_changed:
            return
        if self.fsm.state == MikuState.HIDDEN_FULLSCREEN:
            self._tick_timer.stop()
            self._sync_music_monitor_pause()
            self.hide()
        else:
            self.move(int(round(self.fsm.x)), int(round(self.fsm.y)))
            self.show()
            self._last_tick_time = time.perf_counter()
            self._tick_timer.start(self.ACTIVE_TICK_MS)
            self._sync_zorder(force=True)
            self._sync_music_monitor_pause()

    def _get_windows_for_tick(self, now: float) -> list[WindowSnapshot]:
        # Fast path: when sitting or dancing on a window, only query that single HWND
        if self.fsm.target_window_hwnd is not None and self.fsm.state in (
            MikuState.SIT_WINDOW,
            MikuState.STAND_UP,
            MikuState.DANCE_MIKU,
            MikuState.TRACK_MOUSE,
            MikuState.TRACK_MOUSE_SIT,
            MikuState.GREET,
        ):
            snap = self._win_provider.get_window_snapshot(self.fsm.target_window_hwnd)
            return [snap] if snap is not None else []

        if (now - self._last_window_scan) >= self.WINDOW_SCAN_INTERVAL:
            self._cached_windows = self._win_provider.list_visible_windows(exclude_hwnds=self._own_hwnds())
            self._last_window_scan = now
        return self._cached_windows

    def _set_high_fps(self, enabled: bool) -> None:
        """Switch to 60 FPS PreciseTimer during drag/fall and back to 30 FPS CoarseTimer when calm."""
        if enabled == self._high_fps_mode:
            return
        self._high_fps_mode = enabled
        if self._tick_timer.isActive():
            self._tick_timer.setTimerType(
                Qt.TimerType.PreciseTimer if enabled else Qt.TimerType.CoarseTimer
            )
            self._tick_timer.setInterval(self.MOTION_TICK_MS if enabled else self.ACTIVE_TICK_MS)

    def _on_tick(self) -> None:
        if not self._config.enabled or self.fsm.state == MikuState.HIDDEN_FULLSCREEN:
            self._tick_timer.stop()
            return

        now = time.perf_counter()
        dt = min(0.08, max(0.001, now - self._last_tick_time))
        self._last_tick_time = now

        # Fast-path while actively dragging: ZERO WinAPI/EnumWindows/Z-order overhead!
        if self._is_dragging and self.fsm.state == MikuState.DRAG:
            self._set_high_fps(True)
            if self._pending_drag_pos is not None:
                pos = self._pending_drag_pos
                self._pending_drag_pos = None
                if (pos.x(), pos.y()) != self._last_painted_pos:
                    self.move(pos)
                    self._last_painted_pos = (pos.x(), pos.y())

            self._render_angle_deg = self._pendulum.step(dt)

            meta = self._sprites.get_meta("drag")
            fps = meta.fps if meta else 12
            frame_count = meta.frame_count if meta else 1
            self._anim_accum += dt
            step = 1.0 / max(1, fps)
            while self._anim_accum >= step:
                self._anim_accum -= step
                self._anim_frame_idx = (self._anim_frame_idx + 1) % frame_count

            frame_key = ("drag", self._anim_frame_idx, False)
            angle_changed = abs(self._render_angle_deg - self._last_painted_angle) >= 0.15
            if frame_key != self._last_painted_key or angle_changed:
                self._current_pixmap = self._sprites.get_frame("drag", self._anim_frame_idx, flip_x=False)
                self._last_painted_key = frame_key
                self._last_painted_angle = self._render_angle_deg
                self._last_shadow_visible = False
                self.update()
            return

        self._set_high_fps(self.fsm.state == MikuState.FALL)

        if self._music_monitor is not None:
            music_now = self._music_monitor.is_music_playing
            if music_now != self._last_music_playing:
                self._last_music_playing = music_now
                m_ev = self.fsm.set_music_playing(music_now)
                if m_ev.state_changed:
                    self._anim_frame_idx = 0
                    self._anim_accum = 0.0
                if m_ev.zorder_changed:
                    self._sync_zorder(force=True)
                    self._last_zorder_check = now

        work_area = self._win_provider.get_work_area()
        windows = self._get_windows_for_tick(now)

        qpos = QCursor.pos()
        cursor_pt = Point(float(qpos.x()), float(qpos.y()))

        active_head_anchor = (
            self._sprites.sit_head_anchor
            if self.fsm.state in (MikuState.SIT_TASKBAR, MikuState.SIT_WINDOW, MikuState.TRACK_MOUSE_SIT)
            else self._sprites.head_anchor
        )
        events = self.fsm.update(
            dt=dt,
            work_area=work_area,
            windows=windows,
            cursor_pos=cursor_pt,
            head_anchor=active_head_anchor,
        )

        for snd in events.sounds:
            self._audio.play(snd)

        if events.state_changed:
            self._anim_frame_idx = 0
            self._anim_accum = 0.0

        if events.zorder_changed:
            self._sync_zorder(force=True)
            self._last_zorder_check = now
        elif (now - self._last_zorder_check) >= self.ZORDER_CHECK_INTERVAL:
            # Throttled Z-order guard (~2.5 Hz) to avoid walking HWNDs every frame
            self._sync_zorder(force=False)
            self._last_zorder_check = now

        # Advance animation frame
        anim_name = self.fsm.state.value
        if self.fsm.state in (MikuState.TRACK_MOUSE, MikuState.TRACK_MOUSE_SIT):
            frame_idx = self.fsm.mouse_tracker.frame_index
            flip_x = False
        else:
            meta = self._sprites.get_meta(anim_name)
            fps = meta.fps if meta else 16
            frame_count = meta.frame_count if meta else 1
            loop = meta.loop if meta else True
            self._anim_accum += dt
            step = 1.0 / max(1, fps)
            while self._anim_accum >= step:
                self._anim_accum -= step
                if loop:
                    self._anim_frame_idx = (self._anim_frame_idx + 1) % frame_count
                else:
                    self._anim_frame_idx = min(frame_count - 1, self._anim_frame_idx + 1)
            frame_idx = self._anim_frame_idx
            flip_x = (
                self.fsm.state in (MikuState.WALK, MikuState.TURN_TO_WALK, MikuState.STOP_WALK)
                and not self.fsm.facing_right
            )

        # Update window position only when moved
        nx, ny = int(round(self.fsm.x)), int(round(self.fsm.y))
        if (nx, ny) != self._last_painted_pos:
            self.move(nx, ny)
            self._last_painted_pos = (nx, ny)

        # Update physical pendulum angle during DRAG, subtle cartoon lean in FALL, or upright immediately on ground
        prev_angle = self._render_angle_deg
        if self._is_dragging and self.fsm.state == MikuState.DRAG:
            self._render_angle_deg = self._pendulum.step(dt)
        elif self.fsm.state == MikuState.FALL:
            # Playful cartoon tilt leaning into horizontal travel during throw arc
            target_lean = max(-16.0, min(16.0, self.fsm.body.vx * 0.014))
            self._render_angle_deg += (target_lean - self._render_angle_deg) * min(1.0, dt * 10.0)
        else:
            # Grounded / standing / sitting -> snap upright immediately so shadow appears with zero lag
            self._render_angle_deg = 0.0
            self._pendulum.angle_rad = 0.0
            self._pendulum.angular_vel = 0.0

        # Repaint when frame, physical swing angle, or contact shadow visibility changed
        frame_key = (anim_name, frame_idx, flip_x)
        shadow_visible = self.should_draw_ground_shadow()
        angle_changed = abs(self._render_angle_deg - self._last_painted_angle) >= 0.15
        shadow_changed = shadow_visible != self._last_shadow_visible
        if frame_key != self._last_painted_key or angle_changed or shadow_changed:
            self._current_pixmap = self._sprites.get_frame(anim_name, frame_idx, flip_x=flip_x)
            self._last_painted_key = frame_key
            self._last_painted_angle = self._render_angle_deg
            self._last_shadow_visible = shadow_visible
            self.update()

    # --- Mouse interaction (LMB click = greet, LMB drag = grab/throw, RMB = ignored) ---

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._lmb_pressed = True
            self._is_dragging = False
            gpos = event.globalPosition().toPoint()
            lpos = event.position().toPoint()
            self._press_global_pos = gpos
            self._drag_offset = gpos - self.pos()
            self._grab_pivot = QPoint(
                max(0, min(self.width(), lpos.x())),
                max(0, min(self.height(), lpos.y())),
            )
            self._vel_tracker.clear()
            self._vel_tracker.add_sample(float(self.x()), float(self.y()), time.perf_counter())
            event.accept()
            return
        # Explicitly ignore right-click and other buttons (no context menu on Miku)
        event.ignore()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._lmb_pressed:
            return
        gpos = event.globalPosition().toPoint()
        if not self._is_dragging:
            delta = gpos - self._press_global_pos
            if abs(delta.x()) + abs(delta.y()) >= self.DRAG_THRESHOLD_PX:
                self._is_dragging = True
                self._last_drag_global_x = gpos.x()
                grab_y_ratio = self._grab_pivot.y() / max(1.0, float(self.height()))
                self._pendulum.reset(grab_y_ratio=grab_y_ratio)
                self._render_angle_deg = 0.0
                ev = self.fsm.on_drag_start()
                for snd in ev.sounds:
                    self._audio.play(snd)
                if ev.zorder_changed:
                    self._sync_zorder(force=True)
                self._anim_frame_idx = 0
                self._last_painted_key = None
                self._set_high_fps(True)

        if self._is_dragging:
            dx = gpos.x() - self._last_drag_global_x
            self._last_drag_global_x = gpos.x()
            if dx != 0:
                self._render_angle_deg = self._pendulum.apply_drag_delta(float(dx))
            new_pos = gpos - self._drag_offset
            self.fsm.on_drag_move(float(new_pos.x()), float(new_pos.y()))
            # Coalesce OS move + layered-window repaint to 60 FPS tick to prevent 1000Hz mouse DWM stutter!
            self._pending_drag_pos = new_pos
            self._vel_tracker.add_sample(float(new_pos.x()), float(new_pos.y()), time.perf_counter())
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self._lmb_pressed:
            event.ignore()
            return

        self._lmb_pressed = False
        if self._is_dragging:
            self._is_dragging = False
            if self._pending_drag_pos is not None:
                self.move(self._pending_drag_pos)
                self._last_painted_pos = (self._pending_drag_pos.x(), self._pending_drag_pos.y())
                self._pending_drag_pos = None
            vx, vy = self._vel_tracker.compute_velocity()
            mass_scale = self.fsm.body.cfg.throw_mass_scale
            vx *= mass_scale
            vy *= mass_scale
            work_area = self._win_provider.get_work_area()
            windows = self._win_provider.list_visible_windows(exclude_hwnds=self._own_hwnds())
            self._cached_windows = windows
            self._last_window_scan = time.perf_counter()
            ev = self.fsm.on_drag_release(vx, vy, work_area, windows)
            for snd in ev.sounds:
                self._audio.play(snd)
            if ev.zorder_changed:
                self._sync_zorder(force=True)
            self._anim_frame_idx = 0
            self._last_painted_key = None
        else:
            ev = self.fsm.on_click()
            for snd in ev.sounds:
                self._audio.play(snd)
            self._anim_frame_idx = 0
            self._last_painted_key = None
        event.accept()

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        """No context menu on Miku by design."""
        event.ignore()

    STANDING_SHADOW_STATES = frozenset(
        {
            MikuState.IDLE,
            MikuState.TURN_TO_WALK,
            MikuState.WALK,
            MikuState.STOP_WALK,
            MikuState.LAND,
            MikuState.GREET,
            MikuState.DANCE_MIKU,
            MikuState.SPECIAL_LEEK,
            MikuState.TRACK_MOUSE,
        }
    )

    def should_draw_ground_shadow(self) -> bool:
        """Return True when Miku is standing on a surface so a soft contact shadow grounds her immediately."""
        return (
            not self._is_dragging
            and self.fsm.state in self.STANDING_SHADOW_STATES
        )

    def paintEvent(self, _event: QPaintEvent) -> None:
        if self._current_pixmap is None or self._current_pixmap.isNull():
            return
        painter = QPainter(self)

        # Draw soft elliptical contact shadow under Miku's feet when standing
        if self.should_draw_ground_shadow():
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            w = float(self.width())
            h = float(self.height())
            cx = w * 0.5
            cy = h * 0.962
            rx = w * 0.21
            ry = h * 0.032
            grad = QRadialGradient(QPointF(cx, cy), rx)
            grad.setColorAt(0.0, QColor(0, 0, 0, 115))
            grad.setColorAt(0.55, QColor(0, 0, 0, 52))
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawEllipse(QRectF(cx - rx, cy - ry, rx * 2.0, ry * 2.0))

        if abs(self._render_angle_deg) >= 0.15:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            px = float(self._grab_pivot.x())
            py = float(self._grab_pivot.y())
            painter.translate(px, py)
            painter.rotate(self._render_angle_deg)
            painter.translate(-px, -py)
        else:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawPixmap(0, 0, self._current_pixmap)
        painter.end()
