from __future__ import annotations

import ctypes
import logging
import math
import sys
import time

from PyQt6.QtCore import (QEvent, QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt,
                          QVariantAnimation, QThread, QTimer, pyqtSignal)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QConicalGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QAbstractButton, QGraphicsOpacityEffect, QWidget

from .assets import asset
from .shortcuts import FunctionIds, ShortcutIds, build_default_registry

LOG = logging.getLogger("echo.gui")


class TranscriptionWorker(QThread):
    """Thin Qt adapter around the proven GhostWhisper v0.3.2 engine."""
    progress = pyqtSignal(float, float, float)  # percent, elapsed, processed seconds (reserved)
    status = pyqtSignal(str)
    completed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, media_path: str, output_dir: str, formats: tuple[str, ...],
                 language: str | None = None, model_name: str = "small", parent=None) -> None:
        super().__init__(parent)
        self.media_path = media_path
        self.output_dir = output_dir
        self.formats = formats
        self.language = language
        self.model_name = model_name
        self._cancel_event = None
        self._engine = None

    def cancel(self) -> None:
        LOG.info("CHECKPOINT CANCEL_REQUESTED source=%s", self.media_path)
        if self._cancel_event is not None:
            self._cancel_event.set()
        if self._engine is not None:
            self._engine.cancel()

    def run(self) -> None:
        import threading
        from dataclasses import replace
        started = time.monotonic()
        try:
            from .whisper_engine import CancelledError, TranscriptionEngine
            LOG.info("CHECKPOINT ENGINE_REQUESTED source=%s output=%s", self.media_path, self.output_dir)
            self.status.emit("Starting engine")
            self._cancel_event = threading.Event()
            engine = TranscriptionEngine()
            # Preserve every v0.3.2 optimized profile value. Only the model name
            # changes when the existing Echo selector explicitly supplies one.
            if self.model_name and self.model_name != engine.profile.model_size:
                engine.profile = replace(engine.profile, model_size=self.model_name)
            self._engine = engine
            LOG.info("CHECKPOINT PROCESS_STARTING profile=%s", engine.profile.as_dict())

            def on_progress(percent: float, message: str) -> None:
                elapsed = time.monotonic() - started
                LOG.info("ENGINE_PROGRESS %.2f %s", percent, message)
                self.status.emit(message or "Transcribing")
                self.progress.emit(float(percent), elapsed, 0.0)

            def on_log(message: str) -> None:
                LOG.info("GHOSTWHISPER %s", message)

            result = engine.transcribe(
                self.media_path,
                self.output_dir,
                language=self.language,
                progress=on_progress,
                log=on_log,
                cancel_event=self._cancel_event,
            )
            LOG.info("CHECKPOINT OUTPUT_WRITTEN txt=%s srt=%s vtt=%s", result.txt_path, result.srt_path, result.vtt_path)
            self.progress.emit(100.0, time.monotonic() - started, result.media_duration_seconds)
            self.status.emit("Complete")
            LOG.info("CHECKPOINT COMPLETE source=%s", self.media_path)
            self.completed.emit(self.output_dir)
        except CancelledError:
            LOG.info("CHECKPOINT CANCELLED source=%s", self.media_path)
            self.status.emit("Cancelled")
        except Exception as exc:
            LOG.exception("CHECKPOINT ENGINE_FAILED source=%s", self.media_path)
            self.failed.emit(str(exc))
        finally:
            self._engine = None


class WindowButton(QAbstractButton):
    """Asset-driven Echo title-bar control.

    Resting state uses the restrained TRANSCRIBER treatment. Hover cross-fades
    into the brighter/heavier ECHO treatment. Press feedback is geometric: the
    glyph moves fractionally inward/downward and contracts inside a stationary
    hit box.
    """

    def __init__(
        self,
        default_asset: str,
        hover_asset: str,
        *,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)

        self._default_name = ""
        self._hover_name = ""
        self._default = QPixmap()
        self._hover = QPixmap()
        self._glyph_size = QSize(15, 15)
        self._glyph_offset = QPointF(0.0, 0.0)
        self._hover_progress = 0.0
        self._press_progress = 0.0
        self._mouse_hovered = False
        self._keyboard_selected = False
        self._snap_glyph_y_to_device = False

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(105)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._set_hover_progress)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(62)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.valueChanged.connect(self._set_press_progress)

        self.pressed.connect(lambda: self._animate_press(1.0))
        self.released.connect(lambda: self._animate_press(0.0))

        self.set_icon_assets(default_asset, hover_asset)

    def set_icon_assets(self, default_asset: str, hover_asset: str) -> None:
        if (default_asset, hover_asset) == (self._default_name, self._hover_name):
            return
        self._default_name = default_asset
        self._hover_name = hover_asset
        self._default = QPixmap(asset(default_asset))
        self._hover = QPixmap(asset(hover_asset))
        if self._default.isNull() or self._hover.isNull():
            raise RuntimeError(
                f"Window control assets could not be loaded: {default_asset}, {hover_asset}"
            )
        self.update()

    def set_glyph_size(self, size: QSize) -> None:
        self._glyph_size = size
        self.update()

    def set_glyph_offset(self, offset: QPointF) -> None:
        self._glyph_offset = offset
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_progress)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def set_keyboard_selected(self, selected: bool) -> None:
        self._keyboard_selected = selected
        self._animate_hover(1.0 if (self._mouse_hovered or selected) else 0.0)

    def set_device_y_snap(self, enabled: bool) -> None:
        self._snap_glyph_y_to_device = enabled
        self.update()

    def _animate_press(self, target: float) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_progress)
        self._press_anim.setEndValue(target)
        self._press_anim.start()

    def _set_hover_progress(self, value) -> None:
        self._hover_progress = float(value)
        self.update()

    def _set_press_progress(self, value) -> None:
        self._press_progress = float(value)
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._mouse_hovered = True
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._mouse_hovered = False
        self._animate_hover(1.0 if self._keyboard_selected else 0.0)
        if not self.isDown():
            self._animate_press(0.0)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        p = self._press_progress
        scale = 1.0 - (0.055 * p)
        down = 1.25 * p
        width = self._glyph_size.width() * scale
        height = self._glyph_size.height() * scale
        x = (self.width() - width) / 2.0 + self._glyph_offset.x()
        y = (self.height() - height) / 2.0 + self._glyph_offset.y() + down
        if self._snap_glyph_y_to_device:
            dpr = max(1.0, self.devicePixelRatioF())
            absolute_y = self.y() + y
            snapped_y = round(absolute_y * dpr) / dpr
            y += snapped_y - absolute_y
        target = QRectF(x, y, width, height)

        pressed_opacity = 1.0 - (0.12 * p)
        h = self._hover_progress

        if h < 1.0:
            painter.setOpacity((1.0 - h) * pressed_opacity)
            painter.drawPixmap(target, self._default, QRectF(self._default.rect()))
        if h > 0.0:
            painter.setOpacity(h * pressed_opacity)
            painter.drawPixmap(target, self._hover, QRectF(self._hover.rect()))


class GlassPanelSurface:
    """Reusable coded glass surface shared by Echo panel instances.

    Geometry and future expand/collapse state stay with the owning panel. This
    renderer owns only the visual material: vertical fill, perimeter, radius,
    and antialiasing.
    """

    def __init__(self, fill_stops, edge_stops) -> None:
        self._fill_stops = tuple(fill_stops)
        self._edge_stops = tuple(edge_stops)

    @staticmethod
    def _gradient(rect: QRectF, stops) -> QLinearGradient:
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        for position, rgba in stops:
            gradient.setColorAt(position, QColor(*rgba))
        return gradient

    def paint(self, painter: QPainter, rect: QRectF, radius: float) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(self._gradient(rect, self._fill_stops))
        painter.setPen(QPen(self._gradient(rect, self._edge_stops), 1.0))
        painter.drawRoundedRect(rect, radius, radius)
        painter.restore()


class MicButton(QAbstractButton):
    """Vector microphone control matching the approved concept.

    Mic 12 refines only the button face and custom microphone glyph against the approved concept.
    Recording behavior is intentionally not connected yet.
    """

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self._hover = 0.0
        self._press = 0.0
        self._active_red = False
        self._active_ring_angle = 0.0
        self._active_ring_timer = QTimer(self)
        self._active_ring_timer.setInterval(33)
        self._active_ring_timer.timeout.connect(self._advance_active_ring)
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(120)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._set_hover)
        self.pressed.connect(lambda: self._set_press(1.0))
        self.released.connect(lambda: self._set_press(0.0))

    def setActiveRed(self, active: bool) -> None:
        self._active_red = bool(active)
        if self._active_red:
            if not self._active_ring_timer.isActive():
                self._active_ring_timer.start()
        else:
            self._active_ring_timer.stop()
            self._active_ring_angle = 0.0
        self.update()

    def _advance_active_ring(self) -> None:
        self._active_ring_angle = (self._active_ring_angle + 2.4) % 360.0
        self.update()

    def _set_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _set_press(self, value: float) -> None:
        self._press = value
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center = QPointF(self.width() / 2.0, self.height() / 2.0)

        # Mic 12: keep the control visually close to the glass surface. The concept
        # reads as a softly illuminated disc, not a button sunk into a dark well.
        # A broad low-alpha bloom replaces the former dark moat/recess treatment.
        bloom = QRadialGradient(center, self.width() * 0.50)
        bloom.setColorAt(0.58, QColor(210, 195, 151, 0))
        bloom.setColorAt(0.73, QColor(210, 195, 151, round(28 + 9 * self._hover)))
        bloom.setColorAt(0.88, QColor(189, 172, 128, round(14 + 5 * self._hover)))
        bloom.setColorAt(1.00, QColor(189, 172, 128, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bloom)
        painter.drawEllipse(QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0))

        # The face is deliberately flatter and more uniform than Mic 3. A small
        # top-left lift gives material depth without making the center look buried.
        inset = 9.0 + 0.5 * self._press
        circle = QRectF(inset, inset, self.width() - 2 * inset, self.height() - 2 * inset)
        fill = QRadialGradient(QPointF(center.x() - 7.0, center.y() - 8.0), circle.width() * 0.92)
        fill.setColorAt(0.0, QColor(43, 49, 47, 246))
        fill.setColorAt(0.72, QColor(31, 37, 35, 247))
        fill.setColorAt(1.0, QColor(27, 32, 31, 248))
        painter.setBrush(fill)
        # Idle retains Echo's restrained gold edge. Active transcription removes
        # gold completely and substitutes the approved muted-red pulse treatment.
        if not self._active_red:
            painter.setPen(QPen(QColor(184, 158, 103, 225), 0.9))
            painter.drawEllipse(circle)
        else:
            ring_rect = circle.adjusted(-1.8, -1.8, 1.8, 1.8)
            # Soft red aura, feathered outward. This is intentionally not another
            # hard ring and stays visually subordinate to the rotating edge.
            aura_rect = ring_rect.adjusted(-9.0, -9.0, 9.0, 9.0)
            aura = QRadialGradient(center, aura_rect.width()/2.0)
            aura.setColorAt(0.66, QColor(125, 25, 30, 0))
            aura.setColorAt(0.76, QColor(137, 29, 34, 28))
            aura.setColorAt(0.86, QColor(145, 31, 36, 18))
            aura.setColorAt(1.00, QColor(145, 31, 36, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(aura)
            painter.drawEllipse(aura_rect)

            # Deep red only, with a small luminance variation that makes rotation
            # perceptible without introducing orange/gold or a spinner-like wedge.
            ring = QConicalGradient(center, self._active_ring_angle)
            ring.setColorAt(0.00, QColor(158, 38, 43, 238))
            ring.setColorAt(0.16, QColor(143, 31, 37, 232))
            ring.setColorAt(0.42, QColor(118, 24, 31, 222))
            ring.setColorAt(0.66, QColor(132, 27, 34, 228))
            ring.setColorAt(0.86, QColor(166, 41, 46, 240))
            ring.setColorAt(1.00, QColor(158, 38, 43, 238))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ring, 1.75))
            painter.drawEllipse(ring_rect)

        # Custom concept glyph. This intentionally avoids the stock microphone
        # silhouette: a tall narrow capsule, open lower cradle, restrained stem,
        # and short foot, all in the same clean thin-line language as the OS icons.
        cx = center.x()
        cy = center.y() - 1.5 + 0.5 * self._press
        pen = QPen(QColor(241, 243, 241, 240), 1.85)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        capsule = QPainterPath()
        capsule.moveTo(cx, cy - 13.5)
        capsule.cubicTo(cx - 5.0, cy - 13.5, cx - 6.1, cy - 11.0, cx - 6.1, cy - 8.3)
        capsule.lineTo(cx - 6.1, cy + 3.9)
        capsule.cubicTo(cx - 6.1, cy + 6.8, cx - 4.1, cy + 8.5, cx, cy + 8.5)
        capsule.cubicTo(cx + 4.1, cy + 8.5, cx + 6.1, cy + 6.8, cx + 6.1, cy + 3.9)
        capsule.lineTo(cx + 6.1, cy - 8.3)
        capsule.cubicTo(cx + 6.1, cy - 11.0, cx + 5.0, cy - 13.5, cx, cy - 13.5)
        painter.drawPath(capsule)

        cradle = QPainterPath()
        cradle.moveTo(cx - 10.2, cy + 3.6)
        cradle.cubicTo(cx - 10.2, cy + 10.2, cx - 5.8, cy + 12.8, cx, cy + 12.8)
        cradle.cubicTo(cx + 5.8, cy + 12.8, cx + 10.2, cy + 10.2, cx + 10.2, cy + 3.6)
        painter.drawPath(cradle)
        painter.drawLine(QPointF(cx, cy + 12.8), QPointF(cx, cy + 17.2))
        painter.drawLine(QPointF(cx - 5.5, cy + 17.2), QPointF(cx + 5.5, cy + 17.2))


class LightShell(QWidget):
    """Echo Light's window shell: frameless frame, aspect-locked resize, window drag,
    OS buttons, Alt navigation, Function Bar/Landing expansion, mic and prompt painting."""

    BASE_W = 1604
    BASE_H = 913
    BASE_H = 913
    ASPECT = BASE_W / BASE_H

    INITIAL_W = 1093
    INITIAL_H = 622

    MIN_W = 640
    MIN_H = round(MIN_W / ASPECT)
    RESIZE_GRAB_MARGIN = 8
    RESTORED_CORNER_RADIUS = 34

    BRAND_LEFT_INSET = 20
    BRAND_TOP_INSET = 18
    BRAND_DISPLAY_W = 180
    BRAND_DISPLAY_H = 31
    BRAND_BASELINE_WINDOW_W = 690
    BRAND_MAX_SCALE = 1.18

    FUNCTION_BAR_W = 360
    FUNCTION_BAR_H = 240
    FUNCTION_BAR_TOP = 156
    FUNCTION_BAR_RADIUS = 13.0

    MIC_BUTTON_SIZE = 104
    MIC_CENTER_OFFSET_Y = 84.0
    MIC_RING_DIAMETERS = (124.0, 158.0, 198.0, 242.0)
    MIC_RING_ALPHAS = (45, 29, 17, 8)

    UBAR_PRIMARY_TEXT = "DRAG & DROP MEDIA HERE"
    UBAR_SECONDARY_TEXT = "OR CLICK FOR MORE OPTIONS"
    UBAR_PRIMARY_BASELINE_FROM_BOTTOM = 35.0
    UBAR_SECONDARY_BASELINE_FROM_BOTTOM = 16.0
    UBAR_PRIMARY_COLOR = QColor(240, 242, 240, 238)  # exact center ECHO tone
    UBAR_SECONDARY_COLOR = QColor(245, 245, 245, 120)  # exact TRANSCRIBER tone

    SESSION_BAR_W = 360
    SESSION_BAR_TOP = 407
    SESSION_BAR_RADIUS = 13.0

    CENTER_TITLE_BASELINE_Y = 92.0
    CENTER_SUBTITLE_BASELINE_Y = 115.0
    CENTER_DIVIDER_Y = 135.0
    CENTER_DIVIDER_W = 27.0
    CENTER_DIVIDER_THICKNESS = 1.0

    LANDING_SHELL_MARGIN_RATIO = 36.0 / 1672.0
    LANDING_RADIUS_RATIO = 45.0 / 1672.0
    LANDING_ANIMATION_MS = 260

    FUNCTION_FILL_STOPS = (
        (0.00, (82, 91, 90, 255)),
        (0.15, (64, 69, 69, 255)),
        (0.20, (56, 65, 66, 255)),
        (0.25, (50, 59, 59, 255)),
        (0.30, (46, 54, 54, 255)),
        (0.35, (42, 49, 50, 255)),
        (0.40, (37, 46, 46, 255)),
        (0.45, (33, 40, 40, 255)),
        (0.50, (27, 35, 34, 255)),
        (0.55, (25, 30, 31, 252)),
        (0.60, (23, 28, 29, 249)),
        (0.65, (19, 25, 25, 246)),
        (0.70, (17, 22, 23, 243)),
        (0.75, (14, 19, 20, 240)),
        (0.80, (13, 18, 18, 237)),
        (0.85, (20, 25, 25, 234)),
        (0.90, (21, 26, 26, 231)),
        (0.95, (23, 27, 28, 228)),
        (1.00, (29, 33, 33, 225)),
    )
    FUNCTION_EDGE_STOPS = (
        (0.00, (126, 134, 132, 220)),
        (0.18, (99, 108, 107, 205)),
        (0.40, (72, 80, 79, 185)),
        (0.68, (51, 59, 59, 165)),
        (1.00, (33, 40, 40, 145)),
    )
    SESSION_FILL_STOPS = (
        (0.00, (32, 37, 37, 200)),
        (0.20, (31, 35, 36, 190)),
        (0.40, (28, 32, 33, 200)),
        (0.60, (24, 28, 29, 215)),
        (0.80, (20, 24, 25, 230)),
        (1.00, (18, 22, 23, 238)),
    )
    SESSION_EDGE_STOPS = (
        (0.00, (92, 105, 102, 170)),
        (0.35, (70, 80, 78, 155)),
        (0.70, (48, 57, 56, 150)),
        (1.00, (34, 42, 42, 145)),
    )

    CONTROL_CENTER_Y = 24.5
    DEFAULT_GAP_MIN_TO_MAX = 28.5
    DEFAULT_GAP_MAX_TO_CLOSE = 28.0
    OS_GROUP_OFFSET_X = -6
    OS_GROUP_OFFSET_Y = 6
    ESC_DOUBLE_TAP_SECONDS = 0.35

    _DWMWA_NCRENDERING_POLICY = 2
    _DWMNCRP_DISABLED = 1
    _DWMWA_WINDOW_CORNER_PREFERENCE = 33
    _DWMWCP_DONOTROUND = 1
    _DWMWA_BORDER_COLOR = 34
    _DWMWA_COLOR_NONE = 0xFFFFFFFE


    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Echo Light")
        # Empty until real completed transcription sessions exist. View All is
        # deliberately disabled in this initial zero-session state.
        self._recent_sessions = []
        self._mic_button = MicButton(self)
        self._mic_button.setFixedSize(self.MIC_BUTTON_SIZE, self.MIC_BUTTON_SIZE)
        self.setWindowIcon(QIcon(asset("app_icon.png")))
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMinimumSize(self.MIN_W, self.MIN_H)
        self.setMouseTracking(True)

        self._background_square = QPixmap(asset("background_square.png"))
        self._landing_workspace_reference = QPixmap(asset("landing_workspace_reference.png"))
        if self._landing_workspace_reference.isNull():
            raise RuntimeError("Could not load approved Landing workspace reference asset")
        if self._background_square.isNull():
            raise RuntimeError("Approved background asset could not be loaded")

        self._brand_top_left = QPixmap(asset("brand_top_left.png"))
        if self._brand_top_left.isNull():
            raise RuntimeError("Brand top-left asset could not be loaded")

        # Function and session bars are separate panel instances backed by the
        # same reusable surface type. Their geometry/state remain independent.
        self._function_surface = GlassPanelSurface(
            self.FUNCTION_FILL_STOPS, self.FUNCTION_EDGE_STOPS
        )
        self._session_surface = GlassPanelSurface(
            self.SESSION_FILL_STOPS, self.SESSION_EDGE_STOPS
        )

        # Ubar 5 interaction state. The function surface itself is the media target.
        # Press feedback belongs to the surface only; the mic remains a separate child
        # control and is never translated by this state.
        self._function_pressed = False
        self._function_press_armed = False
        self._selected_media_paths: list[str] = []
        self._save_dir: str = ""
        # tSet 1: first functional transcription controls/state.
        self._transcribe_worker: TranscriptionWorker | None = None
        self._transcribe_elapsed = 0.0
        self._transcribe_status = "Ready"

        # Landing 1 transition state. 0.0 is Home; 1.0 is the blank landing workspace.
        self._landing_progress = 0.0
        self._landing_open = False
        self._landing_anim = QVariantAnimation(self)
        self._landing_anim.setDuration(self.LANDING_ANIMATION_MS)
        self._landing_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._landing_anim.valueChanged.connect(self._set_landing_progress)

        self._mic_opacity = QGraphicsOpacityEffect(self._mic_button)
        self._mic_opacity.setOpacity(1.0)
        self._mic_button.setGraphicsEffect(self._mic_opacity)

        self._drag_global: QPointF | None = None
        self._drag_window: QPoint | None = None
        self._manual_resize_edges = Qt.Edge(0)
        self._resize_start_global: QPointF | None = None
        self._resize_start_geometry: QRect | None = None

        self.min_btn = WindowButton(
            "window_minimize.png", "window_minimize_hover.png", parent=self
        )
        self.max_btn = WindowButton(
            "window_maximize.png", "window_maximize_hover.png", parent=self
        )
        self.close_btn = WindowButton(
            "window_close.png", "window_close_hover.png", parent=self
        )

        self.min_btn.clicked.connect(self._minimize_window)
        self.max_btn.clicked.connect(self._toggle_maximize)
        self.close_btn.clicked.connect(self._close_window)
        self._mic_button.clicked.connect(self._open_live_transcription_landing)

        self._shortcut_registry = build_default_registry()
        self._alt_mode = False
        self._os_selection_index: int | None = None
        self._wire_shortcut_functions()

        self.min_btn.set_device_y_snap(True)

        self._set_initial_geometry()
        self._position_window_controls()
        self._position_mic_button()
        self._sync_maximize_asset()
        r = self._landing_rect()
        LOG.info(
            "Landing workspace logical_px x=%.2f y=%.2f w=%.2f h=%.2f window=%sx%s",
            r.x(), r.y(), r.width(), r.height(), self.width(), self.height(),
        )
        LOG.info("Echo window initialized")

    @property
    def shortcut_registry(self):
        return self._shortcut_registry

    def _wire_shortcut_functions(self) -> None:
        handlers = {
            FunctionIds.OS_NAVIGATION_MODE: self._enter_alt_mode,
            FunctionIds.HOME: self._return_home,
            FunctionIds.RESET_WINDOW: self._reset_default_geometry,
            FunctionIds.OS_SELECT_PREVIOUS: lambda: self._move_os_selection(-1),
            FunctionIds.OS_SELECT_NEXT: lambda: self._move_os_selection(1),
            FunctionIds.OS_EXECUTE_SELECTED: self._execute_selected_os_control,
        }
        for designation, handler in handlers.items():
            self._shortcut_registry.set_function_handler(designation, handler)

    def _os_buttons(self) -> tuple[WindowButton, WindowButton, WindowButton]:
        return (self.min_btn, self.max_btn, self.close_btn)

    def _clear_os_selection(self) -> None:
        for button in self._os_buttons():
            button.set_keyboard_selected(False)
        self._os_selection_index = None

    def _enter_alt_mode(self) -> None:
        self._alt_mode = True

    def _leave_alt_mode(self) -> None:
        self._alt_mode = False
        self._clear_os_selection()

    def _move_os_selection(self, direction: int) -> None:
        buttons = self._os_buttons()
        if self._os_selection_index is None:
            self._os_selection_index = 0 if direction > 0 else len(buttons) - 1
        else:
            self._os_selection_index = (self._os_selection_index + direction) % len(buttons)
        for index, button in enumerate(buttons):
            button.set_keyboard_selected(index == self._os_selection_index)
        LOG.debug("OS keyboard selection index=%s", self._os_selection_index)

    def _execute_selected_os_control(self) -> None:
        if self._os_selection_index is None:
            return
        self._os_buttons()[self._os_selection_index].animateClick()

    def _return_home(self) -> None:
        # The current v0.0.1 shell is already the Home surface. Future screens
        # will route here through the same locked function designation.
        LOG.info("Shortcut: return home")
        self._clear_os_selection()
        self._close_landing()

    @staticmethod
    def _number_shortcut_for_key(key: int) -> str | None:
        mapping = {
            Qt.Key.Key_0: ShortcutIds.ALT_0,
            Qt.Key.Key_1: ShortcutIds.ALT_1,
            Qt.Key.Key_2: ShortcutIds.ALT_2,
            Qt.Key.Key_3: ShortcutIds.ALT_3,
            Qt.Key.Key_4: ShortcutIds.ALT_4,
            Qt.Key.Key_5: ShortcutIds.ALT_5,
            Qt.Key.Key_6: ShortcutIds.ALT_6,
            Qt.Key.Key_7: ShortcutIds.ALT_7,
            Qt.Key.Key_8: ShortcutIds.ALT_8,
            Qt.Key.Key_9: ShortcutIds.ALT_9,
        }
        return mapping.get(key)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        etype = event.type()
        if etype == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Alt and not event.isAutoRepeat():
                self._shortcut_registry.invoke_shortcut(ShortcutIds.ALT_MODE)
                return True

            alt_active = self._alt_mode or bool(
                event.modifiers() & Qt.KeyboardModifier.AltModifier
            )

            if key == Qt.Key.Key_Escape and not event.isAutoRepeat():
                self._handle_escape_press(alt_active)
                return True

            if alt_active:
                if key == Qt.Key.Key_Backspace:
                    self._shortcut_registry.invoke_shortcut(ShortcutIds.ALT_BACKSPACE)
                    return True
                if key == Qt.Key.Key_Left:
                    self._shortcut_registry.invoke_shortcut(ShortcutIds.ALT_LEFT)
                    return True
                if key == Qt.Key.Key_Right:
                    self._shortcut_registry.invoke_shortcut(ShortcutIds.ALT_RIGHT)
                    return True
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self._shortcut_registry.invoke_shortcut(ShortcutIds.ALT_ENTER)
                    return True
                number_shortcut = self._number_shortcut_for_key(key)
                if number_shortcut is not None:
                    self._shortcut_registry.invoke_shortcut(number_shortcut)
                    return True

        elif etype == QEvent.Type.KeyRelease:
            if event.key() == Qt.Key.Key_Alt and not event.isAutoRepeat():
                self._leave_alt_mode()
                return True

        return super().eventFilter(watched, event)

    def _default_geometry(self) -> QRect:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return QRect(0, 0, self.INITIAL_W, self.INITIAL_H)

        avail = screen.availableGeometry()
        fit = min(
            1.0,
            max(0.1, (avail.width() - 48) / self.INITIAL_W),
            max(0.1, (avail.height() - 48) / self.INITIAL_H),
        )
        w = max(self.MIN_W, round(self.INITIAL_W * fit))
        h = round(w / self.ASPECT)
        if h > avail.height() - 48:
            h = max(self.MIN_H, avail.height() - 48)
            w = round(h * self.ASPECT)
        return QRect(
            avail.x() + (avail.width() - w) // 2,
            avail.y() + (avail.height() - h) // 2,
            w,
            h,
        )

    def _set_initial_geometry(self) -> None:
        g = self._default_geometry()
        self.setGeometry(g)
        LOG.info("Initial window geometry %sx%s at %s,%s", g.width(), g.height(), g.x(), g.y())

    def _spacing_factor(self) -> float:
        """Let spacing breathe with window size without ever crowding glyphs.

        At the approved default size the factor is exactly 1.0. Smaller windows
        compress spacing only slightly; larger windows open it gradually. Glyph
        artwork itself never scales.
        """
        ratio = max(0.1, self.width() / self.INITIAL_W)
        return max(0.90, min(1.20, math.pow(ratio, 0.35)))

    def _position_window_controls(self) -> None:
        hit_w = 38
        hit_h = 34
        center_y = self.CONTROL_CENTER_Y

        # The close glyph's visible right inset matches its visible top inset.
        close_center_x = self.width() - center_y
        factor = self._spacing_factor()
        max_center_x = close_center_x - (self.DEFAULT_GAP_MAX_TO_CLOSE * factor)
        min_center_x = max_center_x - (self.DEFAULT_GAP_MIN_TO_MAX * factor)
        top = round(center_y - hit_h / 2)

        # Preserve the known-good OSBar 10 internal geometry exactly, then
        # translate the completed three-button group as a single unit.
        dx = self.OS_GROUP_OFFSET_X
        dy = self.OS_GROUP_OFFSET_Y
        self.min_btn.setGeometry(round(min_center_x - hit_w / 2 + dx), top + dy, hit_w, hit_h)
        self.max_btn.setGeometry(round(max_center_x - hit_w / 2 + dx), top + dy, hit_w, hit_h)
        self.close_btn.setGeometry(round(close_center_x - hit_w / 2 + dx), top + dy, hit_w, hit_h)

        # Fixed artwork sizes. Window resizing must not resize OS glyphs.
        self.min_btn.set_glyph_size(QSize(22, 12))
        self.max_btn.set_glyph_size(QSize(22, 22))
        self.close_btn.set_glyph_size(QSize(22, 22))

        self.min_btn.set_glyph_offset(QPointF(0.0, 1.0))
        self.max_btn.set_glyph_offset(QPointF(0.0, 0.0))
        self.close_btn.set_glyph_offset(QPointF(0.0, 0.0))

        self.min_btn.raise_()
        self.max_btn.raise_()
        self.close_btn.raise_()

    def _sync_maximize_asset(self) -> None:
        if self.isMaximized() or self.isFullScreen():
            self.max_btn.set_icon_assets("window_restore.png", "window_restore_hover.png")
        else:
            self.max_btn.set_icon_assets("window_maximize.png", "window_maximize_hover.png")

    def _apply_native_corner_preference(self) -> None:
        """Suppress every native Windows non-client edge around Echo.

        Echo draws its own restored-mode rounded silhouette from the PNG alpha
        channel. Windows must not add a border, shadow, or rounded non-client
        frame outside that client content. Maximized/fullscreen remains square.
        """
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi

            # 1) Disable DWM non-client rendering so no native frame/shadow is
            #    painted around this custom frameless window.
            nc_policy = ctypes.c_int(self._DWMNCRP_DISABLED)
            result = dwm.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(self._DWMWA_NCRENDERING_POLICY),
                ctypes.byref(nc_policy),
                ctypes.sizeof(nc_policy),
            )
            if result != 0:
                LOG.debug("DWM non-client policy returned %s", result)

            # 2) Disable native rounding in every state. Echo's restored corner
            #    shape comes only from the painted background_square.png asset.
            corner_pref = ctypes.c_int(self._DWMWCP_DONOTROUND)
            result = dwm.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(self._DWMWA_WINDOW_CORNER_PREFERENCE),
                ctypes.byref(corner_pref),
                ctypes.sizeof(corner_pref),
            )
            if result != 0:
                LOG.debug("DWM corner preference returned %s", result)

            # 3) Explicitly remove the Windows 11 border color. Frameless
            #    windows can otherwise retain a faint one-pixel perimeter even
            #    when NoDropShadowWindowHint is set.
            border_color = ctypes.c_uint(self._DWMWA_COLOR_NONE)
            result = dwm.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(self._DWMWA_BORDER_COLOR),
                ctypes.byref(border_color),
                ctypes.sizeof(border_color),
            )
            if result != 0:
                LOG.debug("DWM border color returned %s", result)
        except Exception:
            LOG.exception("Could not suppress native window frame effects")

    def _paint_background(self, painter: QPainter) -> None:
        target = QRectF(0, 0, self.width(), self.height())
        source = QRectF(0, 0, self._background_square.width(), self._background_square.height())
        painter.drawPixmap(target, self._background_square, source)

    def _landing_radius(self) -> float:
        return max(1.0, self.width() * self.LANDING_RADIUS_RATIO)

    @staticmethod
    def _rounded_workspace_path(rect: QRectF, radius: float) -> QPainterPath:
        # Deliberately construct the approved silhouette instead of delegating
        # Landing to QPainterPath.addRoundedRect(). This keeps the workspace
        # shape explicit and independently auditable.
        r = max(0.0, min(float(radius), rect.width() / 2.0, rect.height() / 2.0))
        k = 0.5522847498307936
        path = QPainterPath(QPointF(rect.left() + r, rect.top()))
        path.lineTo(rect.right() - r, rect.top())
        path.cubicTo(QPointF(rect.right() - r + r * k, rect.top()),
                     QPointF(rect.right(), rect.top() + r - r * k),
                     QPointF(rect.right(), rect.top() + r))
        path.lineTo(rect.right(), rect.bottom() - r)
        path.cubicTo(QPointF(rect.right(), rect.bottom() - r + r * k),
                     QPointF(rect.right() - r + r * k, rect.bottom()),
                     QPointF(rect.right() - r, rect.bottom()))
        path.lineTo(rect.left() + r, rect.bottom())
        path.cubicTo(QPointF(rect.left() + r - r * k, rect.bottom()),
                     QPointF(rect.left(), rect.bottom() - r + r * k),
                     QPointF(rect.left(), rect.bottom() - r))
        path.lineTo(rect.left(), rect.top() + r)
        path.cubicTo(QPointF(rect.left(), rect.top() + r - r * k),
                     QPointF(rect.left() + r - r * k, rect.top()),
                     QPointF(rect.left() + r, rect.top()))
        path.closeSubpath()
        return path

    @staticmethod
    def _lerp_rect(start: QRectF, end: QRectF, t: float) -> QRectF:
        return QRectF(
            start.x() + ((end.x() - start.x()) * t),
            start.y() + ((end.y() - start.y()) * t),
            start.width() + ((end.width() - start.width()) * t),
            start.height() + ((end.height() - start.height()) * t),
        )

    def _active_function_rect(self) -> QRectF:
        return self._lerp_rect(self._function_bar_rect(), self._landing_rect(), self._landing_progress)

    def _set_landing_progress(self, value) -> None:
        self._landing_progress = max(0.0, min(1.0, float(value)))
        self._mic_opacity.setOpacity(max(0.0, 1.0 - self._landing_progress))
        self._mic_button.setVisible(self._landing_progress < 0.995)
        self.update()

    def _animate_landing_to(self, target: float) -> None:
        self._landing_anim.stop()
        self._landing_anim.setStartValue(self._landing_progress)
        self._landing_anim.setEndValue(target)
        self._landing_anim.start()

    def _close_landing(self) -> None:
        if not self._landing_open and self._landing_progress <= 0.001:
            return
        LOG.info("Landing: retract workspace to function bar")
        self._landing_open = False
        self._mic_button.setVisible(True)
        self._animate_landing_to(0.0)
















    def _paint_function_bar(self, painter: QPainter) -> None:
        rect = self._active_function_rect()
        landing_radius = self._landing_radius()
        radius = self.FUNCTION_BAR_RADIUS + ((landing_radius - self.FUNCTION_BAR_RADIUS) * self._landing_progress)

        # Landing 4: the function bar really becomes the recessed shell surface.
        # Fade the original raised/function material away during expansion instead
        # of leaving it underneath the final workspace as a giant card.
        home_alpha = max(0.0, 1.0 - self._landing_progress)
        if home_alpha > 0.001:
            painter.save()
            painter.setOpacity(home_alpha)
            self._function_surface.paint(painter, rect, radius)
            painter.restore()

        if self._landing_progress > 0.0:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            workspace_path = self._rounded_workspace_path(rect, radius)
            painter.setClipPath(workspace_path)

            # Use the approved concept itself as the source
            # for the blank workspace face. This is not a regenerated texture
            # or an interpreted gradient. It is a crop of the user-approved
            # reference, scaled only to the active workspace rectangle.
            painter.setOpacity(self._landing_progress)
            source = QRectF(
                0.0, 0.0,
                float(self._landing_workspace_reference.width()),
                float(self._landing_workspace_reference.height()),
            )
            painter.drawPixmap(rect, self._landing_workspace_reference, source)
            painter.restore()

        # The approved Ubar pressed state remains Home-only. Landing expansion has
        # its own recessed physical state and must not stack the button press bevel.
        if self._function_pressed and self._landing_progress <= 0.001:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            path = QPainterPath()
            path.addRoundedRect(rect, radius, radius)
            painter.setClipPath(path)
            painter.fillPath(path, QColor(0, 0, 0, 18))

            inner = rect.adjusted(2.0, 2.0, -2.0, -2.0)
            inner_radius = max(0.0, radius - 2.0)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(4, 7, 7, 150), 1.6))
            painter.drawRoundedRect(inner, inner_radius, inner_radius)

            inner2 = rect.adjusted(4.0, 4.0, -4.0, -4.0)
            inner_radius2 = max(0.0, radius - 4.0)
            painter.setPen(QPen(QColor(118, 126, 124, 36), 1.0))
            painter.drawRoundedRect(inner2, inner_radius2, inner_radius2)
            painter.restore()

    def _mic_center(self) -> QPointF:
        rect = self._function_bar_rect()
        return QPointF(rect.center().x(), rect.top() + self.MIC_CENTER_OFFSET_Y)

    def _position_mic_button(self) -> None:
        center = self._mic_center()
        half = self.MIC_BUTTON_SIZE / 2.0
        self._mic_button.move(round(center.x() - half), round(center.y() - half))
        self._mic_button.raise_()

    def _paint_mic_waves(self, painter: QPainter) -> None:
        if self._landing_progress >= 0.999:
            return
        center = self._mic_center()
        panel = self._function_bar_rect()
        painter.save()
        painter.setOpacity(max(0.0, 1.0 - self._landing_progress))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Ubar 8: the wave field belongs to the function-bar surface. Clip it to
        # the panel's rounded silhouette so any ring portion that reaches beyond
        # the function bar disappears cleanly instead of painting over the shell.
        clip = QPainterPath()
        clip.addRoundedRect(panel, self.FUNCTION_BAR_RADIUS, self.FUNCTION_BAR_RADIUS)
        painter.setClipPath(clip, Qt.ClipOperation.IntersectClip)

        # Ubar 10: the panel sinks around the wave field when pressed, while the
        # rings remain mostly rigid. Keep their normal geometry and definition;
        # add only a restrained embossed relief cue against the depressed face.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._function_pressed:
            for diameter, alpha in zip(self.MIC_RING_DIAMETERS, self.MIC_RING_ALPHAS):
                half = diameter / 2.0
                ring = QRectF(center.x() - half, center.y() - half, diameter, diameter)
                # Ubar 10: embossed ridge. The panel sinks, but the ring line itself
                # stays proud of the surface. A tight lower/right shadow plus an
                # upper/left highlight gives relief without changing ring geometry.
                # Ubar 11: true three-layer micro-relief. Keep the original ring
                # as the ridge, with a close highlight above/left and shadow
                # below/right. This makes the depressed panel read as sinking
                # around a mostly rigid embossed line.
                shadow = ring.translated(1.10, 1.10)
                painter.setPen(QPen(QColor(0, 0, 0, max(12, int(alpha * 0.85))), 1.15))
                painter.drawEllipse(shadow)
                highlight = ring.translated(-0.95, -0.95)
                painter.setPen(QPen(QColor(224, 229, 226, max(10, int(alpha * 0.72))), 1.0))
                painter.drawEllipse(highlight)

        # Localized, low-contrast rings. Definition falls away rapidly after the
        # inner field so the waves remain embedded in the glass rather than
        # becoming a second dominant composition.
        for diameter, alpha in zip(self.MIC_RING_DIAMETERS, self.MIC_RING_ALPHAS):
            half = diameter / 2.0
            ring = QRectF(center.x() - half, center.y() - half, diameter, diameter)
            pen = QPen(QColor(132, 158, 152, alpha), 0.85)
            painter.setPen(pen)
            painter.drawEllipse(ring)

        # A second feather-light pass broadens each line optically without making
        # it sharp. This keeps the wave field soft against the glass panel.
        for diameter, alpha in zip(self.MIC_RING_DIAMETERS, self.MIC_RING_ALPHAS):
            half = (diameter + 2.0) / 2.0
            ring = QRectF(center.x() - half, center.y() - half, diameter + 2.0, diameter + 2.0)
            painter.setPen(QPen(QColor(132, 158, 152, max(2, alpha // 5)), 1.15))
            painter.drawEllipse(ring)
        painter.restore()

    def _paint_ubar_prompt(self, painter: QPainter) -> None:
        if self._landing_progress >= 0.999:
            return
        panel = self._function_bar_rect()

        painter.save()
        painter.setOpacity(max(0.0, 1.0 - self._landing_progress))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Ubar 10: the prompt remains mostly rigid while the panel sinks around it.
        # Do not dim or translate the live text; use only a faint relief shadow
        # while held so the pressed response stays subtle.

        # Ubar 4: text only. Both lines use the same Segoe UI / normal-weight
        # identity language as TRANSCRIBER. No bold/medium treatment is introduced.
        primary_font = QFont("Segoe UI")
        primary_font.setPixelSize(11)
        primary_font.setWeight(QFont.Weight.Normal)
        primary_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.45)
        painter.setFont(primary_font)
        painter.setPen(self.UBAR_PRIMARY_COLOR)
        primary_metrics = QFontMetricsF(primary_font)
        primary_w = primary_metrics.horizontalAdvance(self.UBAR_PRIMARY_TEXT)
        primary_pos = QPointF(panel.center().x() - primary_w / 2.0,
                              panel.bottom() - self.UBAR_PRIMARY_BASELINE_FROM_BOTTOM)
        if self._function_pressed:
            # Ubar 14: retain the approved Ubar 13 relief depth, but tighten
            # both relief layers vertically so the live glyph edges remain as
            # clean as the normal state instead of reading as doubled text.
            painter.setPen(QColor(255, 255, 255, 72))
            painter.drawText(primary_pos + QPointF(0.0, -0.72), self.UBAR_PRIMARY_TEXT)
            painter.setPen(QColor(0, 0, 0, 86))
            painter.drawText(primary_pos + QPointF(0.0, 0.78), self.UBAR_PRIMARY_TEXT)
            painter.setPen(self.UBAR_PRIMARY_COLOR)
        painter.drawText(primary_pos, self.UBAR_PRIMARY_TEXT)

        # The OS-bar TRANSCRIBER lockup is displayed at its native 180 x 31 px
        # scale; a 9 px Segoe UI normal face reproduces its text height in live type.
        secondary_font = QFont("Segoe UI")
        secondary_font.setPixelSize(9)
        secondary_font.setWeight(QFont.Weight.Normal)
        secondary_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        painter.setFont(secondary_font)
        painter.setPen(self.UBAR_SECONDARY_COLOR)
        secondary_metrics = QFontMetricsF(secondary_font)
        secondary_w = secondary_metrics.horizontalAdvance(self.UBAR_SECONDARY_TEXT)
        secondary_pos = QPointF(panel.center().x() - secondary_w / 2.0,
                                panel.bottom() - self.UBAR_SECONDARY_BASELINE_FROM_BOTTOM)
        if self._function_pressed:
            painter.setPen(QColor(255, 255, 255, 58))
            painter.drawText(secondary_pos + QPointF(0.0, -0.62), self.UBAR_SECONDARY_TEXT)
            painter.setPen(QColor(0, 0, 0, 70))
            painter.drawText(secondary_pos + QPointF(0.0, 0.68), self.UBAR_SECONDARY_TEXT)
            painter.setPen(self.UBAR_SECONDARY_COLOR)
        painter.drawText(secondary_pos, self.UBAR_SECONDARY_TEXT)
        painter.restore()

    @staticmethod
    def _tracked_text_width(metrics: QFontMetricsF, text: str, tracking: float) -> float:
        if not text:
            return 0.0
        return sum(metrics.horizontalAdvance(ch) for ch in text) + tracking * (len(text) - 1)

    @classmethod
    def _draw_tracked_text(
        cls, painter: QPainter, text: str, x: float, baseline_y: float,
        font: QFont, color: QColor, tracking: float,
    ) -> float:
        painter.save()
        painter.setFont(font)
        painter.setPen(color)
        metrics = QFontMetricsF(font)
        cursor = x
        for index, ch in enumerate(text):
            painter.drawText(QPointF(cursor, baseline_y), ch)
            cursor += metrics.horizontalAdvance(ch)
            if index + 1 < len(text):
                cursor += tracking
        painter.restore()
        return cursor

    def _brand_scale_factor(self) -> float:
        """Keep the current lockup size at the approved smaller window size.

        The user approved the present 180 x 31 rendering when the restored
        window is manually resized down to a smaller footprint. That size is
        therefore the baseline. As the window grows beyond that baseline, the
        lockup scales up gently so it retains proportion at the default size
        and in maximized/full-screen states.
        """
        if self.width() <= self.BRAND_BASELINE_WINDOW_W:
            return 1.0
        span = max(1, self.BASE_W - self.BRAND_BASELINE_WINDOW_W)
        progress = min(1.0, (self.width() - self.BRAND_BASELINE_WINDOW_W) / span)
        eased = math.pow(progress, 0.88)
        return 1.0 + ((self.BRAND_MAX_SCALE - 1.0) * eased)

    def _brand_target_rect(self) -> QRectF:
        scale = self._brand_scale_factor()
        width = round(self.BRAND_DISPLAY_W * scale)
        height = round(self.BRAND_DISPLAY_H * scale)
        return QRectF(self.BRAND_LEFT_INSET, self.BRAND_TOP_INSET, width, height)

    @staticmethod
    def _round_physical_pixel(value: float) -> int:
        return int(math.floor(value + 0.5))






    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 0))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        if self.isMaximized() or self.isFullScreen():
            self._paint_background(painter)
            self._paint_function_bar(painter)
            self._paint_landing_layer(painter)
            self._paint_mic_waves(painter)
            self._paint_ubar_prompt(painter)
            painter.save()
            painter.setOpacity(max(0.0, 1.0 - self._landing_progress))
            self._paint_session_bar(painter)
            self._paint_empty_session_slots(painter)
            self._paint_session_header(painter)
            painter.restore()
            self._paint_center_identity(painter)
            self._paint_brand_top_left(painter)
            return

        # Ghostblood-style fix: keep the artwork rectangular and generate the
        # rounded silhouette vectorially at the final window size. This avoids
        # re-scaling a pre-rounded alpha raster, which caused clipping/fringing
        # to reappear around the restored-mode corners.
        path = QPainterPath()
        inset = 0.5
        path.addRoundedRect(
            QRectF(inset, inset, self.width() - (2 * inset), self.height() - (2 * inset)),
            self.RESTORED_CORNER_RADIUS,
            self.RESTORED_CORNER_RADIUS,
        )
        painter.setClipPath(path, Qt.ClipOperation.ReplaceClip)
        self._paint_background(painter)
        self._paint_function_bar(painter)
        self._paint_landing_layer(painter)
        self._paint_mic_waves(painter)
        self._paint_ubar_prompt(painter)
        painter.save()
        painter.setOpacity(max(0.0, 1.0 - self._landing_progress))
        self._paint_session_bar(painter)
        self._paint_empty_session_slots(painter)
        self._paint_session_header(painter)
        painter.restore()
        self._paint_center_identity(painter)
        self._paint_brand_top_left(painter)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_native_corner_preference()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "min_btn"):
            self._position_window_controls()
        if hasattr(self, "_mic_button"):
            self._position_mic_button()
        self.update()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if hasattr(self, "min_btn"):
            self._position_window_controls()
            self._sync_maximize_asset()
            self._apply_native_corner_preference()
            self.update()

    def _resize_edges_at(self, pos: QPointF):
        if self.isMaximized() or self.isFullScreen():
            return Qt.Edge(0)
        m = self.RESIZE_GRAB_MARGIN
        x = pos.x()
        y = pos.y()
        edges = Qt.Edge(0)
        if x <= m:
            edges |= Qt.Edge.LeftEdge
        elif x >= self.width() - m:
            edges |= Qt.Edge.RightEdge
        if y <= m:
            edges |= Qt.Edge.TopEdge
        elif y >= self.height() - m:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _set_resize_cursor(self, edges) -> None:
        if edges in (Qt.Edge.LeftEdge, Qt.Edge.RightEdge):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges in (Qt.Edge.TopEdge, Qt.Edge.BottomEdge):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        elif edges in (
            Qt.Edge.TopEdge | Qt.Edge.LeftEdge,
            Qt.Edge.BottomEdge | Qt.Edge.RightEdge,
        ):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edges in (
            Qt.Edge.TopEdge | Qt.Edge.RightEdge,
            Qt.Edge.BottomEdge | Qt.Edge.LeftEdge,
        ):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def _aspect_resize_geometry(self, delta: QPointF) -> QRect:
        assert self._resize_start_geometry is not None
        g = self._resize_start_geometry
        edges = self._manual_resize_edges
        dx = round(delta.x())
        dy = round(delta.y())

        start_w = g.width()
        start_h = g.height()

        horizontal = bool(edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge))
        vertical = bool(edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge))

        if edges & Qt.Edge.LeftEdge:
            candidate_w = start_w - dx
        elif edges & Qt.Edge.RightEdge:
            candidate_w = start_w + dx
        else:
            candidate_w = start_w

        if edges & Qt.Edge.TopEdge:
            candidate_h = start_h - dy
        elif edges & Qt.Edge.BottomEdge:
            candidate_h = start_h + dy
        else:
            candidate_h = start_h

        # When a corner is dragged, the axis with the larger relative movement
        # drives the resize. Side drags naturally use their own axis.
        if horizontal and vertical:
            rel_w = abs(candidate_w - start_w) / max(1, start_w)
            rel_h = abs(candidate_h - start_h) / max(1, start_h)
            if rel_h > rel_w:
                new_h = max(self.MIN_H, candidate_h)
                new_w = round(new_h * self.ASPECT)
            else:
                new_w = max(self.MIN_W, candidate_w)
                new_h = round(new_w / self.ASPECT)
        elif horizontal:
            new_w = max(self.MIN_W, candidate_w)
            new_h = round(new_w / self.ASPECT)
        else:
            new_h = max(self.MIN_H, candidate_h)
            new_w = round(new_h * self.ASPECT)
            if new_w < self.MIN_W:
                new_w = self.MIN_W
                new_h = round(new_w / self.ASPECT)

        # Anchor the opposite edge/corner. This keeps the dragged edge behaving
        # like a real resize handle while preserving the approved aspect ratio.
        if edges & Qt.Edge.LeftEdge:
            x = g.right() - new_w + 1
        else:
            x = g.left()

        if edges & Qt.Edge.TopEdge:
            y = g.bottom() - new_h + 1
        else:
            y = g.top()

        return QRect(x, y, new_w, new_h)

    def _point_in_function_bar(self, point: QPointF) -> bool:
        return self._function_bar_rect().contains(point)

    def _transcription_controls_locked(self) -> bool:
        return bool(self._transcribe_worker and self._transcribe_worker.isRunning())



    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if (
            event.button() == Qt.MouseButton.LeftButton
            and not self._landing_open
            and self._point_in_function_bar(event.position())
        ):
            self._function_pressed = True
            self._function_press_armed = True
            self.update(self._function_bar_rect().toAlignedRect())
            event.accept()
            return

        # The expanded landing is an application surface, never a window-drag target.
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._landing_open
            and self._landing_progress >= 0.999
            and self._landing_rect().contains(event.position())
        ):
            self._drag_global = None
            self._drag_window = None
            event.accept()
            return

        if event.button() == Qt.MouseButton.LeftButton and not (
            self.isMaximized() or self.isFullScreen()
        ):
            edges = self._resize_edges_at(event.position())
            if edges:
                # Echo's own aspect-locked resize, not the native free-form loop,
                # which let the background distort.
                self._manual_resize_edges = edges
                self._resize_start_global = event.globalPosition()
                self._resize_start_geometry = self.geometry()
                event.accept()
                return

            # Every non-interactive part of the surface drags the window; child
            # controls (Mic, OS buttons) get their own events, and edges still resize.
            self._drag_global = event.globalPosition()
            self._drag_window = self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._function_press_armed:
            pressed_now = self._point_in_function_bar(event.position())
            if pressed_now != self._function_pressed:
                self._function_pressed = pressed_now
                self.update(self._function_bar_rect().toAlignedRect())
            event.accept()
            return

        if (
            self._manual_resize_edges
            and self._resize_start_global is not None
            and self._resize_start_geometry is not None
        ):
            delta = event.globalPosition() - self._resize_start_global
            self.setGeometry(self._aspect_resize_geometry(delta))
            event.accept()
            return

        if self._drag_global is not None and self._drag_window is not None:
            delta = event.globalPosition() - self._drag_global
            self.move(self._drag_window + QPoint(round(delta.x()), round(delta.y())))
            event.accept()
            return

        self._set_resize_cursor(self._resize_edges_at(event.position()))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._landing_open:
            # A landing interaction must never leave a stale window-drag latch behind.
            self._drag_global = None
            self._drag_window = None
            if self._landing_progress >= 0.999 and self._landing_rect().contains(event.position()):
                event.accept()
                return

        if event.button() == Qt.MouseButton.LeftButton and self._function_press_armed:
            activate = self._point_in_function_bar(event.position())
            self._function_pressed = False
            self._function_press_armed = False
            self.update(self._function_bar_rect().toAlignedRect())
            event.accept()
            if activate:
                self._open_transcription_landing()
            return

        self._drag_global = None
        self._drag_window = None
        self._manual_resize_edges = Qt.Edge(0)
        self._resize_start_global = None
        self._resize_start_geometry = None
        self._set_resize_cursor(self._resize_edges_at(event.position()))
        super().mouseReleaseEvent(event)

    def _reset_default_geometry(self) -> None:
        LOG.info("Alt+Backspace: reset restored geometry to default")
        if self.isFullScreen() or self.isMaximized():
            self.showNormal()
        self.setGeometry(self._default_geometry())
        self._sync_maximize_asset()
        self._position_window_controls()
        self._apply_native_corner_preference()
        self.update()

    def _minimize_window(self) -> None:
        LOG.info("Window minimize")
        self.showMinimized()

    def _toggle_maximize(self) -> None:
        if self.isMaximized() or self.isFullScreen():
            LOG.info("Window restore")
            self.showNormal()
        else:
            LOG.info("Window maximize")
            self.showMaximized()
        self._sync_maximize_asset()
        self._position_window_controls()
        self._apply_native_corner_preference()
        self.update()

    def _close_window(self) -> None:
        LOG.info("Window close")
        self.close()
