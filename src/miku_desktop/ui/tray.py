"""System tray controller with the minimalist '39' icon."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from miku_desktop.ui.settings_dialog import load_ui_font_family


def _build_tray_menu_qss(font_family: str) -> str:
    return f"""
QMenu {{
    background-color: #D4D0C8;
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 14px;
    border-top: 2px solid #F7F4EE;
    border-left: 2px solid #F7F4EE;
    border-right: 2px solid #4F453E;
    border-bottom: 2px solid #4F453E;
    border-radius: 0px;
    padding: 2px;
}}
QMenu::item {{
    padding: 5px 18px;
    border-radius: 0px;
}}
QMenu::item:selected {{
    background-color: #265D66;
    color: #F7F4EE;
}}
QMenu::separator {{
    height: 1px;
    background-color: #8A8178;
    margin: 3px 4px;
}}
"""


def _build_fallback_39_icon() -> QIcon:
    """Programmatic '39' icon fallback if assets/icons/tray_39.png is missing."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor("#121216"))
    painter.setPen(QColor("#39C5BB"))
    painter.drawRoundedRect(3, 3, 58, 58, 14, 14)
    font = QFont("Segoe UI", 26, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "39")
    painter.end()
    return QIcon(pm)


class MikuTrayIcon(QObject):
    """Manages the '39' system tray icon and minimalist dark menu."""

    open_settings_requested = Signal()
    toggle_enabled_requested = Signal()
    quit_requested = Signal()

    def __init__(self, icon_path: Path | None = None, enabled: bool = True, parent: QObject | None = None) -> None:
        super().__init__(parent)
        icon = QIcon(str(icon_path)) if (icon_path and icon_path.exists()) else _build_fallback_39_icon()

        self._tray = QSystemTrayIcon(icon, self)
        self._tray.setToolTip("Hatsune Miku Desktop (39)")

        font_family = load_ui_font_family()
        self._menu = QMenu()
        self._menu.setStyleSheet(_build_tray_menu_qss(font_family))

        self._settings_action = QAction("Settings", self._menu)
        self._settings_action.triggered.connect(self.open_settings_requested.emit)

        self._toggle_action = QAction(self._toggle_label(enabled), self._menu)
        self._toggle_action.triggered.connect(self.toggle_enabled_requested.emit)

        self._quit_action = QAction("Quit", self._menu)
        self._quit_action.triggered.connect(self.quit_requested.emit)

        self._menu.addAction(self._settings_action)
        self._menu.addAction(self._toggle_action)
        self._menu.addSeparator()
        self._menu.addAction(self._quit_action)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)

    @staticmethod
    def _toggle_label(enabled: bool) -> str:
        return "Hide Miku" if enabled else "Show Miku"

    def set_enabled_state(self, enabled: bool) -> None:
        self._toggle_action.setText(self._toggle_label(enabled))

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_settings_requested.emit()

    def show(self) -> None:
        self._tray.show()

    def hide(self) -> None:
        self._tray.hide()
