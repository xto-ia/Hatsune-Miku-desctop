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

    dlg.autostart_checkbox.setChecked(True)
    assert received[-1].autostart is True
    dlg.autostart_checkbox.setChecked(False)
    assert received[-1].autostart is False

    dlg.mute_button.setChecked(True)
    assert received[-1].muted is True

    dlg.enabled_checkbox.setChecked(False)
    assert received[-1].enabled is False

    # Zone controls: percentage spinbox, overlap -> auto-fullscreen, and edit mode toggle
    dlg.zone_left_spin.setValue(35)
    assert received[-1].zone_left_pct == 35
    assert received[-1].zone_full_screen is False

    dlg.zone_right_spin.setValue(70)  # 35 + 70 >= 100 -> auto-enables full-screen!
    assert received[-1].zone_full_screen is True
    assert dlg.zone_fullscreen_checkbox.isChecked() is True

    # Unchecking full-screen restores valid non-overlapping defaults
    dlg.zone_fullscreen_checkbox.setChecked(False)
    assert received[-1].zone_full_screen is False
    assert received[-1].zone_left_pct == 25
    assert received[-1].zone_right_pct == 25

    edit_events: list[bool] = []
    dlg.zone_edit_toggled.connect(edit_events.append)
    dlg.zone_edit_button.setChecked(True)
    assert edit_events == [True]

    # Clicking gear button switches in-window view to Advanced Behavior Settings
    dlg.advanced_behavior_button.click()
    assert dlg.page_stack.currentWidget() is dlg.advanced_behavior_page
    assert dlg.title_bar.title_label.text() == "Advanced Behavior Settings"
    assert dlg.zone_edit_button.isChecked() is False

    # Dance volume threshold slider and Allow dancing checkbox emit updated config
    assert dlg.dance_enabled_checkbox.isChecked() is True
    assert dlg.dance_threshold_slider.value() == 25
    dlg.dance_threshold_slider.setValue(55)
    assert received[-1].dance_volume_threshold == 55
    assert dlg.dance_threshold_value_label.text() == "55%"

    dlg.dance_enabled_checkbox.setChecked(False)
    assert received[-1].dance_enabled is False
    assert dlg.dance_threshold_slider.isEnabled() is False

    # Back button returns to main settings page inside the same window
    dlg.back_button.click()
    assert dlg.page_stack.currentWidget() is dlg.main_page
    assert dlg.title_bar.title_label.text() == "Miku Desktop.exe"
