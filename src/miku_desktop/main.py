"""Application entry point for Hatsune Miku Desktop Mascot."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from miku_desktop.assets.sprite_manager import SpriteManager
from miku_desktop.audio.music_monitor import WasapiMusicMonitor
from miku_desktop.audio.sound_manager import SoundManager
from miku_desktop.config import AppConfig, load_config, save_config
from miku_desktop.paths import get_audio_dir, get_config_path, get_icons_dir, get_sprites_dir
from miku_desktop.ui.avatar_window import AvatarWindow
from miku_desktop.ui.settings_dialog import SettingsDialog
from miku_desktop.ui.tray import MikuTrayIcon
from miku_desktop.ui.zone_overlay import ZoneOverlayManager
from miku_desktop.win32.autostart import is_autostart_enabled, set_autostart_enabled
from miku_desktop.win32.hooks import WinEventHookManager
from miku_desktop.win32.window_tracker import Win32WindowTracker
from miku_desktop.win32.zorder import ZOrderManager


ERROR_ALREADY_EXISTS = 183
SINGLE_INSTANCE_MUTEX = "Local\\HatsuneMikuDesktopMascot39"


def _acquire_single_instance_mutex() -> int | None:
    """Return mutex handle if this is the first instance, or None if already running."""
    if sys.platform != "win32":
        return 1
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX)
    if not handle:
        return None
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return None
    return int(handle)


def main() -> int:
    mutex_handle = _acquire_single_instance_mutex()
    if mutex_handle is None:
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName("Hatsune Miku Desktop")
    app.setQuitOnLastWindowClosed(False)

    cfg_path = get_config_path()
    config = load_config(cfg_path)
    config.autostart = is_autostart_enabled()

    primary_screen = app.primaryScreen()
    dpi_scale = float(primary_screen.devicePixelRatio()) if primary_screen else None

    sprite_manager = SpriteManager(
        get_sprites_dir(),
        scale=config.scale,
        device_pixel_ratio=dpi_scale or 1.0,
    )
    sound_manager = SoundManager(get_audio_dir(), volume=config.volume, muted=config.muted)
    music_monitor = WasapiMusicMonitor(volume_threshold_pct=config.dance_volume_threshold)
    window_tracker = Win32WindowTracker(dpi_scale=dpi_scale)
    zorder_manager = ZOrderManager()

    avatar = AvatarWindow(
        config=config,
        sprite_manager=sprite_manager,
        sound_manager=sound_manager,
        window_provider=window_tracker,
        zorder_manager=zorder_manager,
        music_monitor=music_monitor,
    )

    icon_path = get_icons_dir() / "tray_39.png"
    settings_dialog = SettingsDialog(config=config, icon_path=icon_path)
    zone_overlay = ZoneOverlayManager(config=config)
    tray = MikuTrayIcon(icon_path=icon_path, enabled=config.enabled)

    # Event-driven Win32 hooks (zero heavy polling)
    hooks = WinEventHookManager(
        on_foreground_change=lambda hwnd: avatar.notify_window_event(hwnd, force_zorder=True),
        on_window_moved=lambda hwnd: avatar.notify_window_event(hwnd, force_zorder=False),
        on_window_closed=lambda hwnd: avatar.notify_window_event(hwnd, force_zorder=False),
    )

    state = {"config": config}

    def apply_and_save(new_cfg: AppConfig) -> None:
        new_cfg.last_x = int(round(avatar.fsm.x))
        new_cfg.last_y = int(round(avatar.fsm.y))
        if new_cfg.autostart != state["config"].autostart:
            set_autostart_enabled(new_cfg.autostart)
            new_cfg.autostart = is_autostart_enabled()
        state["config"] = new_cfg
        avatar.apply_config(new_cfg)
        zone_overlay.sync_config(new_cfg)
        tray.set_enabled_state(new_cfg.enabled)
        settings_dialog.sync_from_config(new_cfg)
        save_config(new_cfg, cfg_path)

    def open_settings() -> None:
        settings_dialog.sync_from_config(state["config"])
        settings_dialog.show()
        settings_dialog.raise_()
        settings_dialog.activateWindow()

    def toggle_enabled() -> None:
        cur = state["config"]
        updated = AppConfig(
            enabled=not cur.enabled,
            scale=cur.scale,
            volume=cur.volume,
            muted=cur.muted,
            sit_only_mode=cur.sit_only_mode,
            dance_enabled=cur.dance_enabled,
            dance_volume_threshold=cur.dance_volume_threshold,
            autostart=cur.autostart,
            zone_full_screen=cur.zone_full_screen,
            zone_left_enabled=cur.zone_left_enabled,
            zone_right_enabled=cur.zone_right_enabled,
            zone_left_pct=cur.zone_left_pct,
            zone_right_pct=cur.zone_right_pct,
            last_x=int(round(avatar.fsm.x)),
            last_y=int(round(avatar.fsm.y)),
        )
        apply_and_save(updated)

    def on_quit() -> None:
        hooks.stop()
        music_monitor.stop()
        zone_overlay.hide_all()
        avatar.stop_and_hide()
        tray.hide()
        cur = state["config"]
        cur.last_x = int(round(avatar.fsm.x))
        cur.last_y = int(round(avatar.fsm.y))
        save_config(cur, cfg_path)
        app.quit()

    def on_app_state_changed(app_state: Qt.ApplicationState) -> None:
        if app_state != Qt.ApplicationState.ApplicationActive:
            if settings_dialog.zone_edit_button.isChecked():
                settings_dialog.zone_edit_button.setChecked(False)

    app.applicationStateChanged.connect(on_app_state_changed)
    settings_dialog.config_changed.connect(apply_and_save)
    settings_dialog.zone_edit_toggled.connect(zone_overlay.set_editing)
    zone_overlay.config_changed.connect(apply_and_save)
    tray.open_settings_requested.connect(open_settings)
    tray.toggle_enabled_requested.connect(toggle_enabled)
    tray.quit_requested.connect(on_quit)

    hooks.start()
    tray.show()
    avatar.start()
    music_monitor.start()

    try:
        return app.exec()
    finally:
        music_monitor.stop()
        if sys.platform == "win32" and mutex_handle:
            ctypes.windll.kernel32.CloseHandle(mutex_handle)


if __name__ == "__main__":
    raise SystemExit(main())
