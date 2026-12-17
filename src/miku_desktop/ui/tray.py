"""System tray controller with the minimalist '39' icon."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

TRAY_MENU_QSS = """
QMenu {
    background-color: #18181F;
    color: #ECECF1;
    border: 1px solid #2A2A35;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 6px 18px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #262632;
    color: #39C5BB;
}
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

        self._menu = QMenu()
        self._menu.setStyleSheet(TRAY_MENU_QSS)

        self._settings_action = QAction("Налаштування", self._menu)
        self._settings_action.triggered.connect(self.open_settings_requested.emit)

        self._toggle_action = QAction(self._toggle_label(enabled), self._menu)
        self._toggle_action.triggered.connect(self.toggle_enabled_requested.emit)

        self._quit_action = QAction("Вихід", self._menu)
        self._quit_action.triggered.connect(self.quit_requested.emit)

        self._menu.addAction(self._settings_action)
        self._menu.addAction(self._toggle_action)
        self._menu.addSeparator()
        self._menu.addAction(self._quit_action)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)

    @staticmethod
    def _toggle_label(enabled: bool) -> str:
        return "Вимкнути Міку" if enabled else "Увімкнути Міку"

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
