"""The card shown while Echo Light opens. Updates happen inside it."""
from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QWidget

from .assets import asset
from .light_shell import LightShell

GOLD = QColor(184, 158, 103, 225)


class SplashCard(QWidget):
    WIDTH, HEIGHT = 420, 630
    RADIUS = 24
    AT_LEAST_MS = 1100  # never just flickers past
    HOLD_MS = 1000  # how long the finished bar stays
    FADE_MS = 400

    def __init__(self, version: str, over: QRect | None = None) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window | Qt.WindowType.NoDropShadowWindowHint)
        self.setWindowTitle("Echo Light")
        self.setWindowIcon(QIcon(asset("app_icon.png")))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._version = version
        self._art = QPixmap(asset("background_square.png"))
        self._emblem = QPixmap(asset("app_icon.png"))
        self.label = "LOADING…"
        self.progress = 0.04
        self._opened = time.monotonic()
        self._bar = QVariantAnimation(self)
        self._bar.setDuration(350)
        self._bar.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._bar.valueChanged.connect(self._set_progress)
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(self.FADE_MS)
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.valueChanged.connect(lambda value: self.setWindowOpacity(float(value)))

        # Centred on the screen the window is on, or the main one.
        screen = (QGuiApplication.screenAt(over.center()) if over else None) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self._scale = min(1.0, (area.height() - 40) / self.HEIGHT)
        self.setFixedSize(round(self.WIDTH * self._scale), round(self.HEIGHT * self._scale))
        self.move(area.x() + (area.width() - self.width()) // 2, area.y() + (area.height() - self.height()) // 2)

    def say(self, label: str, progress: float) -> None:
        """Change the words under the bar and how full it is (0 to 1)."""
        self.label = label.upper()
        self._bar.stop()
        self._bar.setStartValue(self.progress)
        self._bar.setEndValue(max(0.04, min(1.0, progress)))
        self._bar.start()
        self.update()

    def _set_progress(self, value) -> None:
        self.progress = float(value)
        self.update()

    def leave(self, reveal: Callable[[], None]) -> None:
        """Fill the bar, show what is behind the card with reveal(), then fade away."""
        self.say(self.label, 1.0)
        shown_ms = int((time.monotonic() - self._opened) * 1000)

        def go() -> None:
            reveal()
            self.raise_()
            self._fade.finished.connect(self.close)
            self._fade.finished.connect(self.deleteLater)
            self._fade.start()

        QTimer.singleShot(max(self.AT_LEAST_MS - shown_ms, 0) + self.HOLD_MS, go)

    def save_picture(self, path: Path) -> tuple[int, int, int]:
        """Save the card as it looks now, for the installer to carry on showing.
        Returns where it is and its corner radius, in the screen's own pixels."""
        self._bar.stop()
        self._set_progress(self._bar.endValue())
        # A .bmp has no transparency; the installer rounds the corners itself.
        if not self.grab().toImage().convertToFormat(QImage.Format.Format_RGB32).save(str(path), "BMP"):
            raise OSError(f"could not save {path}")
        ratio = self.devicePixelRatioF()
        x, y = round(self.x() * ratio), round(self.y() * ratio)
        if sys.platform == "win32" and QGuiApplication.platformName() == "windows":
            rect = wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(wintypes.HWND(int(self.winId())), ctypes.byref(rect))
            x, y = rect.left, rect.top
        return x, y, round(self.RADIUS * self._scale * ratio)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.scale(self._scale, self._scale)
        w, h = float(self.WIDTH), float(self.HEIGHT)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), self.RADIUS, self.RADIUS)
        painter.setClipPath(path)

        # The app's own background, its middle filling the card, under a dark veil.
        art_h = float(self._art.height())
        art_w = art_h * w / h
        painter.drawPixmap(QRectF(0, 0, w, h), self._art, QRectF((self._art.width() - art_w) / 2.0, 0, art_w, art_h))
        veil = QLinearGradient(0, 0, 0, h)
        for stop, alpha in ((0.0, 150), (0.5, 95), (1.0, 175)):
            veil.setColorAt(stop, QColor(7, 9, 10, alpha))
        painter.fillRect(QRectF(0, 0, w, h), veil)

        painter.drawPixmap(QRectF(w / 2 - 38, 150, 76, 76), self._emblem, QRectF(self._emblem.rect()))
        title = self._font(24)
        metrics = QFontMetricsF(title)
        echo = LightShell._tracked_text_width(metrics, "ECHO", 6.0)
        light = LightShell._tracked_text_width(metrics, "LIGHT", 6.0)
        x = (w - echo - 20.0 - light) / 2.0
        LightShell._draw_tracked_text(painter, "ECHO", x, 282.0, title, LightShell.UBAR_PRIMARY_COLOR, 6.0)
        LightShell._draw_tracked_text(painter, "LIGHT", x + echo + 20.0, 282.0, title, LightShell.UBAR_SECONDARY_COLOR, 6.0)
        self._centred(painter, "CAPTURE EVERY WORD", 312.0, self._font(10), QColor(177, 182, 179, 205), 4.0)
        painter.setPen(QPen(GOLD, 1.0))
        painter.drawLine(QPointF(w / 2 - 14, 336), QPointF(w / 2 + 14, 336))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(236, 235, 232, 41))
        painter.drawRoundedRect(QRectF(w / 2 - 120, 400, 240, 4), 2, 2)
        painter.setBrush(GOLD)
        painter.drawRoundedRect(QRectF(w / 2 - 120, 400, 240 * self.progress, 4), 2, 2)
        self._centred(painter, self.label, 430.0, self._font(10), LightShell.UBAR_PRIMARY_COLOR, 2.4)
        self._centred(painter, self._version.upper(), h - 20, self._font(9), LightShell.UBAR_SECONDARY_COLOR, 1.2)

    @staticmethod
    def _font(pixels: int) -> QFont:
        font = QFont("Segoe UI")
        font.setPixelSize(pixels)
        return font

    def _centred(self, painter: QPainter, text: str, baseline: float, font: QFont, color: QColor, tracking: float) -> None:
        width = LightShell._tracked_text_width(QFontMetricsF(font), text, tracking)
        LightShell._draw_tracked_text(painter, text, (self.WIDTH - width) / 2.0, baseline, font, color, tracking)
