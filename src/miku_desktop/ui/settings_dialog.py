"""Windows 95-inspired frameless light settings dialog opened from the '39' system tray icon."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QFontDatabase,
    QHideEvent,
    QIcon,
    QMouseEvent,
    QMovie,
    QPainter,
    QPaintEvent,
    QPixmap,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from miku_desktop.config import (
    AppConfig,
    DEFAULT_ZONE_PCT,
    MAX_DANCE_VOLUME_THRESHOLD,
    MIN_DANCE_VOLUME_THRESHOLD,
    MIN_ZONE_PCT,
)
from miku_desktop.paths import get_fonts_dir, get_ui_dir

_LOADED_FONT_FAMILY: str | None = None


def load_ui_font_family(font_path: Path | None = None) -> str:
    """Load the bundled retro UI font once and return its family name."""
    global _LOADED_FONT_FAMILY
    if _LOADED_FONT_FAMILY is not None:
        return _LOADED_FONT_FAMILY

    candidate = font_path or (get_fonts_dir() / "basiic.ttf")
    if candidate.exists():
        font_id = QFontDatabase.addApplicationFont(str(candidate))
        if font_id >= 0:
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                _LOADED_FONT_FAMILY = families[0]
                return _LOADED_FONT_FAMILY

    _LOADED_FONT_FAMILY = "MS Sans Serif"
    return _LOADED_FONT_FAMILY


def build_win95_light_qss(font_family: str) -> str:
    """Build light Windows 95 QSS using the requested font and black-brown text."""
    up_arrow_url = (get_ui_dir() / "arrow_up.png").as_posix()
    down_arrow_url = (get_ui_dir() / "arrow_down.png").as_posix()
    return f"""
QDialog {{
    background-color: #D4D0C8;
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 15px;
}}
QFrame#WindowOuterFrame {{
    background-color: #D4D0C8;
    border-top: 2px solid #F7F4EE;
    border-left: 2px solid #F7F4EE;
    border-right: 2px solid #4F453E;
    border-bottom: 2px solid #4F453E;
}}
QWidget#TitleBar {{
    background: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #265D66,
        stop: 1 #4E9394
    );
    min-height: 28px;
    max-height: 28px;
}}
QLabel#TitleBarText {{
    color: #F7F4EE;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 15px;
    font-weight: bold;
    padding-left: 4px;
}}
QPushButton#TitleButton {{
    background-color: #D4D0C8;
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 14px;
    font-weight: bold;
    min-width: 22px;
    max-width: 22px;
    min-height: 20px;
    max-height: 20px;
    padding: 0px;
    border-top: 2px solid #F7F4EE;
    border-left: 2px solid #F7F4EE;
    border-right: 2px solid #4F453E;
    border-bottom: 2px solid #4F453E;
    border-radius: 0px;
}}
QPushButton#TitleButton:pressed {{
    border-top: 2px solid #4F453E;
    border-left: 2px solid #4F453E;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
}}
QPushButton#GearButton {{
    background-color: #D4D0C8;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
    padding: 0px;
    border-top: 2px solid #F7F4EE;
    border-left: 2px solid #F7F4EE;
    border-right: 2px solid #4F453E;
    border-bottom: 2px solid #4F453E;
    border-radius: 0px;
}}
QPushButton#GearButton:hover {{
    background-color: #DDD9D1;
}}
QPushButton#GearButton:pressed {{
    background-color: #C9C4BA;
    border-top: 2px solid #4F453E;
    border-left: 2px solid #4F453E;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
}}
QLabel#PageHeaderLabel {{
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 16px;
    font-weight: bold;
}}
QLabel {{
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 15px;
}}
QLabel#SubLabel {{
    font-size: 13px;
    color: #5E4F46;
}}
QLabel#ValueLabel {{
    color: #2B211C;
    font-weight: bold;
    min-width: 44px;
}}
QLabel#CaptionLabel {{
    color: #5E4F46;
    font-size: 13px;
}}
QLabel#StatusLabel {{
    color: #2B211C;
    font-size: 13px;
    padding: 2px 6px;
}}
QWidget#ControlsWidget {{
    background: transparent;
}}
QFrame#BannerFrame {{
    background-color: #DFF7F3;
    border-top: 2px solid #8A8178;
    border-left: 2px solid #8A8178;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
    border-radius: 0px;
}}
QFrame#StageFrame {{
    background-color: #E0F7F3;
    border-top: 2px solid #8A8178;
    border-left: 2px solid #8A8178;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
    border-radius: 0px;
}}
QFrame#MarqueeFrame {{
    background-color: #DFDCD5;
    border-top: 2px solid #8A8178;
    border-left: 2px solid #8A8178;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
    border-radius: 0px;
}}
QGroupBox {{
    background-color: #DFDCD5;
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 15px;
    font-weight: bold;
    border: 1px dashed #8A8178;
    margin-top: 10px;
    padding-top: 10px;
    border-radius: 0px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0px 4px 0px 18px;
    background-color: #D4D0C8;
    color: #2B211C;
}}
QFrame#GifFrame {{
    background-color: #FFFFFF;
    border-top: 2px solid #8A8178;
    border-left: 2px solid #8A8178;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
    border-radius: 0px;
}}
QFrame#StatusBox {{
    background-color: #D4D0C8;
    border-top: 1px solid #8A8178;
    border-left: 1px solid #8A8178;
    border-right: 1px solid #F7F4EE;
    border-bottom: 1px solid #F7F4EE;
    border-radius: 0px;
}}
QCheckBox {{
    spacing: 8px;
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 15px;
}}
QCheckBox:disabled {{
    color: #7D7067;
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    background-color: #F7F4EE;
    border-top: 2px solid #6E655D;
    border-left: 2px solid #6E655D;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
    border-radius: 0px;
}}
QCheckBox::indicator:checked {{
    background-color: #2F7A77;
    border-top: 2px solid #4F453E;
    border-left: 2px solid #4F453E;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
}}
QCheckBox::indicator:disabled {{
    background-color: #D4D0C8;
}}
QSlider::groove:horizontal {{
    height: 6px;
    background-color: #C4BFB6;
    border-top: 1px solid #6E655D;
    border-left: 1px solid #6E655D;
    border-right: 1px solid #F7F4EE;
    border-bottom: 1px solid #F7F4EE;
    border-radius: 0px;
}}
QSlider::sub-page:horizontal {{
    background-color: #3A8C89;
    border-radius: 0px;
}}
QSlider::handle:horizontal {{
    background-color: #D4D0C8;
    border-top: 2px solid #F7F4EE;
    border-left: 2px solid #F7F4EE;
    border-right: 2px solid #4F453E;
    border-bottom: 2px solid #4F453E;
    width: 11px;
    height: 18px;
    margin: -7px 0px;
    border-radius: 0px;
}}
QPushButton {{
    background-color: #D4D0C8;
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 15px;
    padding: 4px 12px;
    border-top: 2px solid #F7F4EE;
    border-left: 2px solid #F7F4EE;
    border-right: 2px solid #4F453E;
    border-bottom: 2px solid #4F453E;
    border-radius: 0px;
}}
QPushButton:hover {{
    background-color: #DDD9D1;
}}
QPushButton:pressed, QPushButton:checked {{
    background-color: #C9C4BA;
    border-top: 2px solid #4F453E;
    border-left: 2px solid #4F453E;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
}}
QPushButton:disabled {{
    color: #7D7067;
}}
QSpinBox {{
    background-color: #F7F4EE;
    color: #2B211C;
    font-family: "{font_family}", "MS Sans Serif", sans-serif;
    font-size: 15px;
    border-top: 2px solid #6E655D;
    border-left: 2px solid #6E655D;
    border-right: 2px solid #F7F4EE;
    border-bottom: 2px solid #F7F4EE;
    border-radius: 0px;
    padding: 2px 6px;
}}
QSpinBox::up-arrow {{
    image: url("{up_arrow_url}");
    width: 9px;
    height: 5px;
}}
QSpinBox::down-arrow {{
    image: url("{down_arrow_url}");
    width: 9px;
    height: 5px;
}}
QSpinBox:disabled {{
    background-color: #D4D0C8;
    color: #7D7067;
}}
"""


def _build_win95_minimize_icon(color: str = "#2B211C") -> QIcon:
    """Create the classic Windows 95 pixel-art minimize button glyph."""
    pm = QPixmap(12, 12)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    # Classic 6x2 horizontal bar near the bottom
    painter.drawRect(3, 8, 6, 2)
    painter.end()
    return QIcon(pm)


def _build_win95_close_icon(color: str = "#2B211C") -> QIcon:
    """Create the classic Windows 95 pixel-art close (X) button glyph."""
    pattern = [
        "XX    XX",
        " XX  XX ",
        "  XXXX  ",
        "   XX   ",
        "  XXXX  ",
        " XX  XX ",
        "XX    XX",
    ]
    pm = QPixmap(12, 12)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    ox, oy = 2, 3
    for row_idx, row in enumerate(pattern):
        for col_idx, ch in enumerate(row):
            if ch == "X":
                painter.drawRect(ox + col_idx, oy + row_idx, 1, 1)
    painter.end()
    return QIcon(pm)


def _build_win95_gear_icon(color: str = "#2B211C") -> QIcon:
    """Create a crisp 14x14 pixel-art gear icon matching the Win95 retro style."""
    pattern = [
        "     XX     ",
        "  X  XX  X  ",
        " XXX XX XXX ",
        "  XXXXXXXX  ",
        "  XX    XX  ",
        "XXXX    XXXX",
        "XXXX    XXXX",
        "  XX    XX  ",
        "  XXXXXXXX  ",
        " XXX XX XXX ",
        "  X  XX  X  ",
        "     XX     ",
    ]
    pm = QPixmap(14, 14)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    ox, oy = 1, 1
    for row_idx, row in enumerate(pattern):
        for col_idx, ch in enumerate(row):
            if ch == "X":
                painter.drawRect(ox + col_idx, oy + row_idx, 1, 1)
    painter.end()
    return QIcon(pm)


def _build_win95_back_icon(color: str = "#2B211C") -> QIcon:
    """Create a crisp pixel-art left arrow glyph for the Back button."""
    pattern = [
        "    XX    ",
        "   XXX    ",
        "  XXXX    ",
        " XXXXXXXXX",
        "XXXXXXXXXX",
        " XXXXXXXXX",
        "  XXXX    ",
        "   XXX    ",
        "    XX    ",
    ]
    pm = QPixmap(12, 12)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    ox, oy = 1, 1
    for row_idx, row in enumerate(pattern):
        for col_idx, ch in enumerate(row):
            if ch == "X":
                painter.drawRect(ox + col_idx, oy + row_idx, 1, 1)
    painter.end()
    return QIcon(pm)


class Win95TitleBar(QWidget):
    """Draggable Windows 95-style custom title bar."""

    minimize_clicked = Signal()
    close_clicked = Signal()

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._drag_offset: QPoint | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 4, 2)
        layout.setSpacing(3)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("TitleBarText")
        layout.addWidget(self.title_label, 1)

        self.min_button = QPushButton()
        self.min_button.setObjectName("TitleButton")
        self.min_button.setIcon(_build_win95_minimize_icon())
        self.min_button.setIconSize(QSize(12, 12))
        self.min_button.setToolTip("Minimize")
        self.min_button.clicked.connect(self.minimize_clicked.emit)
        layout.addWidget(self.min_button)

        self.close_title_button = QPushButton()
        self.close_title_button.setObjectName("TitleButton")
        self.close_title_button.setIcon(_build_win95_close_icon())
        self.close_title_button.setIconSize(QSize(12, 12))
        self.close_title_button.setToolTip("Close")
        self.close_title_button.clicked.connect(self.close_clicked.emit)
        layout.addWidget(self.close_title_button)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            win = self.window()
            if win is not None:
                self._drag_offset = event.globalPosition().toPoint() - win.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            win = self.window()
            if win is not None:
                win.move(event.globalPosition().toPoint() - self._drag_offset)
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            event.accept()
            return
        super().mouseReleaseEvent(event)


class BlinkieMarqueeWidget(QWidget):
    """Seamless right-to-left scrolling marquee of animated blinkie GIFs (Miku, Miku, Beam)."""

    ITEM_W = 150
    ITEM_H = 20
    GAP = 6

    def __init__(self, blinkies_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(self.ITEM_H + 4)
        self._scroll_x = 0
        self._pattern: list[QMovie] = []
        self._unique_movies: list[QMovie] = []

        miku_path = blinkies_dir / "Miku.gif"
        beam_path = blinkies_dir / "beam.gif"

        miku_movie: QMovie | None = None
        beam_movie: QMovie | None = None

        if miku_path.exists():
            miku_movie = QMovie(str(miku_path), parent=self)
            miku_movie.setScaledSize(QSize(self.ITEM_W, self.ITEM_H))
            miku_movie.jumpToFrame(0)
            self._unique_movies.append(miku_movie)

        if beam_path.exists():
            beam_movie = QMovie(str(beam_path), parent=self)
            beam_movie.setScaledSize(QSize(self.ITEM_W, self.ITEM_H))
            beam_movie.jumpToFrame(0)
            self._unique_movies.append(beam_movie)

        # Pattern: Miku, Miku, Beam, repeating seamlessly
        if miku_movie is not None:
            self._pattern.append(miku_movie)
            self._pattern.append(miku_movie)
        if beam_movie is not None:
            self._pattern.append(beam_movie)

        self._step_px = self.ITEM_W + self.GAP
        self._cycle_w = max(1, len(self._pattern) * self._step_px)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._on_tick)

    def start(self) -> None:
        if not self._pattern:
            return
        for mv in self._unique_movies:
            mv.start()
        if not self._timer.isActive():
            self._timer.start()

    def pause(self) -> None:
        self._timer.stop()
        for mv in self._unique_movies:
            mv.setPaused(True)

    def _on_tick(self) -> None:
        self._scroll_x = (self._scroll_x + 1) % self._cycle_w
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        if not self._pattern:
            return
        painter = QPainter(self)
        painter.setClipRect(self.rect())
        y = (self.height() - self.ITEM_H) // 2
        x = -self._scroll_x
        idx = 0
        count = len(self._pattern)
        w = self.width()
        while x < w:
            if x + self.ITEM_W > 0:
                pm = self._pattern[idx % count].currentPixmap()
                if not pm.isNull():
                    painter.drawPixmap(x, y, pm)
            x += self._step_px
            idx += 1
        painter.end()


class SettingsDialog(QDialog):
    """Frameless light Windows 95-style settings window for Miku Desktop."""

    config_changed = Signal(object)      # emits AppConfig
    zone_edit_toggled = Signal(bool)     # emits True when editing zones on screen

    def __init__(
        self,
        config: AppConfig,
        icon_path: Path | None = None,
        gif_path: Path | None = None,
        font_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = replace(config)
        self._updating_ui = False
        self._icon_path = icon_path
        self._gif_path = gif_path or (get_ui_dir() / "angai313-miku.gif")
        self._movie: QMovie | None = None
        self._movies: list[QMovie] = []

        font_family = load_ui_font_family(font_path)
        self.setWindowTitle("Miku Desktop - Settings")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setStyleSheet(build_win95_light_qss(font_family))
        if icon_path and icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._build_ui()
        self.sync_from_config(self._config)
        self.adjustSize()
        self.setFixedSize(self.sizeHint())

    def _build_ui(self) -> None:
        shell_layout = QVBoxLayout(self)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        outer_frame = QFrame()
        outer_frame.setObjectName("WindowOuterFrame")
        self._outer_frame = outer_frame
        shell_layout.addWidget(outer_frame)

        root = QVBoxLayout(outer_frame)
        root.setContentsMargins(3, 3, 3, 8)
        root.setSpacing(6)

        # Custom Win95 title bar
        self.title_bar = Win95TitleBar(
            title="Miku Desktop.exe",
            parent=outer_frame,
        )
        self.title_bar.minimize_clicked.connect(self.showMinimized)
        self.title_bar.close_clicked.connect(self.hide)
        root.addWidget(self.title_bar)

        # Decorative animated pastel Neocities banner strip aligned flush with title bar width
        banner_frame = QFrame()
        banner_frame.setObjectName("BannerFrame")
        bf_layout = QHBoxLayout(banner_frame)
        bf_layout.setContentsMargins(0, 0, 0, 0)
        bf_layout.setSpacing(0)

        self.banner_label = QLabel()
        self.banner_label.setFixedSize(564, 24)
        self.banner_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        banner_path = get_ui_dir() / "top_banner.gif"
        if banner_path.exists():
            banner_movie = QMovie(str(banner_path), parent=self.banner_label)
            banner_movie.setScaledSize(QSize(564, 24))
            banner_movie.jumpToFrame(0)
            self.banner_label.setMovie(banner_movie)
            self._movies.append(banner_movie)
        bf_layout.addWidget(self.banner_label)
        root.addWidget(banner_frame)

        # Swappable logical pages inside the same Win95 window shell
        # (Title bar, top pastel banner, and bottom blinkies strip stay constant)
        self.page_stack = QStackedWidget()

        # --- Page 0: Main settings page (left controls + right Miku stage) ---
        self.main_page = QWidget()
        body = QHBoxLayout(self.main_page)
        body.setContentsMargins(8, 0, 8, 0)
        body.setSpacing(10)

        # Left column: controls
        controls_widget = QWidget()
        controls_widget.setObjectName("ControlsWidget")
        controls_widget.setFixedWidth(292)
        self._controls_widget = controls_widget
        controls_col = QVBoxLayout(controls_widget)
        controls_col.setContentsMargins(0, 0, 0, 0)
        controls_col.setSpacing(8)

        # Group 1: Behavior
        behavior_group = QGroupBox("Behavior")
        b_layout = QVBoxLayout(behavior_group)
        b_layout.setContentsMargins(10, 8, 10, 8)
        b_layout.setSpacing(6)

        self.enabled_checkbox = QCheckBox("Enable Miku on desktop")
        self.enabled_checkbox.toggled.connect(self._on_changed)

        self.sit_only_checkbox = QCheckBox("Sit only (do not disturb)")
        self.sit_only_checkbox.toggled.connect(self._on_changed)

        self.autostart_checkbox = QCheckBox("Start with Windows")
        self.autostart_checkbox.toggled.connect(self._on_changed)

        b_layout.addWidget(self.enabled_checkbox)
        b_layout.addWidget(self.sit_only_checkbox)
        b_layout.addWidget(self.autostart_checkbox)

        # Small gear icon button in top-right of Behavior group -> opens Advanced Behavior Settings page
        self.advanced_behavior_button = QPushButton(behavior_group)
        self.advanced_behavior_button.setObjectName("GearButton")
        self.advanced_behavior_button.setIcon(_build_win95_gear_icon())
        self.advanced_behavior_button.setIconSize(QSize(14, 14))
        self.advanced_behavior_button.setToolTip("Advanced Behavior Settings")
        self.advanced_behavior_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.advanced_behavior_button.move(258, 20)
        self.advanced_behavior_button.clicked.connect(self.show_advanced_behavior_page)

        controls_col.addWidget(behavior_group)

        # Group 2: Scale
        scale_group = QGroupBox("Scale")
        s_layout = QVBoxLayout(scale_group)
        s_layout.setContentsMargins(10, 8, 10, 8)
        s_layout.setSpacing(6)

        s_top = QHBoxLayout()
        s_top.addWidget(QLabel("Avatar size"))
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
        controls_col.addWidget(scale_group)

        # Group 3: Audio
        audio_group = QGroupBox("Audio")
        a_layout = QVBoxLayout(audio_group)
        a_layout.setContentsMargins(10, 8, 10, 8)
        a_layout.setSpacing(6)

        a_top = QHBoxLayout()
        a_top.addWidget(QLabel("Sound volume"))
        a_top.addStretch()
        self.volume_value_label = QLabel("70%")
        self.volume_value_label.setObjectName("ValueLabel")
        self.volume_value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        a_top.addWidget(self.volume_value_label)

        a_row = QHBoxLayout()
        a_row.setSpacing(8)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.valueChanged.connect(self._on_changed)

        self.mute_button = QPushButton("Mute")
        self.mute_button.setCheckable(True)
        self.mute_button.setMinimumWidth(78)
        self.mute_button.toggled.connect(self._on_changed)

        a_row.addWidget(self.volume_slider, 1)
        a_row.addWidget(self.mute_button)

        a_layout.addLayout(a_top)
        a_layout.addLayout(a_row)
        controls_col.addWidget(audio_group)

        # Group 4: Screen Zoning
        zone_group = QGroupBox("Screen Zoning")
        z_layout = QVBoxLayout(zone_group)
        z_layout.setContentsMargins(10, 8, 10, 8)
        z_layout.setSpacing(6)

        self.zone_fullscreen_checkbox = QCheckBox("Allow full screen")
        self.zone_fullscreen_checkbox.toggled.connect(self._on_zone_fullscreen_toggled)
        z_layout.addWidget(self.zone_fullscreen_checkbox)

        left_row = QHBoxLayout()
        self.zone_left_checkbox = QCheckBox("Left zone")
        self.zone_left_checkbox.toggled.connect(self._on_changed)
        self.zone_left_spin = QSpinBox()
        self.zone_left_spin.setFixedWidth(124)
        self.zone_left_spin.setRange(MIN_ZONE_PCT, 100)
        self.zone_left_spin.setSuffix("%")
        self.zone_left_spin.valueChanged.connect(self._on_changed)
        left_row.addWidget(self.zone_left_checkbox)
        left_row.addStretch()
        left_row.addWidget(self.zone_left_spin)
        z_layout.addLayout(left_row)

        right_row = QHBoxLayout()
        self.zone_right_checkbox = QCheckBox("Right zone")
        self.zone_right_checkbox.toggled.connect(self._on_changed)
        self.zone_right_spin = QSpinBox()
        self.zone_right_spin.setFixedWidth(124)
        self.zone_right_spin.setRange(MIN_ZONE_PCT, 100)
        self.zone_right_spin.setSuffix("%")
        self.zone_right_spin.valueChanged.connect(self._on_changed)
        right_row.addWidget(self.zone_right_checkbox)
        right_row.addStretch()
        right_row.addWidget(self.zone_right_spin)
        z_layout.addLayout(right_row)

        self.zone_edit_button = QPushButton("Edit zones on screen")
        self.zone_edit_button.setCheckable(True)
        self.zone_edit_button.toggled.connect(self._on_zone_edit_toggled)
        z_layout.addWidget(self.zone_edit_button)

        controls_col.addWidget(zone_group)

        # Mini animated star/heart/sparkle GIFs on the open right areas of the settings blocks
        # + themed animated pixel icons right in front of each section title
        stickers_dir = get_ui_dir() / "stickers"
        panel_decors: list[tuple[QWidget, str, int, int]] = [
            # Section header icons (aligned in front of QGroupBox::title text)
            (behavior_group, "icon_behavior.gif", 13, 5),
            (scale_group, "icon_scale.gif", 13, 4),
            (audio_group, "icon_audio.gif", 13, 3),
            (zone_group, "icon_zones.gif", 12, 4),
            # Right-side open space sparkles (positioned cleanly below the gear button in Behavior)
            (behavior_group, "mini_sparkle_lav.gif", 246, 50),
            (behavior_group, "mini_heart_pink.gif", 264, 62),
            (behavior_group, "mini_star_blue.gif", 248, 76),
            (scale_group, "mini_sparkle_lav.gif", 196, 26),
            (scale_group, "mini_star_blue.gif", 212, 24),
            (audio_group, "mini_star_yellow.gif", 198, 24),
            (audio_group, "mini_sparkle_lav.gif", 216, 26),
            (zone_group, "mini_star_yellow.gif", 262, 24),
            (zone_group, "mini_sparkle_lav.gif", 244, 26),
            (zone_group, "mini_heart_pink.gif", 224, 26),
        ]
        for host_group, filename, dx, dy in panel_decors:
            sp = stickers_dir / filename
            if not sp.exists():
                continue
            dlbl = QLabel(host_group)
            dlbl.setStyleSheet("background: transparent; border: none;")
            dlbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            dmv = QMovie(str(sp), parent=dlbl)
            dmv.jumpToFrame(0)
            dsz = dmv.currentPixmap().size()
            if dsz.isValid():
                dlbl.setFixedSize(dsz)
            dlbl.setMovie(dmv)
            dlbl.move(dx, dy)
            self._movies.append(dmv)

        body.addWidget(controls_widget)

        # Right column: sunken Win95 pastel room stage with Miku + animated pixel GIF stickers
        stage_frame = QFrame()
        stage_frame.setObjectName("StageFrame")
        sf_layout = QVBoxLayout(stage_frame)
        sf_layout.setContentsMargins(0, 0, 0, 0)
        sf_layout.setSpacing(0)

        stage_w, stage_h = 240, 444
        stage_canvas = QWidget()
        stage_canvas.setFixedSize(stage_w, stage_h)
        sf_layout.addWidget(stage_canvas)

        # Pre-rendered pastel checkerboard room background
        bg_label = QLabel(stage_canvas)
        bg_label.setGeometry(0, 0, stage_w, stage_h)
        bg_path = get_ui_dir() / "miku_stage_bg.png"
        if bg_path.exists():
            bg_label.setPixmap(QPixmap(str(bg_path)))

        # Floating animated pixel GIF stickers (no cassette, no speech bubble, no bottom text)
        stickers_dir = get_ui_dir() / "stickers"
        sticker_placements = [
            ("leek.gif", 14, 102),
            ("sparkle_pink.gif", 46, 56),
            ("star.gif", 168, 42),
            ("sparkle_pink.gif", 204, 34),
            ("note_single.gif", 178, 88),
            ("heart.gif", 202, 100),
            ("sparkle_gold.gif", 56, 188),
            ("note_double.gif", 24, 224),
            ("note_single.gif", 10, 260),
            ("heart.gif", 52, 274),
            ("sparkle_gold.gif", 198, 310),
        ]
        for filename, sx, sy in sticker_placements:
            sp = stickers_dir / filename
            if not sp.exists():
                continue
            lbl = QLabel(stage_canvas)
            lbl.setStyleSheet("background: transparent; border: none;")
            lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            mv = QMovie(str(sp))
            mv.jumpToFrame(0)
            sz = mv.currentPixmap().size()
            if sz.isValid():
                lbl.setFixedSize(sz)
            lbl.setMovie(mv)
            lbl.move(sx, sy)
            self._movies.append(mv)

        # Main animated Miku GIF — slightly larger, feet centered horizontally in the stage
        gif_w, gif_h = 346, 360
        self.gif_label = QLabel(stage_canvas)
        self.gif_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gif_label.setFixedSize(gif_w, gif_h)
        self.gif_label.setStyleSheet("background: transparent; border: none;")
        self.gif_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if self._gif_path.exists():
            self._movie = QMovie(str(self._gif_path))
            self._movie.setScaledSize(QSize(gif_w, gif_h))
            self.gif_label.setMovie(self._movie)
            self._movie.jumpToFrame(0)
            self._movies.append(self._movie)
        else:
            self.gif_label.setText("MIKU 39")
        # Position so her feet stand centered horizontally on the perspective floor
        self.gif_label.move(-74, stage_h - gif_h - 10)

        body.addWidget(stage_frame)
        self.page_stack.addWidget(self.main_page)

        # --- Page 1: Advanced Behavior Settings (replaces main body inside same Win95 shell) ---
        self.advanced_behavior_page = QWidget()
        adv_layout = QVBoxLayout(self.advanced_behavior_page)
        adv_layout.setContentsMargins(8, 2, 8, 2)
        adv_layout.setSpacing(10)

        # Top navigation row: Back button + section heading
        nav_row = QHBoxLayout()
        nav_row.setContentsMargins(0, 0, 0, 0)
        nav_row.setSpacing(10)

        self.back_button = QPushButton("Back")
        self.back_button.setIcon(_build_win95_back_icon())
        self.back_button.setIconSize(QSize(12, 12))
        self.back_button.setMinimumWidth(82)
        self.back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_button.clicked.connect(self.show_main_page)

        self.advanced_title_label = QLabel("Advanced Behavior Settings")
        self.advanced_title_label.setObjectName("PageHeaderLabel")

        nav_row.addWidget(self.back_button)
        nav_row.addWidget(self.advanced_title_label, 1)
        adv_layout.addLayout(nav_row)

        # Dashed Win95 group box for Dance & Music Detection
        dance_group = QGroupBox("Dancing && Music Detection")
        d_layout = QVBoxLayout(dance_group)
        d_layout.setContentsMargins(14, 12, 14, 14)
        d_layout.setSpacing(10)

        self.dance_enabled_checkbox = QCheckBox("Allow dancing")
        self.dance_enabled_checkbox.toggled.connect(self._on_changed)
        d_layout.addWidget(self.dance_enabled_checkbox)

        dance_desc = QLabel("When disabled, Miku will not react to background music or dance at all.")
        dance_desc.setObjectName("SubLabel")
        dance_desc.setWordWrap(True)
        d_layout.addWidget(dance_desc)

        d_layout.addSpacing(4)

        thresh_top = QHBoxLayout()
        thresh_top.addWidget(QLabel("Dance volume threshold"))
        thresh_top.addStretch()
        self.dance_threshold_value_label = QLabel("35%")
        self.dance_threshold_value_label.setObjectName("ValueLabel")
        self.dance_threshold_value_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        thresh_top.addWidget(self.dance_threshold_value_label)
        d_layout.addLayout(thresh_top)

        self.dance_threshold_slider = QSlider(Qt.Orientation.Horizontal)
        self.dance_threshold_slider.setRange(MIN_DANCE_VOLUME_THRESHOLD, MAX_DANCE_VOLUME_THRESHOLD)
        self.dance_threshold_slider.setSingleStep(1)
        self.dance_threshold_slider.setPageStep(5)
        self.dance_threshold_slider.valueChanged.connect(self._on_changed)
        d_layout.addWidget(self.dance_threshold_slider)

        thresh_hint = QLabel(
            "Minimum bass loudness (% of PC volume) required to trigger dancing. "
            "Beats quieter than this threshold are ignored."
        )
        thresh_hint.setObjectName("SubLabel")
        thresh_hint.setWordWrap(True)
        d_layout.addWidget(thresh_hint)

        # Matching retro pixel icons & mini sparkles on the Advanced Behavior group box
        adv_decors: list[tuple[QWidget, str, int, int]] = [
            (dance_group, "icon_audio.gif", 13, 3),
            (dance_group, "mini_star_yellow.gif", 512, 22),
            (dance_group, "mini_sparkle_lav.gif", 494, 24),
            (dance_group, "mini_heart_pink.gif", 476, 22),
        ]
        for host_group, filename, dx, dy in adv_decors:
            sp = stickers_dir / filename
            if not sp.exists():
                continue
            dlbl = QLabel(host_group)
            dlbl.setStyleSheet("background: transparent; border: none;")
            dlbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            dmv = QMovie(str(sp), parent=dlbl)
            dmv.jumpToFrame(0)
            dsz = dmv.currentPixmap().size()
            if dsz.isValid():
                dlbl.setFixedSize(dsz)
            dlbl.setMovie(dmv)
            dlbl.move(dx, dy)
            self._movies.append(dmv)

        adv_layout.addWidget(dance_group)
        adv_layout.addStretch(1)

        self.page_stack.addWidget(self.advanced_behavior_page)
        self.page_stack.setCurrentWidget(self.main_page)
        root.addWidget(self.page_stack)

        # Bottom seamless marquee of animated blinkies aligned flush with title bar width
        marquee_frame = QFrame()
        marquee_frame.setObjectName("MarqueeFrame")
        mf_layout = QHBoxLayout(marquee_frame)
        mf_layout.setContentsMargins(0, 0, 0, 0)
        mf_layout.setSpacing(0)

        self.blinkie_marquee = BlinkieMarqueeWidget(get_ui_dir() / "blinkies", parent=marquee_frame)
        self.blinkie_marquee.setFixedWidth(564)
        mf_layout.addWidget(self.blinkie_marquee)
        root.addWidget(marquee_frame)

    def sync_from_config(self, config: AppConfig) -> None:
        """Update widgets from AppConfig without emitting change signals."""
        self._updating_ui = True
        self._config = replace(config)
        self.enabled_checkbox.setChecked(config.enabled)
        self.sit_only_checkbox.setChecked(config.sit_only_mode)
        self.autostart_checkbox.setChecked(config.autostart)

        scale_pct = int(round(config.scale * 100))
        self.scale_slider.setValue(scale_pct)
        self.scale_value_label.setText(f"{scale_pct}%")

        vol_pct = int(round(config.volume * 100))
        self.volume_slider.setValue(vol_pct)
        self.volume_value_label.setText(f"{vol_pct}%")
        self.mute_button.setChecked(config.muted)
        self.mute_button.setText("Muted" if config.muted else "Sound")

        self.zone_fullscreen_checkbox.setChecked(config.zone_full_screen)
        self.zone_left_checkbox.setChecked(config.zone_left_enabled)
        self.zone_right_checkbox.setChecked(config.zone_right_enabled)
        self.zone_left_spin.setValue(config.zone_left_pct)
        self.zone_right_spin.setValue(config.zone_right_pct)
        self._update_zone_controls_enabled(config)

        self.dance_enabled_checkbox.setChecked(config.dance_enabled)
        self.dance_threshold_slider.setValue(config.dance_volume_threshold)
        self.dance_threshold_value_label.setText(f"{config.dance_volume_threshold}%")
        self.dance_threshold_slider.setEnabled(config.dance_enabled)
        self.dance_threshold_value_label.setEnabled(config.dance_enabled)
        self._updating_ui = False

    def show_advanced_behavior_page(self) -> None:
        """Switch in-window view to Advanced Behavior Settings."""
        if self.zone_edit_button.isChecked():
            self.zone_edit_button.setChecked(False)
        self.page_stack.setCurrentWidget(self.advanced_behavior_page)
        self.title_bar.title_label.setText("Advanced Behavior Settings")

    def show_main_page(self) -> None:
        """Return in-window view to the main settings page."""
        self.page_stack.setCurrentWidget(self.main_page)
        self.title_bar.title_label.setText("Miku Desktop.exe")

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
            "Finish editing zones" if active else "Edit zones on screen"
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
        dance_thresh = self.dance_threshold_slider.value()

        self.scale_value_label.setText(f"{scale_pct}%")
        self.volume_value_label.setText(f"{vol_pct}%")
        self.mute_button.setText("Muted" if muted else "Sound")
        self.dance_threshold_value_label.setText(f"{dance_thresh}%")

        self._config = AppConfig(
            enabled=self.enabled_checkbox.isChecked(),
            scale=scale_pct / 100.0,
            volume=vol_pct / 100.0,
            muted=muted,
            sit_only_mode=self.sit_only_checkbox.isChecked(),
            dance_enabled=self.dance_enabled_checkbox.isChecked(),
            dance_volume_threshold=dance_thresh,
            autostart=self.autostart_checkbox.isChecked(),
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

    def showEvent(self, event: QShowEvent) -> None:
        for mv in self._movies:
            mv.start()
        self.blinkie_marquee.start()
        super().showEvent(event)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            if self.zone_edit_button.isChecked():
                self.zone_edit_button.setChecked(False)
        super().changeEvent(event)

    def hideEvent(self, event: QHideEvent) -> None:
        for mv in self._movies:
            mv.setPaused(True)
        self.blinkie_marquee.pause()
        if self.zone_edit_button.isChecked():
            self.zone_edit_button.setChecked(False)
        self.show_main_page()
        super().hideEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        for mv in self._movies:
            mv.setPaused(True)
        self.blinkie_marquee.pause()
        if self.zone_edit_button.isChecked():
            self.zone_edit_button.setChecked(False)
        self.show_main_page()
        super().closeEvent(event)

    @property
    def current_config(self) -> AppConfig:
        return replace(self._config)
