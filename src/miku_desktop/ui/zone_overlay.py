"""Interactive semi-transparent blue gingham full-height overlay bands for screen zoning."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QObject, QRect, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from miku_desktop.config import AppConfig, MIN_ZONE_PCT
from miku_desktop.ui.settings_dialog import load_ui_font_family


def _lerp_color(c1: tuple[int, int, int, int], c2: tuple[int, int, int, int], t: float) -> QColor:
    """Linearly interpolate between two RGBA tuples for t in [0, 1]."""
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
        int(round(c1[3] + (c2[3] - c1[3]) * t)),
    )


def _zone_palette_for_pct(pct: int) -> tuple[QColor, QColor, QColor]:
    """Return (medium_stripe, intersection, border) colors for a zone width percentage.

    At 25%, returns the exact baseline pastel blue.
    Below 25% (closer to screen edge), shifts subtly deeper/cooler blue.
    From 25% to 50%, transitions cleanly through pastel lavender (at 37.5%) to pastel pink (at 50%+).
    """
    # Exact baseline at 25%
    base_med = (135, 198, 255, 78)
    base_int = (86, 166, 246, 112)
    base_bdr = (44, 114, 212, 240)

    if pct >= 25:
        # Clean 3-stop gradient: pastel blue (25%) -> pastel lavender (37.5%) -> pastel pink (50%+)
        lav_med = (196, 174, 255, 78)
        lav_int = (158, 128, 248, 112)
        lav_bdr = (128, 86, 218, 240)

        pink_med = (255, 168, 212, 78)
        pink_int = (246, 122, 184, 112)
        pink_bdr = (218, 76, 148, 240)

        t = max(0.0, min(1.0, (pct - 25) / 25.0))
        if t <= 0.5:
            local_t = t * 2.0
            return (
                _lerp_color(base_med, lav_med, local_t),
                _lerp_color(base_int, lav_int, local_t),
                _lerp_color(base_bdr, lav_bdr, local_t),
            )
        local_t = (t - 0.5) * 2.0
        return (
            _lerp_color(lav_med, pink_med, local_t),
            _lerp_color(lav_int, pink_int, local_t),
            _lerp_color(lav_bdr, pink_bdr, local_t),
        )

    # Below 25%: subtly cooler/richer blue toward the screen edge
    deep_med = (96, 168, 252, 82)
    deep_int = (52, 128, 235, 118)
    deep_bdr = (26, 86, 192, 245)
    t = max(0.0, min(1.0, (25 - pct) / 20.0))
    return (
        _lerp_color(base_med, deep_med, t),
        _lerp_color(base_int, deep_int, t),
        _lerp_color(base_bdr, deep_bdr, t),
    )


def _build_gingham_tile(med: QColor, inter: QColor, cell: int = 24) -> QPixmap:
    """Create a seamless 2x2 semi-transparent white + tinted gingham pattern tile."""
    pm = QPixmap(cell * 2, cell * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    # Soft semi-transparent white base across the whole zone
    p.fillRect(0, 0, cell * 2, cell * 2, QColor(255, 255, 255, 58))
    # Medium gingham stripes
    p.fillRect(cell, 0, cell, cell, med)
    p.fillRect(0, cell, cell, cell, med)
    # Intersection cell
    p.fillRect(cell, cell, cell, cell, inter)
    p.end()
    return pm


class ZoneBandWidget(QWidget):
    """Full-height semi-transparent gingham rectangle whose inner edge can be dragged."""

    pct_changed = Signal(str, int)  # (side: 'left'|'right', new_pct)

    HANDLE_GRAB_PX = 16

    def __init__(self, side: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.side = side  # "left" or "right"
        self._pct = 25
        self._screen_rect = QRect(0, 0, 1920, 1080)
        self._dragging_edge = False
        self._brush_pct: int | None = None
        self._gingham_brush = QBrush()
        self._border_color = QColor(44, 114, 212, 240)
        self._refresh_palette()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

    def _refresh_palette(self) -> None:
        if self._brush_pct == self._pct:
            return
        med, inter, border = _zone_palette_for_pct(self._pct)
        self._gingham_brush = QBrush(_build_gingham_tile(med, inter, 24))
        self._border_color = border
        self._brush_pct = self._pct

    def update_geometry(self, screen_rect: QRect, pct: int) -> None:
        self._screen_rect = screen_rect
        self._pct = max(MIN_ZONE_PCT, min(100, int(pct)))
        self._refresh_palette()
        w = max(24, int(round(screen_rect.width() * (self._pct / 100.0))))
        h = screen_rect.height()
        if self.side == "left":
            self.setGeometry(screen_rect.left(), screen_rect.top(), w, h)
        else:
            self.setGeometry(screen_rect.right() - w + 1, screen_rect.top(), w, h)
        self.update()

    def _is_on_inner_handle(self, local_x: int) -> bool:
        if self.side == "left":
            return local_x >= self.width() - self.HANDLE_GRAB_PX
        return local_x <= self.HANDLE_GRAB_PX

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            # Allow grabbing either the inner border or anywhere inside the band to drag smoothly
            self._dragging_edge = True
            self.setCursor(Qt.CursorShape.SizeHorCursor)
            event.accept()
            return
        event.ignore()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging_edge:
            gx = event.globalPosition().toPoint().x()
            sw = max(1, self._screen_rect.width())
            if self.side == "left":
                raw_pct = int(round(((gx - self._screen_rect.left()) / sw) * 100.0))
            else:
                raw_pct = int(round(((self._screen_rect.right() - gx) / sw) * 100.0))
            new_pct = max(MIN_ZONE_PCT, min(100, raw_pct))
            if new_pct != self._pct:
                self._pct = new_pct
                self.pct_changed.emit(self.side, new_pct)
            event.accept()
            return

        if self._is_on_inner_handle(int(event.position().x())):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging_edge:
            self._dragging_edge = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        event.ignore()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Semi-transparent dynamic gingham pattern fill
        painter.fillRect(self.rect(), self._gingham_brush)

        # Crisp draggable inner border line matching current zone tint
        pen = QPen(self._border_color, 4)
        painter.setPen(pen)
        if self.side == "left":
            x = self.width() - 2
            painter.drawLine(x, 0, x, self.height())
        else:
            painter.drawLine(2, 0, 2, self.height())

        # Percentage badge in the vertical center (Win95 light style)
        label = f"{'Left' if self.side == 'left' else 'Right'}: {self._pct}%"
        font = QFont(load_ui_font_family(), 12, QFont.Weight.Bold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(label) + 20
        th = fm.height() + 10
        if self.width() >= tw + 8:
            bx = (self.width() - tw) // 2
            by = (self.height() - th) // 2
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#D4D0C8"))
            painter.drawRect(bx, by, tw, th)
            painter.setPen(QPen(QColor("#F7F4EE"), 2))
            painter.drawLine(bx, by, bx + tw, by)
            painter.drawLine(bx, by, bx, by + th)
            painter.setPen(QPen(QColor("#4F453E"), 2))
            painter.drawLine(bx, by + th, bx + tw, by + th)
            painter.drawLine(bx + tw, by, bx + tw, by + th)
            painter.setPen(QColor("#2B211C"))
            painter.drawText(QRect(bx, by, tw, th), Qt.AlignmentFlag.AlignCenter, label)

        painter.end()


class ZoneOverlayManager(QObject):
    """Coordinates left and right red zone overlay bands during zone-editing mode."""

    config_changed = Signal(object)  # emits updated AppConfig

    def __init__(self, config: AppConfig, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._config = replace(config)
        self._editing = False

        self.left_band = ZoneBandWidget("left")
        self.right_band = ZoneBandWidget("right")
        self.left_band.pct_changed.connect(self._on_band_resized)
        self.right_band.pct_changed.connect(self._on_band_resized)

    @property
    def is_editing(self) -> bool:
        return self._editing

    def _screen_rect(self) -> QRect:
        screen = QApplication.primaryScreen()
        return screen.geometry() if screen else QRect(0, 0, 1920, 1080)

    def set_editing(self, active: bool) -> None:
        self._editing = bool(active)
        self._refresh()

    def sync_config(self, config: AppConfig) -> None:
        self._config = replace(config)
        self._refresh()

    def _refresh(self) -> None:
        if not self._editing or self._config.zone_full_screen:
            self.left_band.hide()
            self.right_band.hide()
            return

        srect = self._screen_rect()
        if self._config.zone_left_enabled:
            self.left_band.update_geometry(srect, self._config.zone_left_pct)
            self.left_band.show()
        else:
            self.left_band.hide()

        if self._config.zone_right_enabled:
            self.right_band.update_geometry(srect, self._config.zone_right_pct)
            self.right_band.show()
        else:
            self.right_band.hide()

    def _on_band_resized(self, side: str, new_pct: int) -> None:
        left_pct = new_pct if side == "left" else self._config.zone_left_pct
        right_pct = new_pct if side == "right" else self._config.zone_right_pct
        updated = AppConfig(
            enabled=self._config.enabled,
            scale=self._config.scale,
            volume=self._config.volume,
            muted=self._config.muted,
            sit_only_mode=self._config.sit_only_mode,
            dance_enabled=self._config.dance_enabled,
            dance_volume_threshold=self._config.dance_volume_threshold,
            autostart=self._config.autostart,
            zone_full_screen=False,  # AppConfig.__post_init__ auto-enables if overlapping!
            zone_left_enabled=self._config.zone_left_enabled,
            zone_right_enabled=self._config.zone_right_enabled,
            zone_left_pct=left_pct,
            zone_right_pct=right_pct,
            last_x=self._config.last_x,
            last_y=self._config.last_y,
        )
        self._config = updated
        self._refresh()
        self.config_changed.emit(updated)

    def hide_all(self) -> None:
        self._editing = False
        self.left_band.hide()
        self.right_band.hide()
