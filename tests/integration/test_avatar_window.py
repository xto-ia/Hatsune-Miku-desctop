"""pytest-qt integration tests for AvatarWindow (click vs drag, no RMB menu, timer pause on hide)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent

from miku_desktop.assets.sprite_manager import SpriteManager
from miku_desktop.audio.sound_manager import SoundManager
from miku_desktop.config import AppConfig
from miku_desktop.core.fsm import MikuState
from miku_desktop.core.geometry import Rect, WindowSnapshot
from miku_desktop.ui.avatar_window import AvatarWindow
from miku_desktop.win32.zorder import ZOrderManager


class FakeWindowProvider:
    def __init__(self, work_area: Rect, windows: list[WindowSnapshot] | None = None) -> None:
        self._work = work_area
        self._windows = windows or []
        self.fullscreen = False

    def get_work_area(self) -> Rect:
        return self._work

    def get_screen_rect(self) -> Rect:
        return Rect(0, 0, self._work.right, self._work.bottom + 40)

    def list_visible_windows(self, exclude_hwnds: set[int] | None = None) -> list[WindowSnapshot]:
        return list(self._windows)

    def get_window_snapshot(self, hwnd: int) -> WindowSnapshot | None:
        return next((w for w in self._windows if w.hwnd == hwnd), None)

    def is_fullscreen_app_active(self, exclude_hwnds: set[int] | None = None) -> bool:
        return self.fullscreen


class DummyZOrderBackend:
    def set_topmost(self, miku_hwnd: int) -> None:
        pass

    def place_above_window(self, miku_hwnd: int, target_hwnd: int) -> None:
        pass

    def is_immediately_above(self, miku_hwnd: int, target_hwnd: int) -> bool:
        return True

    def is_above_taskbar(self, miku_hwnd: int) -> bool:
        return True


def _make_avatar(qtbot, temp_assets_dir: Path, work_area: Rect, cfg: AppConfig | None = None) -> AvatarWindow:
    config = cfg or AppConfig(enabled=True, muted=True)
    sprites = SpriteManager(temp_assets_dir / "sprites", scale=config.scale)
    audio = SoundManager(temp_assets_dir / "audio", volume=config.volume, muted=config.muted)
    provider = FakeWindowProvider(work_area)
    zorder = ZOrderManager(backend=DummyZOrderBackend())
    win = AvatarWindow(config, sprites, audio, provider, zorder)
    qtbot.addWidget(win)
    return win


def test_avatar_lmb_click_triggers_greet(qtbot, temp_assets_dir: Path, work_area: Rect) -> None:
    win = _make_avatar(qtbot, temp_assets_dir, work_area)
    win.start()
    qtbot.mouseClick(win, Qt.MouseButton.LeftButton, pos=QPoint(32, 32))
    assert win.fsm.state == MikuState.GREET
    win.stop_and_hide()


def test_avatar_has_no_context_menu_on_rmb(qtbot, temp_assets_dir: Path, work_area: Rect) -> None:
    win = _make_avatar(qtbot, temp_assets_dir, work_area)
    assert win.contextMenuPolicy() == Qt.ContextMenuPolicy.NoContextMenu
    ev = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(20, 20), QPoint(20, 20))
    win.contextMenuEvent(ev)
    assert ev.isAccepted() is False


def test_avatar_stops_timer_when_disabled(qtbot, temp_assets_dir: Path, work_area: Rect) -> None:
    win = _make_avatar(qtbot, temp_assets_dir, work_area)
    win.start()
    assert win.tick_timer.isActive() is True

    win.apply_config(AppConfig(enabled=False, muted=True))
    assert win.tick_timer.isActive() is False
    assert win.isVisible() is False


def test_avatar_ground_shadow_only_when_standing(qtbot, temp_assets_dir: Path, work_area: Rect) -> None:
    win = _make_avatar(qtbot, temp_assets_dir, work_area)
    win.fsm.state = MikuState.IDLE
    assert win.should_draw_ground_shadow() is True

    win.fsm.state = MikuState.WALK
    assert win.should_draw_ground_shadow() is True

    win.fsm.state = MikuState.SIT_WINDOW
    assert win.should_draw_ground_shadow() is False

    win.fsm.state = MikuState.FALL
    assert win.should_draw_ground_shadow() is False
