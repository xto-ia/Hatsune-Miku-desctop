"""pytest-qt integration tests for minimalist dark SettingsDialog."""

from __future__ import annotations

from miku_desktop.config import AppConfig
from miku_desktop.ui.settings_dialog import SettingsDialog


def test_settings_dialog_emits_updated_config(qtbot) -> None:
    initial = AppConfig(enabled=True, scale=1.0, volume=0.7, muted=False, sit_only_mode=False)
    dlg = SettingsDialog(initial)
    qtbot.addWidget(dlg)

    received: list[AppConfig] = []
    dlg.config_changed.connect(received.append)

    dlg.scale_slider.setValue(140)
    assert received[-1].scale == 1.4
    assert dlg.scale_value_label.text() == "140%"

    dlg.sit_only_checkbox.setChecked(True)
    assert received[-1].sit_only_mode is True

    dlg.mute_button.setChecked(True)
    assert received[-1].muted is True

    dlg.enabled_checkbox.setChecked(False)
    assert received[-1].enabled is False
