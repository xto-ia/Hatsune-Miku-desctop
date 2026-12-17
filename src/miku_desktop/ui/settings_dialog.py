"""Minimalist dark-themed settings dialog opened from the '39' system tray icon."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QHideEvent, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from miku_desktop.config import AppConfig, DEFAULT_ZONE_PCT, MIN_ZONE_PCT

DARK_MINIMAL_QSS = """
QDialog {
    background-color: #121216;
    color: #ECECF1;
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}
QLabel#TitleLabel {
    font-size: 17px;
    font-weight: 600;
    color: #39C5BB;
}
QLabel#SubLabel {
    font-size: 11px;
    color: #8E8E9E;
}
QLabel#ValueLabel {
    color: #39C5BB;
    font-weight: 600;
    min-width: 42px;
}
QFrame#Card {
    background-color: #1B1B22;
    border: 1px solid #2A2A35;
    border-radius: 10px;
}
QCheckBox {
    spacing: 10px;
    color: #ECECF1;
    font-size: 13px;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid #3A3A4A;
    background-color: #121216;
}
QCheckBox::indicator:checked {
    background-color: #39C5BB;
    border-color: #39C5BB;
}
QSlider::groove:horizontal {
    height: 5px;
    background: #2B2B36;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #39C5BB;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #ECECF1;
    border: 2px solid #39C5BB;
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 8px;
}
QPushButton {
    background-color: #24242E;
    color: #ECECF1;
    border: 1px solid #323240;
    border-radius: 7px;
    padding: 6px 14px;
}
QPushButton:hover {
    border-color: #39C5BB;
    color: #39C5BB;
}
QPushButton:checked {
    background-color: #39C5BB;
    color: #121216;
    border-color: #39C5BB;
    font-weight: 600;
}
QSpinBox {
    background-color: #121216;
    color: #ECECF1;
    border: 1px solid #323240;
    border-radius: 6px;
    padding: 3px 8px;
    min-width: 68px;
}
QSpinBox:focus {
    border-color: #39C5BB;
}
QSpinBox:disabled {
    color: #5E5E6E;
    border-color: #24242E;
}
"""


class SettingsDialog(QDialog):
    """Minimalist dark settings window for Miku Desktop."""

    config_changed = Signal(object)      # emits AppConfig
    zone_edit_toggled = Signal(bool)     # emits True when editing zones on screen

    def __init__(
        self,
        config: AppConfig,
        icon_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = replace(config)
        self._updating_ui = False

        self.setWindowTitle("Miku Desktop — Налаштування")
        self.setFixedWidth(360)
        self.setStyleSheet(DARK_MINIMAL_QSS)
        if icon_path and icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._build_ui()
        self.sync_from_config(self._config)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)

        # Header
        header = QVBoxLayout()
        header.setSpacing(2)
        title = QLabel("Hatsune Miku 39")
        title.setObjectName("TitleLabel")
        subtitle = QLabel("Налаштування аватара на робочому столі")
        subtitle.setObjectName("SubLabel")
        header.addWidget(title)
        header.addWidget(subtitle)
        root.addLayout(header)

        # Card 1: Visibility & Behavior
        behavior_card = QFrame()
        behavior_card.setObjectName("Card")
        b_layout = QVBoxLayout(behavior_card)
        b_layout.setContentsMargins(14, 12, 14, 12)
        b_layout.setSpacing(10)

        self.enabled_checkbox = QCheckBox("Увімкнути Міку на робочому столі")
        self.enabled_checkbox.toggled.connect(self._on_changed)

        self.sit_only_checkbox = QCheckBox("Тільки сидіти (не заважати)")
        self.sit_only_checkbox.toggled.connect(self._on_changed)

        b_layout.addWidget(self.enabled_checkbox)
        b_layout.addWidget(self.sit_only_checkbox)
        root.addWidget(behavior_card)

        # Card 2: Scale
        scale_card = QFrame()
        scale_card.setObjectName("Card")
        s_layout = QVBoxLayout(scale_card)
        s_layout.setContentsMargins(14, 12, 14, 12)
        s_layout.setSpacing(8)

        s_top = QHBoxLayout()
        s_top.addWidget(QLabel("Масштаб Міку"))
        s_top.addStretch()
        self.scale_value_label = QLabel("100%")
        self.scale_value_label.setObjectName("ValueLabel")
        self.scale_value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        s_top.addWidget(self.scale_value_label)

        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(50, 200)
        self.scale_slider.setSingleStep(5)
        self.scale_slider.valueChanged.connect(self._on_changed)

        s_layout.addLayout(s_top)
        s_layout.addWidget(self.scale_slider)
        root.addWidget(scale_card)

        # Card 3: Audio
        audio_card = QFrame()
        audio_card.setObjectName("Card")
        a_layout = QVBoxLayout(audio_card)
        a_layout.setContentsMargins(14, 12, 14, 12)
        a_layout.setSpacing(8)

        a_top = QHBoxLayout()
        a_top.addWidget(QLabel("Гучність звуків"))
        a_top.addStretch()
        self.volume_value_label = QLabel("70%")
        self.volume_value_label.setObjectName("ValueLabel")
        self.volume_value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        a_top.addWidget(self.volume_value_label)

        a_row = QHBoxLayout()
        a_row.setSpacing(10)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.valueChanged.connect(self._on_changed)

        self.mute_button = QPushButton("Mute")
        self.mute_button.setCheckable(True)
        self.mute_button.toggled.connect(self._on_changed)

        a_row.addWidget(self.volume_slider, 1)
        a_row.addWidget(self.mute_button)

        a_layout.addLayout(a_top)
        a_layout.addLayout(a_row)
        root.addWidget(audio_card)

        # Card 4: Screen Zoning
        zone_card = QFrame()
        zone_card.setObjectName("Card")
        z_layout = QVBoxLayout(zone_card)
        z_layout.setContentsMargins(14, 12, 14, 12)
        z_layout.setSpacing(8)

        z_title = QLabel("Зонування екрана")
        z_title.setStyleSheet("font-weight: 600; color: #ECECF1;")
        z_layout.addWidget(z_title)

        self.zone_fullscreen_checkbox = QCheckBox("Дозволити весь екран")
        self.zone_fullscreen_checkbox.toggled.connect(self._on_zone_fullscreen_toggled)
        z_layout.addWidget(self.zone_fullscreen_checkbox)

        # Left zone row
        left_row = QHBoxLayout()
        self.zone_left_checkbox = QCheckBox("Ліва зона")
        self.zone_left_checkbox.toggled.connect(self._on_changed)
        self.zone_left_spin = QSpinBox()
        self.zone_left_spin.setRange(MIN_ZONE_PCT, 100)
        self.zone_left_spin.setSuffix("%")
        self.zone_left_spin.valueChanged.connect(self._on_changed)
        left_row.addWidget(self.zone_left_checkbox)
        left_row.addStretch()
        left_row.addWidget(self.zone_left_spin)
        z_layout.addLayout(left_row)

        # Right zone row
        right_row = QHBoxLayout()
        self.zone_right_checkbox = QCheckBox("Права зона")
        self.zone_right_checkbox.toggled.connect(self._on_changed)
        self.zone_right_spin = QSpinBox()
        self.zone_right_spin.setRange(MIN_ZONE_PCT, 100)
        self.zone_right_spin.setSuffix("%")
        self.zone_right_spin.valueChanged.connect(self._on_changed)
        right_row.addWidget(self.zone_right_checkbox)
        right_row.addStretch()
        right_row.addWidget(self.zone_right_spin)
        z_layout.addLayout(right_row)

        self.zone_edit_button = QPushButton("Редагувати зони на екрані")
        self.zone_edit_button.setCheckable(True)
        self.zone_edit_button.toggled.connect(self._on_zone_edit_toggled)
        z_layout.addWidget(self.zone_edit_button)

        root.addWidget(zone_card)

        # Footer
        footer = QHBoxLayout()
        footer.addStretch()
        self.close_button = QPushButton("Закрити")
        self.close_button.clicked.connect(self.hide)
        footer.addWidget(self.close_button)
        root.addLayout(footer)

    def sync_from_config(self, config: AppConfig) -> None:
        """Update widgets from AppConfig without emitting change signals."""
        self._updating_ui = True
        self._config = replace(config)
        self.enabled_checkbox.setChecked(config.enabled)
        self.sit_only_checkbox.setChecked(config.sit_only_mode)

        scale_pct = int(round(config.scale * 100))
        self.scale_slider.setValue(scale_pct)
        self.scale_value_label.setText(f"{scale_pct}%")

        vol_pct = int(round(config.volume * 100))
        self.volume_slider.setValue(vol_pct)
        self.volume_value_label.setText(f"{vol_pct}%")
        self.mute_button.setChecked(config.muted)
        self.mute_button.setText("Без звуку" if config.muted else "Звук")

        self.zone_fullscreen_checkbox.setChecked(config.zone_full_screen)
        self.zone_left_checkbox.setChecked(config.zone_left_enabled)
        self.zone_right_checkbox.setChecked(config.zone_right_enabled)
        self.zone_left_spin.setValue(config.zone_left_pct)
        self.zone_right_spin.setValue(config.zone_right_pct)
        self._update_zone_controls_enabled(config)
        self._updating_ui = False

    def _update_zone_controls_enabled(self, config: AppConfig) -> None:
        is_zoned = not config.zone_full_screen
        self.zone_left_checkbox.setEnabled(is_zoned)
        self.zone_right_checkbox.setEnabled(is_zoned)
        self.zone_left_spin.setEnabled(is_zoned and config.zone_left_enabled)
        self.zone_right_spin.setEnabled(is_zoned and config.zone_right_enabled)
        self.zone_edit_button.setEnabled(is_zoned)
        if config.zone_full_screen and self.zone_edit_button.isChecked():
            self.zone_edit_button.setChecked(False)

    def _on_zone_edit_toggled(self, active: bool) -> None:
        self.zone_edit_button.setText(
            "Завершити редагування зон" if active else "Редагувати зони на екрані"
        )
        self.zone_edit_toggled.emit(bool(active))

    def _on_zone_fullscreen_toggled(self, checked: bool) -> None:
        if self._updating_ui:
            return
        if not checked:
            # Ensure valid non-overlapping defaults when leaving full-screen mode
            left_en = self.zone_left_checkbox.isChecked()
            right_en = self.zone_right_checkbox.isChecked()
            left_pct = self.zone_left_spin.value()
            right_pct = self.zone_right_spin.value()
            self._updating_ui = True
            if not left_en and not right_en:
                self.zone_left_checkbox.setChecked(True)
                self.zone_right_checkbox.setChecked(True)
                left_en, right_en = True, True
            if left_en and right_en and (left_pct + right_pct) >= 100:
                self.zone_left_spin.setValue(DEFAULT_ZONE_PCT)
                self.zone_right_spin.setValue(DEFAULT_ZONE_PCT)
            elif left_en and left_pct >= 100:
                self.zone_left_spin.setValue(DEFAULT_ZONE_PCT)
            elif right_en and right_pct >= 100:
                self.zone_right_spin.setValue(DEFAULT_ZONE_PCT)
            self._updating_ui = False
        self._on_changed()

    def _on_changed(self) -> None:
        if self._updating_ui:
            return
        scale_pct = self.scale_slider.value()
        vol_pct = self.volume_slider.value()
        muted = self.mute_button.isChecked()

        self.scale_value_label.setText(f"{scale_pct}%")
        self.volume_value_label.setText(f"{vol_pct}%")
        self.mute_button.setText("Без звуку" if muted else "Звук")

        self._config = AppConfig(
            enabled=self.enabled_checkbox.isChecked(),
            scale=scale_pct / 100.0,
            volume=vol_pct / 100.0,
            muted=muted,
            sit_only_mode=self.sit_only_checkbox.isChecked(),
            zone_full_screen=self.zone_fullscreen_checkbox.isChecked(),
            zone_left_enabled=self.zone_left_checkbox.isChecked(),
            zone_right_enabled=self.zone_right_checkbox.isChecked(),
            zone_left_pct=self.zone_left_spin.value(),
            zone_right_pct=self.zone_right_spin.value(),
            last_x=self._config.last_x,
            last_y=self._config.last_y,
        )
        # Re-sync UI in case AppConfig auto-enabled full-screen (both disabled or overlapping)
        self.sync_from_config(self._config)
        self.config_changed.emit(self._config)

    def hideEvent(self, event: QHideEvent) -> None:
        if self.zone_edit_button.isChecked():
            self.zone_edit_button.setChecked(False)
        super().hideEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.zone_edit_button.isChecked():
            self.zone_edit_button.setChecked(False)
        super().closeEvent(event)

    @property
    def current_config(self) -> AppConfig:
        return replace(self._config)
