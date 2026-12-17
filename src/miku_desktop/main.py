"""Application entry point for Hatsune Miku Desktop Mascot."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from miku_desktop.assets.sprite_manager import SpriteManager
from miku_desktop.audio.sound_manager import SoundManager
from miku_desktop.config import AppConfig, load_config, save_config
from miku_desktop.paths import get_audio_dir, get_config_path, get_icons_dir, get_sprites_dir
from miku_desktop.ui.avatar_window import AvatarWindow
from miku_desktop.ui.settings_dialog import SettingsDialog
from miku_desktop.ui.tray import MikuTrayIcon
from miku_desktop.win32.hooks import WinEventHookManager
from miku_desktop.win32.window_tracker import Win32WindowTracker
from miku_desktop.win32.zorder import ZOrderManager


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Hatsune Miku Desktop")
    app.setQuitOnLastWindowClosed(False)

    cfg_path = get_config_path()
    config = load_config(cfg_path)

    sprite_manager = SpriteManager(get_sprites_dir(), scale=config.scale)
    sound_manager = SoundManager(get_audio_dir(), volume=config.volume, muted=config.muted)
    window_tracker = Win32WindowTracker()
    zorder_manager = ZOrderManager()

    avatar = AvatarWindow(
        config=config,
        sprite_manager=sprite_manager,
        sound_manager=sound_manager,
        window_provider=window_tracker,
        zorder_manager=zorder_manager,
    )

    icon_path = get_icons_dir() / "tray_39.png"
    settings_dialog = SettingsDialog(config=config, icon_path=icon_path)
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
        state["config"] = new_cfg
        avatar.apply_config(new_cfg)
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
            last_x=int(round(avatar.fsm.x)),
            last_y=int(round(avatar.fsm.y)),
        )
        apply_and_save(updated)

    def on_quit() -> None:
        hooks.stop()
        avatar.stop_and_hide()
        tray.hide()
        cur = state["config"]
        cur.last_x = int(round(avatar.fsm.x))
        cur.last_y = int(round(avatar.fsm.y))
        save_config(cur, cfg_path)
        app.quit()

    settings_dialog.config_changed.connect(apply_and_save)
    tray.open_settings_requested.connect(open_settings)
    tray.toggle_enabled_requested.connect(toggle_enabled)
    tray.quit_requested.connect(on_quit)

    hooks.start()
    tray.show()
    avatar.start()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
