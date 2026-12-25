from __future__ import annotations

import ctypes
import hashlib
import logging
import math
import os
import sys
from pathlib import Path
import time

from PyQt6.QtCore import (QEvent, QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt,
                          QVariantAnimation, QThread, QTimer, pyqtSignal)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QIcon,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QLinearGradient,
    QConicalGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QAbstractButton, QApplication, QFileDialog, QGraphicsOpacityEffect, QMenu, QWidget

from .assets import asset
from .shortcuts import FunctionIds, ShortcutIds, build_default_registry
from .model_catalog import InstalledWhisperModel, discover_installed_whisper_models

LOG = logging.getLogger("echo.gui")
RENDER_LOG = logging.getLogger("echo.render")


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
            # Imported before the main try block so a missing package reaches
            # the failure handler instead of leaving CancelledError unbound.
            from .whisper_engine import CancelledError, TranscriptionEngine
        except Exception as exc:
            LOG.exception("CHECKPOINT ENGINE_IMPORT_FAILED source=%s", self.media_path)
            self.failed.emit(f"The transcription engine could not start: {exc}")
            return
        try:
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



class EchoWindow(QWidget):
    """Echo Transcriber v0.0.1 Alpha: locked shell + blank glass panel studies."""

    BASE_W = 1604
    BASE_H = 913
    ASPECT = BASE_W / BASE_H

    INITIAL_W = 1093
    INITIAL_H = 622
    MIN_W = 640
    MIN_H = round(MIN_W / ASPECT)

    TITLE_ZONE_H = 74
    RESIZE_GRAB_MARGIN = 8
    RESTORED_CORNER_RADIUS = 34

    BRAND_LEFT_INSET = 20
    BRAND_TOP_INSET = 18
    BRAND_DISPLAY_W = 180
    BRAND_DISPLAY_H = 31
    BRAND_BASELINE_WINDOW_W = 690
    BRAND_MAX_SCALE = 1.18

    # Function surface geometry inherited unchanged from the approved FBar baseline.
    FUNCTION_BAR_W = 360
    FUNCTION_BAR_H = 240
    FUNCTION_BAR_TOP = 156
    FUNCTION_BAR_RADIUS = 13.0

    # Mic 3: precision pass against the approved concept. The primary control is
    # slightly larger, the assembly sits higher, and the acoustic field is more
    # localized with faster visual falloff. Live animation comes later.
    MIC_BUTTON_SIZE = 104
    MIC_CENTER_OFFSET_Y = 84.0
    MIC_RING_DIAMETERS = (124.0, 158.0, 198.0, 242.0)
    MIC_RING_ALPHAS = (45, 29, 17, 8)

    # Ubar 4: text-only integrated upload cue. The decorative ellipse is intentionally
    # removed. Typography and tones reuse the approved Echo identity language.
    UBAR_PRIMARY_TEXT = "DRAG & DROP MEDIA HERE"
    UBAR_SECONDARY_TEXT = "OR CLICK FOR MORE OPTIONS"
    UBAR_PRIMARY_BASELINE_FROM_BOTTOM = 35.0
    UBAR_SECONDARY_BASELINE_FROM_BOTTOM = 16.0
    UBAR_PRIMARY_COLOR = QColor(240, 242, 240, 238)  # exact center ECHO tone
    UBAR_SECONDARY_COLOR = QColor(245, 245, 245, 120)  # exact TRANSCRIBER tone

    # FBF 6: upload/drop surface only. Geometry remains locked from FBF 1.
    # The upload bar follows the exact RGB gradient of the function-panel region beneath
    # it, using the function panel itself as the gradient coordinate space, but forces
    # that local fill fully opaque. This preserves the surrounding material/color ramp
    # while removing transparency from this section alone. The dashed perimeter remains
    # the approved OS-icon tone at 15% opacity.
    UPLOAD_BAR_INSET = 20.0
    UPLOAD_BAR_H = 62.0
    UPLOAD_BAR_RADIUS = 9.0
    UPLOAD_BAR_BORDER_COLOR = (168, 176, 174, 31)
    UPLOAD_BAR_BORDER_W = 0.65
    UPLOAD_BAR_DASH = (4.0, 4.0)

    # Sbar 2: Recent Sessions keeps the full three-row footprint even when
    # empty. Empty rows now use the approved concept row language: separators,
    # circular pause placeholders, and ellipses at future session-text fields.
    SESSION_BAR_W = 360
    SESSION_BAR_TOP = 407
    SESSION_BAR_ZERO_H = 142
    SESSION_BAR_THREE_ROW_H = 142
    SESSION_BAR_RADIUS = 13.0
    SESSION_SLOT_LEFT_RIGHT_INSET = 16.0
    SESSION_SLOT_TOP = 31.0
    SESSION_SLOT_BOTTOM = 8.0
    SESSION_ROW_DIVIDER_COLOR = (168, 176, 174, 34)
    SESSION_ROW_DIVIDER_W = 0.55
    SESSION_EMPTY_ICON_COLOR = QColor(177, 182, 179, 145)
    SESSION_EMPTY_TEXT_COLOR = QColor(177, 182, 179, 105)
    SESSION_EMPTY_ACTION_COLOR = QColor(177, 182, 179, 105)

    # CText 2 aligns the center identity to the approved concept at the default
    # 1093 x 622 window. The function/session surfaces remain untouched.
    CENTER_TITLE_BASELINE_Y = 92.0
    CENTER_SUBTITLE_BASELINE_Y = 115.0
    CENTER_DIVIDER_Y = 135.0
    CENTER_DIVIDER_W = 27.0
    CENTER_DIVIDER_THICKNESS = 1.0
    SESSION_HEADER_LEFT_INSET = 16.0
    SESSION_HEADER_BASELINE_OFFSET = 21.0
    SESSION_VIEW_ALL_RIGHT_INSET = 16.0
    SESSION_VIEW_ALL_TRACKING = 0.8
    SESSION_VIEW_ALL_ENABLED = QColor(184, 158, 103, 225)

    # Tpage 1 rebuild: the approved reference is the specification. The
    # workspace begins at the locked function-bar top. The remaining three
    # sides use one shared shell margin, and the corner arc is measured from
    # the supplied 1672 x 941 reference rather than guessed per iteration.
    LANDING_REFERENCE_W = 1672.0
    LANDING_REFERENCE_H = 941.0
    LANDING_REFERENCE_LEFT = 36.0
    LANDING_REFERENCE_TOP = 214.0
    LANDING_REFERENCE_RIGHT = 1636.0
    LANDING_REFERENCE_BOTTOM = 901.0
    LANDING_REFERENCE_RADIUS = 45.0
    LANDING_SHELL_MARGIN_RATIO = 36.0 / 1672.0
    LANDING_RADIUS_RATIO = 45.0 / 1672.0
    LANDING_ANIMATION_MS = 260

    # FBF 8: intrinsic function-bar material. RGB changes continuously from top to
    # bottom, but transparency does not begin until the midpoint. From there the
    # alpha reduction is deliberately subtle so the lower half only gently reveals
    # the background instead of deriving its appearance from it.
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

    # Session material sampled from clean regions of the approved session panel.
    # It uses the same GlassPanelSurface renderer as the function bar, with the
    # lower, denser profile visible at the session panel's position in concept.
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

    # These values reproduce the OS bar the user approved at default size.
    # Glyph size and top/right inset stay fixed while the window is resized.
    CONTROL_CENTER_Y = 24.5
    DEFAULT_GAP_MIN_TO_MAX = 28.5
    DEFAULT_GAP_MAX_TO_CLOSE = 28.0
    OS_GROUP_OFFSET_X = -6
    OS_GROUP_OFFSET_Y = 6
    ESC_DOUBLE_TAP_SECONDS = 0.35

    # Windows 11 DWM corner preference constants.
    _DWMWA_NCRENDERING_POLICY = 2
    _DWMNCRP_DISABLED = 1
    _DWMWA_WINDOW_CORNER_PREFERENCE = 33
    _DWMWCP_DONOTROUND = 1
    _DWMWA_BORDER_COLOR = 34
    _DWMWA_COLOR_NONE = 0xFFFFFFFE

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Echo Transcriber")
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
        self._landing_section_background = QPixmap(asset("landing_section_background.png"))
        if self._landing_section_background.isNull():
            raise RuntimeError("Landing-section background asset could not be loaded")
        self._landing_workspace_reference = QPixmap(asset("landing_workspace_reference.png"))
        if self._landing_workspace_reference.isNull():
            raise RuntimeError("Could not load approved Landing workspace reference asset")
        if self._background_square.isNull():
            raise RuntimeError("Approved background asset could not be loaded")

        self._brand_top_left = QPixmap(asset("brand_top_left.png"))
        if self._brand_top_left.isNull():
            raise RuntimeError("Brand top-left asset could not be loaded")

        self._brand_master = QPixmap(asset("brand_top_left_master.png"))
        if self._brand_master.isNull():
            raise RuntimeError("Brand high-resolution master could not be loaded")
        self._brand_native_cache: dict[tuple[int, int, float], QPixmap] = {}

        # Tpage 6: tabs-only calibration. Concept-derived glyphs are transparent fixed
        # assets; the locked landing bar itself remains untouched.
        self._tpage_icons = {
            "transcription": QPixmap(asset("tpage_icon_transcription.png")),
            "live": QPixmap(asset("tpage_icon_live.png")),
            "history": QPixmap(asset("tpage_icon_history.png")),
            "preferences": QPixmap(asset("tpage_icon_preferences.png")),
            "return": QPixmap(asset("tpage_icon_return.png")),
        }
        if any(pm.isNull() for pm in self._tpage_icons.values()):
            raise RuntimeError("Could not load Tpage concept-derived navigation assets")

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
        self._tpage_save_dir: str = ""
        # tSet 1: first functional transcription controls/state.
        self._transcribe_worker: TranscriptionWorker | None = None
        self._transcribe_percent = 0.0
        self._transcribe_elapsed = 0.0
        self._transcribe_processed = 0.0
        self._transcribe_status = "Ready"
        self._transcript_segments: list[tuple[float, float, str]] = []
        self._transcribe_formats = {"TXT": False, "SRT": False, "VTT": False}
        self._transcribe_language: str | None = None
        self._transcribe_model: str | None = None
        self._transcribe_model_key: str | None = None
        # Tabs 4: tactile press state. Geometry never moves; only the pressed tab
        # surface receives a short recessed/material response while held.
        self._tab_pressed_key: str | None = None
        self._tab_press_origin_key: str | None = None
        self._tab_press_armed = False

        # Landing 1 transition state. 0.0 is Home; 1.0 is the blank landing workspace.
        self._landing_progress = 0.0
        self._landing_open = False
        # Tpage 1 page routing. Transcription is the only implemented landing
        # destination in this phase. The other function tabs intentionally
        # resolve to the approved blank landing template.
        self._landing_page = "transcription"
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
        self._last_escape_press = 0.0
        self._current_process_cancel_handler = None
        self._wire_shortcut_functions()

        # Diagnostic-only state. This build intentionally preserves the OSBar
        # 18 visual path exactly and records what Qt/Windows actually does with
        # that path on the user's machine.
        self._render_diag_counter = 0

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
            FunctionIds.FORCE_EXIT_APP: self._force_exit_app,
            FunctionIds.CANCEL_CURRENT_PROCESS: self._cancel_current_process,
            FunctionIds.RESET_WINDOW: self._reset_default_geometry,
            FunctionIds.OS_SELECT_PREVIOUS: lambda: self._move_os_selection(-1),
            FunctionIds.OS_SELECT_NEXT: lambda: self._move_os_selection(1),
            FunctionIds.OS_EXECUTE_SELECTED: self._execute_selected_os_control,
        }
        for designation, handler in handlers.items():
            self._shortcut_registry.set_function_handler(designation, handler)

    def set_current_process_cancel_handler(self, handler) -> None:
        """Future process-owning features can register one current cancel hook."""
        self._current_process_cancel_handler = handler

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

    def _cancel_current_process(self) -> None:
        LOG.info("Shortcut: cancel current process and return home")
        handler = self._current_process_cancel_handler
        self._current_process_cancel_handler = None
        if handler is not None:
            try:
                handler()
            except Exception:
                LOG.exception("Current process cancel handler failed")
        self._return_home()

    def _force_exit_app(self) -> None:
        LOG.critical("Shortcut: rapid double-Esc force exit")
        root = logging.getLogger()
        for handler in root.handlers:
            try:
                handler.flush()
            except Exception:
                pass
        os._exit(0)

    def _handle_escape_press(self, alt_active: bool) -> None:
        now = time.monotonic()
        if (now - self._last_escape_press) <= self.ESC_DOUBLE_TAP_SECONDS:
            self._last_escape_press = 0.0
            self._shortcut_registry.invoke_shortcut(ShortcutIds.ESC_DOUBLE)
            return
        self._last_escape_press = now
        self._shortcut_registry.invoke_shortcut(
            ShortcutIds.ALT_ESC if alt_active else ShortcutIds.ESC
        )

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
            #    shape comes only from background.png; maximized uses the square
            #    asset.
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

    def _function_bar_rect(self) -> QRectF:
        # Fixed-size structural surface for this design phase.
        return QRectF(
            (self.width() - self.FUNCTION_BAR_W) / 2.0,
            self.FUNCTION_BAR_TOP,
            self.FUNCTION_BAR_W,
            self.FUNCTION_BAR_H,
        )

    def _landing_rect(self) -> QRectF:
        # Structural rule approved by the user: top is exactly the locked
        # function-bar top; left/right/bottom share the same shell margin.
        margin = self.width() * self.LANDING_SHELL_MARGIN_RATIO
        top = float(self.FUNCTION_BAR_TOP)
        return QRectF(
            margin,
            top,
            max(1.0, self.width() - (2.0 * margin)),
            max(1.0, self.height() - top - margin),
        )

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

    def _open_transcription_landing(self) -> None:
        """Open the landing workspace with Transcription as the authoritative entry page."""
        if self._landing_page != "transcription":
            self._landing_page = "transcription"
            LOG.info("Landing entry route: page=transcription")
        self._open_landing()

    def _open_live_transcription_landing(self) -> None:
        """Mic entry always opens the Live Transcription tab."""
        if self._landing_page != "live":
            self._landing_page = "live"
            LOG.info("Landing mic entry route: page=live")
        self._open_landing()

    def _open_landing(self) -> None:
        if self._landing_open and self._landing_progress >= 0.999:
            return
        LOG.info("Landing: open workspace")
        LOG.info("Landing page=%s", self._landing_page)
        self._landing_open = True
        self._function_pressed = False
        self._function_press_armed = False
        self._animate_landing_to(1.0)

    def _close_landing(self) -> None:
        if not self._landing_open and self._landing_progress <= 0.001:
            return
        LOG.info("Landing: retract workspace to function bar")
        self._landing_open = False
        self._mic_button.setVisible(True)
        self._animate_landing_to(0.0)

    def _outline_section_rects(self) -> dict[str, QRectF]:
        """Tabs 1 landing geometry, locked from approved Outline 5.

        Tabs, Source/Upload, and Output/Download remain temporary development
        scaffolding. Transcript and Transcribe Options now own their real section
        geometry, so their dashed development separators are no longer painted.
        """
        r = self._landing_rect()
        # One small, equal inset is used against the landing shell. In
        # particular, Transcript's left and bottom clearances are identical.
        edge_pad = 12.0
        gap = 8.0
        tabs_h = 42.0
        info_h = 48.0

        inner = QRectF(r.left() + edge_pad, r.top() + edge_pad,
                       r.width() - (2.0 * edge_pad), r.height() - (2.0 * edge_pad))
        tabs = QRectF(inner.left(), inner.top(), inner.width(), tabs_h)

        info_top = tabs.bottom() + gap
        info = QRectF(inner.left(), info_top, inner.width(), info_h)
        source_w = (info.width() - gap) * 0.5
        source = QRectF(info.left(), info.top(), source_w, info.height())
        output = QRectF(source.right() + gap, info.top(),
                        info.width() - source_w - gap, info.height())

        main_top = info.bottom() + gap
        main_h = max(0.0, inner.bottom() - main_top)
        main = QRectF(inner.left(), main_top, inner.width(), main_h)
        transcript_w = (main.width() - gap) * 0.665
        transcript = QRectF(main.left(), main.top(), transcript_w, main.height())
        options = QRectF(transcript.right() + gap, main.top(),
                         main.width() - transcript_w - gap, main.height())

        # Tabs 1 locks the approved Outline 5 geometry: the same 8 px gap used
        # elsewhere, three equal primary tabs, and a fourth tab exactly one third
        # of a primary tab. Only the two outside top corners follow the shell.
        tab_gap = gap
        tab_content_w = tabs.width() - (3.0 * tab_gap)
        tab_unit = tab_content_w / (3.0 + (1.0 / 3.0))
        tab_1 = QRectF(tabs.left(), tabs.top(), tab_unit, tabs.height())
        tab_2 = QRectF(tab_1.right() + tab_gap, tabs.top(), tab_unit, tabs.height())
        tab_3 = QRectF(tab_2.right() + tab_gap, tabs.top(), tab_unit, tabs.height())
        tab_4 = QRectF(tab_3.right() + tab_gap, tabs.top(),
                       tabs.right() - (tab_3.right() + tab_gap), tabs.height())

        return {
            "tabs": tabs,
            "tab_1": tab_1,
            "tab_2": tab_2,
            "tab_3": tab_3,
            "tab_4": tab_4,
            "source": source,
            "output": output,
            "transcript": transcript,
            "options": options,
        }

    def _transcript_section_path(self) -> QPainterPath:
        """Permanent Transcript section silhouette for Outline 2.

        Its lower-left arc is concentric with the landing shell's lower-left
        arc. Because Transcript is inset by edge_pad on both the left and the
        bottom, subtracting that inset from the landing radius preserves the
        same curve center and therefore visually matches the shell edge.
        """
        rect = self._outline_section_rects()["transcript"]
        landing = self._landing_rect()
        inset = rect.left() - landing.left()
        radius = max(0.0, min(self._landing_radius() - inset,
                              rect.width() / 2.0, rect.height() / 2.0))
        k = 0.5522847498307936

        path = QPainterPath(QPointF(rect.left(), rect.top()))
        path.lineTo(rect.right(), rect.top())
        path.lineTo(rect.right(), rect.bottom())
        path.lineTo(rect.left() + radius, rect.bottom())
        if radius > 0.0:
            path.cubicTo(QPointF(rect.left() + radius - radius * k, rect.bottom()),
                         QPointF(rect.left(), rect.bottom() - radius + radius * k),
                         QPointF(rect.left(), rect.bottom() - radius))
        path.lineTo(rect.left(), rect.top())
        path.closeSubpath()
        return path

    @staticmethod
    def _transcript_clock(seconds: float) -> str:
        total = max(0, int(seconds))
        h, rem = divmod(total, 3600)
        m, sec = divmod(rem, 60)
        return f"{h:02d}:{m:02d}:{sec:02d}"

    def _paint_transcript_section(self, painter: QPainter) -> None:
        """tscript 14: Raised landing sections reveal the secondary background in primary-background coordinates."""
        path = self._transcript_section_path()
        rect = self._outline_section_rects()["transcript"]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # tscript 12: Transcript is one clipped window onto the same two-endpoint
        # vertical gradient used by every active Transcription section.
        # Gaps/padding are never painted by this helper.
        self._paint_transcription_gradient_section(painter, rect, path)
        self._paint_transcription_function_layer(painter, rect, path)

        # Preserve the exact approved tab-depth treatment.
        top_highlight = QColor(202, 209, 204, 58)
        bottom_shadow = QColor(0, 0, 0, 132)
        painter.save()
        painter.setClipPath(path)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(bottom_shadow, 2.0))
        painter.drawLine(QPointF(rect.left()+1.0, rect.bottom()-0.5),
                         QPointF(rect.right()-1.0, rect.bottom()-0.5))
        painter.setPen(QPen(top_highlight, 1.2))
        painter.drawLine(QPointF(rect.left()+8.0, rect.top()+1.0),
                         QPointF(rect.right()-8.0, rect.top()+1.0))
        painter.restore()

        # Same heading treatment as Progress and Settings, with no header bar.
        heading = QFont("Segoe UI", 7, QFont.Weight.Bold)
        heading.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.25)
        painter.setFont(heading)
        white = QColor(242, 244, 243, 245)
        painter.setPen(white)
        painter.drawText(QRectF(rect.left()+12, rect.top()+8, rect.width()-24, 18),
                         Qt.AlignmentFlag.AlignVCenter, "TRANSCRIPT")

        # Repeating segment-row area. There is one row design; data determines
        # how many instances are drawn. During transcription, newest rows stay visible.
        content = QRectF(rect.left()+12, rect.top()+34, rect.width()-24, rect.height()-46)
        painter.save()
        painter.setClipRect(content)
        row_h = 52.0
        visible_count = max(1, int(content.height() // row_h))
        segments = self._transcript_segments[-visible_count:]
        first_number = max(1, len(self._transcript_segments) - len(segments) + 1)
        divider = QColor(150, 160, 160, 58)
        meta_font = QFont("Segoe UI", 8)
        text_font = QFont("Segoe UI", 9)
        muted = QColor(210, 216, 214, 210)

        # The empty state still exposes the approved reusable row architecture,
        # but deliberately contains no fake timestamps, numbers, or transcript text.
        rows_to_draw = len(segments) if segments else visible_count
        for offset in range(rows_to_draw):
            y = content.top() + offset * row_h
            row = QRectF(content.left(), y, content.width(), row_h)
            time_w = 112.0
            number_w = 48.0
            text_left = row.left() + time_w + number_w + 16.0

            # Persistent row structure: timestamp column, segment-number column,
            # transcript-text region, and a restrained row separator.
            painter.setPen(QPen(divider, 1.0))
            painter.drawLine(QPointF(row.left()+time_w, row.top()+8),
                             QPointF(row.left()+time_w, row.bottom()-8))
            painter.drawLine(QPointF(row.left()+time_w+number_w, row.top()+8),
                             QPointF(row.left()+time_w+number_w, row.bottom()-8))
            painter.drawLine(QPointF(row.left()+4, row.bottom()-0.5),
                             QPointF(row.right()-4, row.bottom()-0.5))

            if offset >= len(segments):
                continue

            a, b, text = segments[offset]
            number = first_number + offset
            painter.setFont(meta_font)
            painter.setPen(muted)
            painter.drawText(QRectF(row.left()+4, y, time_w-8, row_h-1),
                             Qt.AlignmentFlag.AlignVCenter,
                             f"{self._transcript_clock(a)} – {self._transcript_clock(b)}")
            painter.drawText(QRectF(row.left()+time_w, y, number_w, row_h-1),
                             Qt.AlignmentFlag.AlignCenter,
                             f"[ {number} ]")

            painter.setFont(text_font)
            painter.setPen(white)
            painter.drawText(QRectF(text_left, y+5, row.right()-text_left-8, row_h-10),
                             Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
                             text)

        painter.restore()
        painter.restore()


    def _options_section_path(self) -> QPainterPath:
        """Permanent outer Transcribe Options silhouette, preserving the approved curve."""
        rect = self._outline_section_rects()["options"]
        landing = self._landing_rect()
        inset = landing.right() - rect.right()
        radius = max(0.0, min(self._landing_radius() - inset, rect.width() / 2.0, rect.height() / 2.0))
        k = 0.5522847498307936
        path = QPainterPath(QPointF(rect.left(), rect.top()))
        path.lineTo(rect.right(), rect.top()); path.lineTo(rect.right(), rect.bottom() - radius)
        if radius > 0.0:
            path.cubicTo(QPointF(rect.right(), rect.bottom() - radius + radius * k),
                         QPointF(rect.right() - radius + radius * k, rect.bottom()),
                         QPointF(rect.right() - radius, rect.bottom()))
        path.lineTo(rect.left(), rect.bottom()); path.lineTo(rect.left(), rect.top()); path.closeSubpath()
        return path

    def _tset_rects(self) -> dict[str, QRectF]:
        """tSet 3: Progress/Settings fill the approved options silhouette with one 8 px gap."""
        outer = self._outline_section_rects()["options"]
        gap = 8.0
        # tSet 5: Settings is organically tightened around its unchanged rows;
        # all recovered height goes to Progress. The inter-section gap remains 8 px.
        settings_h = min(204.0, max(192.0, outer.height() * 0.59))
        progress_h = max(0.0, outer.height() - gap - settings_h)
        progress = QRectF(outer.left(), outer.top(), outer.width(), progress_h)
        settings_top = progress.bottom() + gap
        settings = QRectF(outer.left(), settings_top, outer.width(), settings_h)

        # Full-width action control. Its lower-right edge follows the same
        # concentric curve as Settings instead of being shortened to avoid it.
        button_h = 34.0
        button_inset = 10.0
        start = QRectF(settings.left() + button_inset, settings.bottom() - button_h - button_inset,
                       max(0.0, settings.width() - (2.0 * button_inset)), button_h)
        return {"progress": progress, "settings": settings, "start": start}

    def _paint_transcription_background_crop(self, painter: QPainter, rect: QRectF,
                                              path: QPainterPath | None = None) -> None:
        """Paint the exact main-GUI background pixels beneath a Transcription surface."""
        painter.save()
        if path is not None:
            painter.setClipPath(path)
        else:
            painter.setClipRect(rect)
        bg_w = float(self._background_square.width())
        bg_h = float(self._background_square.height())
        win_w = max(1.0, float(self.width()))
        win_h = max(1.0, float(self.height()))
        source = QRectF(rect.left() * bg_w / win_w,
                        rect.top() * bg_h / win_h,
                        rect.width() * bg_w / win_w,
                        rect.height() * bg_h / win_h)
        painter.drawPixmap(rect, self._background_square, source)
        painter.restore()

    def _paint_tset_function_surface(self, painter: QPainter, rect: QRectF,
                                     source_rect: QRectF,
                                     path: QPainterPath | None = None) -> None:
        """Clip one continuous function-bar transparency progression across Progress + Settings."""
        painter.save()
        if path is not None:
            painter.setClipPath(path)
        else:
            painter.setClipRect(rect)
        # Paint from the shared Progress+gap+Settings coordinate space so the
        # vertical gradient does not restart at Settings.
        self._function_surface.paint(painter, source_rect, 0.0)
        painter.restore()

    def _settings_section_path(self, rect: QRectF) -> QPainterPath:
        """Settings owns the approved outer bottom-right curve."""
        outer = self._outline_section_rects()["options"]
        landing = self._landing_rect()
        inset = landing.right() - outer.right()
        radius = max(0.0, min(self._landing_radius() - inset, rect.width()/2.0, rect.height()/2.0))
        k = 0.5522847498307936
        path = QPainterPath(QPointF(rect.left(), rect.top()))
        path.lineTo(rect.right(), rect.top())
        path.lineTo(rect.right(), rect.bottom()-radius)
        if radius > 0.0:
            path.cubicTo(QPointF(rect.right(), rect.bottom()-radius+radius*k),
                         QPointF(rect.right()-radius+radius*k, rect.bottom()),
                         QPointF(rect.right()-radius, rect.bottom()))
        path.lineTo(rect.left(), rect.bottom())
        path.lineTo(rect.left(), rect.top())
        path.closeSubpath()
        return path

    def _start_button_path(self, rect: QRectF, settings: QRectF) -> QPainterPath:
        """Button lower-right corner is concentric with the Settings corner."""
        outer=self._outline_section_rects()["options"]
        landing=self._landing_rect()
        section_inset=landing.right()-outer.right()
        settings_radius=max(0.0,min(self._landing_radius()-section_inset,
                                    settings.width()/2.0,settings.height()/2.0))
        # For concentric rounded corners, inner radius = outer radius minus the
        # perpendicular inset from the outer bottom/right edges.
        inset=max(settings.right()-rect.right(), settings.bottom()-rect.bottom())
        radius=max(0.0,min(settings_radius-inset,rect.height(),rect.width()/2.0))
        k=0.5522847498307936
        left_r=4.0
        path=QPainterPath(QPointF(rect.left()+left_r,rect.top()))
        path.lineTo(rect.right(),rect.top())
        path.lineTo(rect.right(),rect.bottom()-radius)
        if radius>0:
            path.cubicTo(QPointF(rect.right(),rect.bottom()-radius+radius*k),
                         QPointF(rect.right()-radius+radius*k,rect.bottom()),
                         QPointF(rect.right()-radius,rect.bottom()))
        path.lineTo(rect.left()+left_r,rect.bottom())
        path.quadTo(QPointF(rect.left(),rect.bottom()),QPointF(rect.left(),rect.bottom()-left_r))
        path.lineTo(rect.left(),rect.top()+left_r)
        path.quadTo(QPointF(rect.left(),rect.top()),QPointF(rect.left()+left_r,rect.top()))
        path.closeSubpath()
        return path

    def _paint_options_section(self, painter: QPainter) -> None:
        """tSet 4: sample-faithful Progress/Settings layout on the function-bar material."""
        painter.save(); painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r=self._tset_rects(); progress,settings,start=r["progress"],r["settings"],r["start"]
        surface_rect=QRectF(progress.left(),progress.top(),progress.width(),settings.bottom()-progress.top())
        settings_path=self._settings_section_path(settings)
        # Progress and Settings are separate clipped windows onto one page-space
        # gradient. Their 8 px physical gap remains untouched, so the gradient
        # visually resumes at the correct Y coordinate after the gap.
        self._paint_transcription_gradient_section(painter, progress)
        self._paint_transcription_gradient_section(painter, settings, settings_path)
        self._paint_transcription_function_layer(painter, progress)
        self._paint_transcription_function_layer(painter, settings, settings_path)

        # Same restrained raised-edge language as the tabs: no boxed outline,
        # only the identical top highlight and bottom shadow.
        top_highlight=QColor(202,209,204,58)
        bottom_shadow=QColor(0,0,0,132)
        for section, relief_path in ((progress, None), (settings, settings_path)):
            painter.save()
            if relief_path is not None:
                painter.setClipPath(relief_path)
            else:
                painter.setClipRect(section)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(bottom_shadow,2.0))
            painter.drawLine(QPointF(section.left()+1.0,section.bottom()-0.5),
                             QPointF(section.right()-1.0,section.bottom()-0.5))
            painter.setPen(QPen(top_highlight,1.2))
            painter.drawLine(QPointF(section.left()+8.0,section.top()+1.0),
                             QPointF(section.right()-8.0,section.top()+1.0))
            painter.restore()

        white=QColor(242,244,243,245)
        white_surface=QColor(244,245,243,245)
        black=QColor(8,10,10,250)
        gold=QColor(194,169,105,225)
        divider=QColor(150,160,160,72)

        heading=QFont("Segoe UI",7,QFont.Weight.Bold)
        heading.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,1.25)
        label_font=QFont("Segoe UI",8,QFont.Weight.Medium)
        value_font=QFont("Segoe UI",8)

        # Reference structure: heading, short gold rule, progress bar, then
        # three evenly divided metric columns.
        painter.setFont(heading); painter.setPen(white)
        painter.drawText(QRectF(progress.left()+12,progress.top()+8,progress.width()-24,18),
                         Qt.AlignmentFlag.AlignVCenter,"TRANSCRIPTION PROGRESS")
        bar=QRectF(progress.left()+12,progress.top()+36,progress.width()-55,12)
        painter.setPen(QPen(QColor(210,212,210,170),1)); painter.setBrush(white_surface)
        painter.drawRoundedRect(bar,5.5,5.5)
        fill=QRectF(bar); fill.setWidth(bar.width()*max(0.0,min(100.0,self._transcribe_percent))/100.0)
        if fill.width()>0:
            painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(gold); painter.drawRoundedRect(fill,5.5,5.5)
        painter.setFont(label_font); painter.setPen(white)
        painter.drawText(QRectF(bar.right()+7,bar.top()-3,38,18),Qt.AlignmentFlag.AlignVCenter,f"{self._transcribe_percent:.0f}%")

        metric_top=progress.top()+61
        inner_left=progress.left()+12
        inner_w=progress.width()-24
        # Organic allocation: the longest heading gets the most width.
        widths=(inner_w*0.30, inner_w*0.38, inner_w*0.32)
        elapsed=time.strftime('%H:%M:%S',time.gmtime(max(0,self._transcribe_elapsed)))
        metrics=(("Elapsed Time",elapsed),("Estimated Completion","--:--:--"),("Processing Speed","--"))
        x=inner_left
        for i,((name,value),metric_w) in enumerate(zip(metrics,widths)):
            if i:
                painter.setPen(QPen(divider,1)); painter.drawLine(QPointF(x-7,metric_top),QPointF(x-7,progress.bottom()-10))
            painter.setFont(value_font); painter.setPen(white)
            painter.drawText(QRectF(x,metric_top,metric_w-14,16),Qt.AlignmentFlag.AlignVCenter,name)
            painter.drawText(QRectF(x,metric_top+17,metric_w-14,17),Qt.AlignmentFlag.AlignVCenter,value)
            x+=metric_w

        # Reference structure: heading/rule, Language row, Model row,
        # Output Formats row, separator, then action.
        painter.setFont(heading); painter.setPen(white)
        painter.drawText(QRectF(settings.left()+12,settings.top()+8,settings.width()-24,18),
                         Qt.AlignmentFlag.AlignVCenter,"TRANSCRIPTION SETTINGS")

        label_x=settings.left()+12; control_x=settings.left()+116
        control_w=settings.width()-132; row_h=25.0; y=settings.top()+36
        painter.setFont(label_font); painter.setPen(white)
        painter.drawText(QRectF(label_x,y,96,row_h),Qt.AlignmentFlag.AlignVCenter,"Language")
        lang_box=QRectF(control_x,y,control_w,row_h)
        painter.setPen(QPen(QColor(210,212,210,190),1)); painter.setBrush(white_surface); painter.drawRoundedRect(lang_box,3,3)
        painter.setFont(value_font); painter.setPen(black)
        painter.drawText(lang_box.adjusted(8,0,-27,0),Qt.AlignmentFlag.AlignVCenter,self._transcribe_language or "Select language")
        painter.drawText(QRectF(lang_box.right()-24,lang_box.top(),20,lang_box.height()),Qt.AlignmentFlag.AlignCenter,"⌄")

        y+=33; painter.setFont(label_font); painter.setPen(white)
        painter.drawText(QRectF(label_x,y,96,row_h),Qt.AlignmentFlag.AlignVCenter,"Model")
        model_box=QRectF(control_x,y,control_w,row_h)
        painter.setPen(QPen(QColor(210,212,210,190),1)); painter.setBrush(white_surface); painter.drawRoundedRect(model_box,3,3)
        painter.setFont(value_font); painter.setPen(black)
        painter.drawText(model_box.adjusted(8,0,-27,0),Qt.AlignmentFlag.AlignVCenter,self._transcribe_model or "Select model")
        painter.drawText(QRectF(model_box.right()-24,model_box.top(),20,model_box.height()),Qt.AlignmentFlag.AlignCenter,"⌄")

        y+=34; painter.setFont(label_font); painter.setPen(white)
        painter.drawText(QRectF(label_x,y,96,row_h),Qt.AlignmentFlag.AlignVCenter,"Output Formats")
        x=control_x; painter.setFont(value_font)
        for fmt in ("TXT","SRT","VTT"):
            box=QRectF(x,y+5,15,15)
            painter.setPen(QPen(QColor(210,212,210,190),1)); painter.setBrush(white_surface); painter.drawRoundedRect(box,2,2)
            if self._transcribe_formats[fmt]:
                painter.setPen(QPen(black,1.7))
                painter.drawLine(QPointF(box.left()+3,box.center().y()),QPointF(box.left()+6,box.bottom()-3))
                painter.drawLine(QPointF(box.left()+6,box.bottom()-3),QPointF(box.right()-3,box.top()+3))
            painter.setPen(white); painter.drawText(QRectF(x+21,y,38,row_h),Qt.AlignmentFlag.AlignVCenter,fmt); x+=62

        painter.setPen(QPen(divider,1))
        painter.drawLine(QPointF(settings.left()+12,start.top()-9),QPointF(settings.right()-12,start.top()-9))

        # Full-width restrained action. Bottom-right follows the Settings curve.
        button_path=self._start_button_path(start,settings)
        painter.setPen(QPen(QColor(181,158,101,165),1)); painter.setBrush(QColor(92,78,43,88)); painter.drawPath(button_path)
        painter.setFont(QFont("Segoe UI",8,QFont.Weight.Medium)); painter.setPen(QColor(218,205,169,235))
        label="CANCEL TRANSCRIPTION" if self._transcribe_worker and self._transcribe_worker.isRunning() else "START TRANSCRIPTION"
        painter.drawText(start.adjusted(0,0,-4,0),Qt.AlignmentFlag.AlignCenter,label)
        painter.restore()

    def _start_or_cancel_transcription(self) -> None:
        if self._transcribe_worker and self._transcribe_worker.isRunning():
            self._transcribe_worker.cancel(); self._transcribe_status="Cancelling"; self.update(); return
        LOG.info("CHECKPOINT START_CLICKED")
        if not self._selected_media_paths:
            self._transcribe_status="Select a source first"; LOG.warning("START_BLOCKED no source"); self.update(); return
        media=os.path.abspath(self._selected_media_paths[-1])
        if not os.path.isfile(media):
            self._transcribe_status="Source file is unavailable"; LOG.error("START_BLOCKED invalid source=%s",media); self.update(); return
        if not self._tpage_save_dir:
            self._tpage_save_dir=os.path.dirname(media)
            LOG.info("CHECKPOINT SAVE_TO_SET path=%s",self._tpage_save_dir)
        out=os.path.abspath(self._tpage_save_dir)
        try:
            os.makedirs(out,exist_ok=True)
        except Exception as exc:
            self._transcribe_status="Save To is unavailable"; LOG.exception("START_BLOCKED invalid destination=%s",out); self.update(); return

        installed = self._refresh_installed_models()
        selected = next((m for m in installed if m.key == self._transcribe_model_key), None)
        if selected is None:
            self._transcribe_status="Select an installed model"
            LOG.warning("START_BLOCKED no installed model selected installed=%s", [m.model_id for m in installed])
            self.update(); return
        language=None
        if self._transcribe_language and self._transcribe_language != "Auto-detect":
            for label, code in self._supported_transcription_languages(selected):
                if label == self._transcribe_language:
                    language=code; break
            if language is None:
                self._transcribe_status="Select a language supported by this model"
                LOG.warning("START_BLOCKED invalid language model=%s selection=%s", selected.model_id, self._transcribe_language)
                self.update(); return
        elif not selected.multilingual:
            language="en"
        model_name=selected.engine_value
        formats=tuple(k for k,v in self._transcribe_formats.items() if v) or ("TXT","SRT","VTT")
        LOG.info("CHECKPOINT CONFIG_VALIDATED source=%s output=%s model=%s language=%s formats=%s",media,out,model_name,language or "auto",formats)
        self._transcribe_percent=0.0; self._transcribe_elapsed=0.0; self._transcribe_status="Starting engine"
        self._transcript_segments=[]
        w=TranscriptionWorker(media,out,formats,language,model_name,self); self._transcribe_worker=w
        w.progress.connect(self._on_transcribe_progress); w.status.connect(self._on_transcribe_status)
        w.completed.connect(self._on_transcribe_complete); w.failed.connect(self._on_transcribe_failed)
        w.finished.connect(self._on_transcribe_thread_finished)
        LOG.info("CHECKPOINT ENGINE_THREAD_START")
        w.start(); self.update()

    def _on_transcript_segment(self, start: float, end: float, text: str) -> None:
        self._transcript_segments.append((start, end, text))
        self.update()

    def _on_transcribe_progress(self, pct: float, elapsed: float, processed: float) -> None:
        self._transcribe_percent=pct; self._transcribe_elapsed=elapsed; self._transcribe_processed=processed; self.update()
    def _on_transcribe_status(self, status: str) -> None:
        self._transcribe_status=status; self.update()
    def _on_transcribe_complete(self, output_dir: str) -> None:
        self._transcribe_percent=100.0; self._transcribe_status="Complete"; LOG.info("Transcription complete: %s",output_dir)
        self.update()
    def _on_transcribe_failed(self, error: str) -> None:
        self._transcribe_status="Engine error"; LOG.error("Transcription failed: %s",error)
        self.update()
    def _on_transcribe_thread_finished(self) -> None:
        LOG.info("CHECKPOINT ENGINE_THREAD_FINISHED status=%s", self._transcribe_status)
        self._transcribe_worker = None
        self.update()

    def _tab_section_path(self, key: str) -> QPainterPath:
        """Outline 5 individual tab silhouette.

        Only tab 1's top-left and tab 4's top-right follow the landing shell.
        Every facing/internal corner and every bottom corner remains square.
        """
        rect = self._outline_section_rects()[key]
        landing = self._landing_rect()
        inset = rect.left() - landing.left() if key == "tab_1" else landing.right() - rect.right()
        radius = max(0.0, min(self._landing_radius() - inset, rect.width(), rect.height()))
        k = 0.5522847498307936

        path = QPainterPath(QPointF(rect.left(), rect.bottom()))
        if key == "tab_1" and radius > 0.0:
            path.lineTo(rect.left(), rect.top() + radius)
            path.cubicTo(QPointF(rect.left(), rect.top() + radius - radius * k),
                         QPointF(rect.left() + radius - radius * k, rect.top()),
                         QPointF(rect.left() + radius, rect.top()))
        else:
            path.lineTo(rect.left(), rect.top())
        if key == "tab_4" and radius > 0.0:
            path.lineTo(rect.right() - radius, rect.top())
            path.cubicTo(QPointF(rect.right() - radius + radius * k, rect.top()),
                         QPointF(rect.right(), rect.top() + radius - radius * k),
                         QPointF(rect.right(), rect.top() + radius))
        else:
            path.lineTo(rect.right(), rect.top())
        path.lineTo(rect.right(), rect.bottom())
        path.lineTo(rect.left(), rect.bottom())
        path.closeSubpath()
        return path

    def _paint_tab_sections(self, painter: QPainter) -> None:
        """Tabs 3: raised line-under tabs with the exact local Echo background.

        The landing workspace is left completely intact, including its top edge
        and the 12 px inset above the tabs. Only the pixels inside each tab
        silhouette are replaced with the same background artwork that would be
        visible at that exact window location. Elevation is supplied only by
        restrained edge/shadow strokes, never by a replacement fill.
        """
        rects = self._outline_section_rects()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bg_w = float(self._landing_section_background.width())
        bg_h = float(self._landing_section_background.height())
        win_w = max(1.0, float(self.width()))
        win_h = max(1.0, float(self.height()))

        # Tabs 6: preserve the approved Tabs 5 micro-relief. The tabs sit
        # visually above the landing workspace, while remaining quieter than
        # the main Echo shell. Geometry and location-matched background stay locked.
        # Tabs 6: keep the approved Tabs 5 elevation, but remove the intrusive
        # perimeter/side border. Relief is communicated only by a restrained
        # top highlight and bottom shadow so the tab edges stay clean.
        top_highlight = QColor(202, 209, 204, 58)
        bottom_shadow = QColor(0, 0, 0, 132)
        inactive_text = QColor(242, 244, 243, 245)
        active_text = QColor(218, 205, 169, 235)
        active_gold = QColor(194, 169, 105, 220)

        for key in ("tab_1", "tab_2", "tab_3", "tab_4"):
            path = self._tab_section_path(key)
            rect = rects[key]

            # Exact location-matched crop from the same pixmap used by
            # _paint_background(). No tab-band repaint occurs here, so the
            # landing shell top edge and its approved top padding survive.
            source = QRectF(
                rect.left() * bg_w / win_w,
                rect.top() * bg_h / win_h,
                rect.width() * bg_w / win_w,
                rect.height() * bg_h / win_h,
            )
            painter.save()
            painter.setClipPath(path)
            painter.drawPixmap(rect, self._landing_section_background, source)
            painter.restore()

            # fsource 1 experiment: unchanged Function Bar material above the
            # secondary background, clipped to this tab in full-window coordinates.
            painter.save()
            painter.setClipPath(path)
            self._function_surface.paint(
                painter,
                QRectF(0.0, 0.0, float(self.width()), float(self.height())),
                0.0,
            )
            painter.restore()

            # Raised treatment without tinting/replacing the tab background.
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(bottom_shadow, 2.0))
            painter.drawLine(QPointF(rect.left() + 1.0, rect.bottom() - 0.5),
                             QPointF(rect.right() - 1.0, rect.bottom() - 0.5))
            painter.setPen(QPen(top_highlight, 1.2))
            painter.drawLine(QPointF(rect.left() + 8.0, rect.top() + 1.0),
                             QPointF(rect.right() - 8.0, rect.top() + 1.0))

            # Tabs 4: tactile click response. Like the function bar, the surface
            # appears to sink while held, but unlike the mic no geometry is
            # translated. This preserves every locked tab boundary and gap.
            if self._tab_pressed_key == key:
                painter.save()
                painter.setClipPath(path)
                painter.fillPath(path, QColor(0, 0, 0, 24))
                inset = rect.adjusted(2.0, 2.0, -2.0, -2.0)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor(0, 0, 0, 145), 1.35))
                painter.drawRect(inset)
                painter.setPen(QPen(QColor(194, 169, 105, 52), 0.8))
                painter.drawLine(QPointF(inset.left() + 4.0, inset.bottom() - 0.5),
                                 QPointF(inset.right() - 4.0, inset.bottom() - 0.5))
                painter.restore()

        labels = (
            ("tab_1", "TRANSCRIPTION", "transcription"),
            ("tab_2", "LIVE TRANSCRIPTION", "live"),
            ("tab_3", "HISTORY", "history"),
            ("tab_4", "EXIT", None),
        )
        f = QFont("Segoe UI", 7)
        f.setWeight(QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.35)
        painter.setFont(f)

        for key, label, page in labels:
            rect = rects[key]
            active = page is not None and self._landing_page == page
            painter.setPen(active_text if active else inactive_text)
            painter.drawText(rect.adjusted(8.0, 0.0, -8.0, -3.0),
                             Qt.AlignmentFlag.AlignCenter, label)
            if active:
                line_w = min(rect.width() * 0.54, 132.0)
                line_y = rect.bottom() - 4.0
                x1 = rect.center().x() - (line_w / 2.0)
                x2 = rect.center().x() + (line_w / 2.0)
                painter.setPen(QPen(active_gold, 1.5, Qt.PenStyle.SolidLine,
                                    Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(x1, line_y), QPointF(x2, line_y))

        painter.restore()

    def _paint_transcription_gradient_section(self, painter: QPainter, rect: QRectF,
                                              path: QPainterPath | None = None) -> None:
        """Reveal the secondary background exactly as if it replaced the primary GUI background."""
        bg = self._landing_section_background
        bg_w = float(bg.width())
        bg_h = float(bg.height())
        win_w = max(1.0, float(self.width()))
        win_h = max(1.0, float(self.height()))

        # IMPORTANT: this is deliberately identical to the primary-background
        # location mapping used elsewhere in Echo. The secondary image occupies
        # the virtual full window; only the raised landing sections reveal it.
        source = QRectF(rect.left() * bg_w / win_w,
                        rect.top() * bg_h / win_h,
                        rect.width() * bg_w / win_w,
                        rect.height() * bg_h / win_h)

        painter.save()
        if path is not None:
            painter.setClipPath(path)
        else:
            painter.setClipRect(rect)
        painter.drawPixmap(rect, bg, source)
        painter.restore()

    def _paint_transcription_function_layer(self, painter: QPainter, rect: QRectF,
                                            path: QPainterPath | None = None) -> None:
        """Clip the unchanged Function Bar material over only this raised section."""
        painter.save()
        if path is not None:
            painter.setClipPath(path)
        else:
            painter.setClipRect(rect)
        # Keep the Function Bar's existing color/alpha stops unchanged. Use full
        # window coordinates so its progression does not restart per section.
        self._function_surface.paint(
            painter,
            QRectF(0.0, 0.0, float(self.width()), float(self.height())),
            0.0,
        )
        painter.restore()

    def _source_save_control_rects(self, key: str) -> tuple[QRectF, QRectF]:
        """Path field + compact Browse button inside the locked 48 px Source/Save To section."""
        rect = self._outline_section_rects()[key]
        gap = 8.0
        button_w = 72.0
        content_top = rect.top() + 23.0
        content_h = 19.0
        button = QRectF(rect.right()-button_w-8.0, content_top, button_w, content_h)
        pathbar = QRectF(rect.left()+8.0, content_top, button.left()-gap-(rect.left()+8.0), content_h)
        return pathbar, button

    def _paint_outline_sections(self, painter: QPainter) -> None:
        """fsource 2: minimalist fixed-size Source and Save To with path bars and real Browse buttons."""
        rects = self._outline_section_rects()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        top_highlight = QColor(202, 209, 204, 58)
        bottom_shadow = QColor(0, 0, 0, 132)
        header_color = QColor(242, 244, 243, 245)  # exact Transcript header color
        path_fill = QColor(244,245,243,235)
        path_text = QColor(20,23,22,235)
        locked_fill = QColor(174,179,176,170)
        locked_text = QColor(91,96,94,190)
        button_fill = QColor(44,49,47,150)
        button_border = QColor(181,158,101,150)
        button_text = QColor(218,205,169,235)
        locked = self._transcription_controls_locked()

        heading = QFont("Segoe UI", 7, QFont.Weight.Bold)
        heading.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.25)

        for key, title in (("source", "SOURCE"), ("output", "SAVE TO")):
            rect = rects[key]
            self._paint_transcription_gradient_section(painter, rect)
            self._paint_transcription_function_layer(painter, rect)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(bottom_shadow, 2.0))
            painter.drawLine(QPointF(rect.left()+1.0, rect.bottom()-0.5),
                             QPointF(rect.right()-1.0, rect.bottom()-0.5))
            painter.setPen(QPen(top_highlight, 1.2))
            painter.drawLine(QPointF(rect.left()+8.0, rect.top()+1.0),
                             QPointF(rect.right()-8.0, rect.top()+1.0))

            painter.setFont(heading)
            painter.setPen(header_color)
            painter.drawText(QRectF(rect.left()+8, rect.top()+4, rect.width()-16, 16),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)

            pathbar, button = self._source_save_control_rects(key)
            value = (self._selected_media_paths[-1] if self._selected_media_paths else "") if key == "source" else self._tpage_save_dir
            placeholder = "No source selected" if key == "source" else "No destination selected"

            # Path bar: dedicated information space, not a label squeezed beside Browse.
            painter.setPen(QPen(QColor(117,126,122,125), 1.0))
            painter.setBrush(locked_fill if locked else path_fill)
            painter.drawRoundedRect(pathbar, 3.0, 3.0)
            painter.setFont(QFont("Segoe UI", 7))
            painter.setPen(locked_text if locked else path_text)
            shown = value if value else placeholder
            shown = painter.fontMetrics().elidedText(shown, Qt.TextElideMode.ElideMiddle,
                                                     max(1, int(pathbar.width()-12)))
            painter.drawText(pathbar.adjusted(6,0,-6,0),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, shown)

            # Browse is a true separate button surface, analogous to the Exit tab's
            # compact member of a larger control family.
            painter.setPen(QPen(QColor(100,105,103,110) if locked else button_border, 1.0))
            painter.setBrush(QColor(74,78,76,105) if locked else button_fill)
            painter.drawRoundedRect(button, 3.0, 3.0)
            painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
            painter.setPen(locked_text if locked else button_text)
            painter.drawText(button, Qt.AlignmentFlag.AlignCenter, "BROWSE")

        painter.restore()

    def _paint_tpage(self, painter: QPainter) -> None:
        if self._landing_progress < 0.999:
            return
        painter.save()
        painter.setClipPath(self._rounded_workspace_path(self._landing_rect(), self._landing_radius()))
        # Tabs 3: line-under tabs occupy the locked Outline 5 rectangles.
        self._paint_tab_sections(painter)
        # Transcription is the only implemented destination in this phase.
        # Live Transcription and History intentionally retain the blank landing
        # template beneath the shared navigation.
        if self._landing_page == "transcription":
            self._paint_transcript_section(painter)
            self._paint_options_section(painter)
            self._paint_outline_sections(painter)
        painter.restore()

    def _refresh_installed_models(self) -> list[InstalledWhisperModel]:
        models = discover_installed_whisper_models()
        selected = next((m for m in models if m.key == self._transcribe_model_key), None)
        if self._transcribe_model_key is not None and selected is None:
            LOG.info("MODEL_SELECTION_INVALIDATED removed_key=%s", self._transcribe_model_key)
            self._transcribe_model_key = None
            self._transcribe_model = None
            self._transcribe_language = None
        LOG.info("INSTALLED_MODELS count=%d models=%s", len(models), [m.model_id for m in models])
        return models

    def _selected_installed_model(self) -> InstalledWhisperModel | None:
        return next((m for m in self._refresh_installed_models() if m.key == self._transcribe_model_key), None)

    def _supported_transcription_languages(self, model: InstalledWhisperModel | None = None) -> list[tuple[str, str | None]]:
        """Return only languages supported by the selected installed model."""
        if model is None:
            model = self._selected_installed_model()
        if model is None:
            return []
        if not model.multilingual:
            return [("English", "en")]
        items: list[tuple[str, str | None]] = [("Auto-detect", None)]
        try:
            from faster_whisper.tokenizer import LANGUAGES
            for code, name in sorted(LANGUAGES.items(), key=lambda item: item[1].casefold()):
                items.append((name.title(), code))
        except Exception:
            LOG.exception("LANGUAGE_DISCOVERY_FAILED model=%s", model.model_id)
            return [("Auto-detect", None)]
        return items

    def _show_language_menu(self, box: QRectF) -> None:
        model = self._selected_installed_model()
        choices = self._supported_transcription_languages(model)
        if not choices:
            self._transcribe_status = "Select an installed model first"
            self.update(self._tset_rects()["settings"].toAlignedRect())
            return
        menu = QMenu(self)
        actions = {}
        for label, code in choices:
            action = menu.addAction(label)
            actions[action] = (label, code)
        pos = self.mapToGlobal(QPoint(int(box.left()), int(box.bottom())))
        chosen = menu.exec(pos)
        if chosen in actions:
            label, code = actions[chosen]
            self._transcribe_language = "Auto-detect" if code is None else label
            LOG.info("LANGUAGE_SELECTED model=%s language=%s code=%s", model.model_id if model else None, self._transcribe_language, code)
            self.update(self._tset_rects()["settings"].toAlignedRect())

    def _show_model_menu(self, box: QRectF) -> None:
        choices = self._refresh_installed_models()
        if not choices:
            self._transcribe_status = "No installed Whisper models found"
            LOG.warning("MODEL_MENU_EMPTY")
            self.update(self._tset_rects()["settings"].toAlignedRect())
            return
        menu = QMenu(self)
        actions = {menu.addAction(model.label): model for model in choices}
        pos = self.mapToGlobal(QPoint(int(box.left()), int(box.bottom())))
        chosen = menu.exec(pos)
        if chosen in actions:
            model = actions[chosen]
            changed = model.key != self._transcribe_model_key
            self._transcribe_model_key = model.key
            self._transcribe_model = model.label
            if changed:
                # Model is upstream of Language. Never carry a stale language
                # choice across a capability change.
                self._transcribe_language = None
            LOG.info("MODEL_SELECTED id=%s path=%s multilingual=%s", model.model_id, model.local_path, model.multilingual)
            self.update(self._tset_rects()["settings"].toAlignedRect())

    def _handle_tpage_click(self, point: QPointF) -> bool:
        """Route Tabs 4 navigation while preserving the landing drag guard."""
        if not self._landing_open or self._landing_progress < 0.999:
            return False
        rects = self._outline_section_rects()
        routes = (("tab_1", "transcription"),
                  ("tab_2", "live"),
                  ("tab_3", "history"))
        for key, page in routes:
            if rects[key].contains(point):
                if self._landing_page != page:
                    self._landing_page = page
                    LOG.info("Landing navigation: page=%s", page)
                    self.update(self._landing_rect().toAlignedRect())
                return True
        if rects["tab_4"].contains(point):
            LOG.info("Landing navigation: exit")
            self._close_landing()
            return True
        if self._landing_page == "transcription":
            # fsource 1: Source and Save To are fixed-size functional sections.
            # Their choices are locked while a transcription is active.
            source_pathbar, source_browse = self._source_save_control_rects("source")
            save_pathbar, save_browse = self._source_save_control_rects("output")
            if source_browse.contains(point):
                if not self._transcription_controls_locked():
                    self._choose_transcription_source()
                return True
            if save_browse.contains(point):
                if not self._transcription_controls_locked():
                    self._choose_transcription_save_to()
                return True

            tr = self._tset_rects()
            if tr["start"].contains(point):
                self._start_or_cancel_transcription()
                return True
            settings = tr["settings"]
            if self._transcription_controls_locked():
                # Cancel remains active above; configuration/source/destination do not.
                if settings.contains(point):
                    return True
            # tSet 2 dropdown hit areas. No defaults are selected. For this
            # functional pass, clicking cycles the available values; a popup
            # menu treatment can be refined later without changing geometry.
            y0 = settings.top() + 36
            lang_box = QRectF(settings.left()+116, y0, settings.width()-132, 25)
            model_box = QRectF(settings.left()+116, y0+33, settings.width()-132, 25)
            if lang_box.contains(point):
                self._show_language_menu(lang_box)
                return True
            if model_box.contains(point):
                self._show_model_menu(model_box)
                return True
            # Output-format checkboxes share the painted row geometry.
            y = settings.top() + 36 + 33 + 34
            x = settings.left() + 116
            for fmt in ("TXT", "SRT", "VTT"):
                if QRectF(x, y + 3, 59, 21).contains(point):
                    self._transcribe_formats[fmt] = not self._transcribe_formats[fmt]
                    self.update(settings.toAlignedRect())
                    return True
                x += 62
        if self._landing_rect().contains(point):
            return True
        return False

    def _session_bar_rect(self, height: float | None = None) -> QRectF:
        # The top edge never moves. Zero/1/2/3-session and future expanded
        # states change only the height, so only the bottom edge extends or
        # retracts.
        panel_h = self.SESSION_BAR_ZERO_H if height is None else float(height)
        return QRectF(
            (self.width() - self.SESSION_BAR_W) / 2.0,
            self.SESSION_BAR_TOP,
            self.SESSION_BAR_W,
            panel_h,
        )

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

            # Tpage 1 rebuild: use the approved concept itself as the source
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

    def _upload_bar_rect(self) -> QRectF:
        panel = self._function_bar_rect()
        inset = self.UPLOAD_BAR_INSET
        return QRectF(
            panel.left() + inset,
            panel.bottom() - inset - self.UPLOAD_BAR_H,
            panel.width() - (2.0 * inset),
            self.UPLOAD_BAR_H,
        )

    def _paint_upload_bar(self, painter: QPainter) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        border = QPen(QColor(*self.UPLOAD_BAR_BORDER_COLOR), self.UPLOAD_BAR_BORDER_W)
        border.setDashPattern(list(self.UPLOAD_BAR_DASH))
        border.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(border)
        # Reconstruct the exact approved function-bar appearance under this region,
        # then flatten that composite to an opaque upload surface. First repaint the
        # corresponding background pixels inside the rounded upload shape, then apply
        # the SAME intrinsic function gradient (including its approved local alpha)
        # in the SAME full-panel coordinate space. Visually this matches the surrounding
        # function bar, while the resulting upload-bar pixels themselves are opaque.
        panel = self._function_bar_rect()
        upload = self._upload_bar_rect()
        clip = QPainterPath()
        clip.addRoundedRect(upload, self.UPLOAD_BAR_RADIUS, self.UPLOAD_BAR_RADIUS)
        painter.setClipPath(clip)

        bg_w = float(self._background_square.width())
        bg_h = float(self._background_square.height())
        sx = upload.left() * bg_w / max(1.0, float(self.width()))
        sy = upload.top() * bg_h / max(1.0, float(self.height()))
        sw = upload.width() * bg_w / max(1.0, float(self.width()))
        sh = upload.height() * bg_h / max(1.0, float(self.height()))
        painter.drawPixmap(upload, self._background_square, QRectF(sx, sy, sw, sh))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(GlassPanelSurface._gradient(panel, self.FUNCTION_FILL_STOPS))
        painter.drawRoundedRect(upload, self.UPLOAD_BAR_RADIUS, self.UPLOAD_BAR_RADIUS)

        painter.setClipping(False)
        painter.setPen(border)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(upload, self.UPLOAD_BAR_RADIUS, self.UPLOAD_BAR_RADIUS)
        painter.restore()

    def _paint_session_bar(self, painter: QPainter) -> None:
        self._session_surface.paint(
            painter, self._session_bar_rect(), self.SESSION_BAR_RADIUS
        )

    def _paint_empty_session_slots(self, painter: QPainter) -> None:
        if self._recent_sessions:
            return

        panel = self._session_bar_rect()
        left = panel.left() + self.SESSION_SLOT_LEFT_RIGHT_INSET
        right = panel.right() - self.SESSION_SLOT_LEFT_RIGHT_INSET
        top = panel.top() + self.SESSION_SLOT_TOP
        bottom = panel.bottom() - self.SESSION_SLOT_BOTTOM
        row_h = (bottom - top) / 3.0

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Concept rows are open, not boxed. Only the subtle separators remain.
        divider = QPen(QColor(*self.SESSION_ROW_DIVIDER_COLOR), self.SESSION_ROW_DIVIDER_W)
        divider.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(divider)
        for index in (1, 2):
            y = top + index * row_h
            painter.drawLine(QPointF(left, y), QPointF(right, y))

        text_font = QFont("Segoe UI")
        text_font.setPixelSize(8)
        text_font.setWeight(QFont.Weight.Normal)
        painter.setFont(text_font)
        metrics = QFontMetricsF(text_font)

        for index in range(3):
            cy = top + (index + 0.5) * row_h

            # Empty-state pause icon occupies the concept's play-button position.
            icon_r = 8.0
            icon_cx = left + icon_r
            icon_pen = QPen(self.SESSION_EMPTY_ICON_COLOR, 0.8)
            painter.setPen(icon_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(icon_cx, cy), icon_r, icon_r)
            pause_pen = QPen(self.SESSION_EMPTY_ICON_COLOR, 1.05)
            pause_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pause_pen)
            painter.drawLine(QPointF(icon_cx - 2.0, cy - 2.8), QPointF(icon_cx - 2.0, cy + 2.8))
            painter.drawLine(QPointF(icon_cx + 2.0, cy - 2.8), QPointF(icon_cx + 2.0, cy + 2.8))

            baseline = cy + (metrics.ascent() - metrics.descent()) / 2.0
            painter.setPen(self.SESSION_EMPTY_TEXT_COLOR)
            # These placeholders are replaced by real session metadata later.
            painter.drawText(QPointF(left + 23.0, baseline), "...")
            painter.drawText(QPointF(left + 143.0, baseline), "...")
            painter.drawText(QPointF(left + 259.0, baseline), "...")
            painter.setPen(self.SESSION_EMPTY_ACTION_COLOR)
            painter.drawText(QPointF(right - 10.0, baseline), "...")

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

    def _paint_center_identity(self, painter: QPainter) -> None:
        # Recreate the concept's centered identity as live vector text. It is
        # intentionally independent of the locked top-left OSBar brand asset.
        title_font = QFont("Segoe UI")
        title_font.setPixelSize(20)
        title_font.setWeight(QFont.Weight.Normal)
        title_metrics = QFontMetricsF(title_font)
        tracking = 5.0
        echo = "ECHO"
        transcriber = "TRANSCRIBER"
        word_gap = 17.0
        echo_w = self._tracked_text_width(title_metrics, echo, tracking)
        trans_w = self._tracked_text_width(title_metrics, transcriber, tracking)
        total_w = echo_w + word_gap + trans_w
        x = (self.width() - total_w) / 2.0
        self._draw_tracked_text(
            painter, echo, x, self.CENTER_TITLE_BASELINE_Y, title_font,
            QColor(240, 242, 240, 238), tracking,
        )
        self._draw_tracked_text(
            painter, transcriber, x + echo_w + word_gap, self.CENTER_TITLE_BASELINE_Y,
            title_font, QColor(245, 245, 245, 120), tracking,
        )

        subtitle_font = QFont("Segoe UI")
        subtitle_font.setPixelSize(9)
        subtitle_font.setWeight(QFont.Weight.Medium)
        subtitle = "CAPTURE EVERY WORD"
        subtitle_tracking = 4.0
        subtitle_metrics = QFontMetricsF(subtitle_font)
        subtitle_w = self._tracked_text_width(subtitle_metrics, subtitle, subtitle_tracking)
        self._draw_tracked_text(
            painter, subtitle, (self.width() - subtitle_w) / 2.0,
            self.CENTER_SUBTITLE_BASELINE_Y, subtitle_font,
            QColor(177, 182, 179, 205), subtitle_tracking,
        )

        # Thin warm-gold divider from the approved concept. Keep this live so
        # its centering remains exact without altering the background asset.
        painter.save()
        divider_pen = QPen(QColor(184, 158, 103, 225))
        divider_pen.setWidthF(self.CENTER_DIVIDER_THICKNESS)
        divider_pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(divider_pen)
        half_w = self.CENTER_DIVIDER_W / 2.0
        center_x = self.width() / 2.0
        painter.drawLine(
            QPointF(center_x - half_w, self.CENTER_DIVIDER_Y),
            QPointF(center_x + half_w, self.CENTER_DIVIDER_Y),
        )
        painter.restore()

    def _paint_session_header(self, painter: QPainter) -> None:
        rect = self._session_bar_rect()
        font = QFont("Segoe UI")
        font.setPixelSize(8)
        font.setWeight(QFont.Weight.Medium)
        self._draw_tracked_text(
            painter, "RECENT SESSIONS", rect.left() + self.SESSION_HEADER_LEFT_INSET,
            rect.top() + self.SESSION_HEADER_BASELINE_OFFSET, font,
            QColor(201, 205, 202, 218), 2.2,
        )

        # View All belongs to the session header from the zero-session state
        # onward. Its empty-state tone exactly matches center TRANSCRIBER; when
        # real sessions exist it uses exactly the center-divider warm gold.
        # It remains live vector text with antialiasing rather than a scaled
        # raster, preserving the clean controlled edge language of the OS icons.
        view_font = QFont("Segoe UI")
        view_font.setPixelSize(8)
        view_font.setWeight(QFont.Weight.Normal)
        view_text = "View All  →"
        metrics = QFontMetricsF(view_font)
        view_w = self._tracked_text_width(
            metrics, view_text, self.SESSION_VIEW_ALL_TRACKING
        )
        # Hidden until there are more sessions than the three visible slots.
        # When shown, View All uses only the approved divider gold.
        if len(self._recent_sessions) > 3:
            self._draw_tracked_text(
                painter, view_text,
                rect.right() - self.SESSION_VIEW_ALL_RIGHT_INSET - view_w,
                rect.top() + self.SESSION_HEADER_BASELINE_OFFSET,
                view_font, self.SESSION_VIEW_ALL_ENABLED, self.SESSION_VIEW_ALL_TRACKING,
            )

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

    @staticmethod
    def _supported_brand_dpr(dpr: float) -> float | None:
        for candidate in (1.0, 1.25, 1.5, 1.75, 2.0):
            if abs(dpr - candidate) <= 0.001:
                return candidate
        return None

    def _brand_native_pixmap(self, logical_w: int, logical_h: int, dpr: float) -> QPixmap:
        supported = self._supported_brand_dpr(dpr)
        key_dpr = supported if supported is not None else round(dpr, 4)
        key = (logical_w, logical_h, key_dpr)
        cached = self._brand_native_cache.get(key)
        if cached is not None:
            return cached

        if supported is not None:
            bucket = f"{supported:.2f}".replace(".", "_")
            name = f"brand_variants/{bucket}/brand_{logical_w}x{logical_h}.png"
            pixmap = QPixmap(asset(name))
            if pixmap.isNull():
                raise RuntimeError(f"Brand native-DPI variant could not be loaded: {name}")
        else:
            # Fallback for an unusual monitor scale: downsample once from the
            # exact verified high-resolution master to the actual physical
            # target. Never enlarge the tiny 180x31 baseline asset.
            physical_w = max(1, self._round_physical_pixel(logical_w * dpr))
            physical_h = max(1, self._round_physical_pixel(logical_h * dpr))
            pixmap = self._brand_master.scaled(
                physical_w,
                physical_h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

        pixmap.setDevicePixelRatio(dpr)
        self._brand_native_cache[key] = pixmap
        return pixmap

    def _paint_brand_top_left(self, painter: QPainter) -> None:
        target = self._brand_target_rect()
        logical_w = int(round(target.width()))
        logical_h = int(round(target.height()))
        dpr = max(1.0, self.devicePixelRatioF())

        # OSBar 23 proved the native physical-pixel path is the clean path.
        # Use it at every responsive size, including the 180x31 small-window
        # baseline. The approved logical size, position, colors, spacing, and
        # artwork remain unchanged; only the raster resolution feeding Qt
        # changes to match the actual monitor DPR.
        pixmap = self._brand_native_pixmap(logical_w, logical_h, dpr)

        # The diagnostics proved y=18 maps to 22.5 physical pixels at the user's
        # measured 125% scaling. Snap only the paint origin to the nearest real
        # device pixel; the visual location changes by at most 0.4 logical px.
        x = self._round_physical_pixel(target.x() * dpr) / dpr
        y = self._round_physical_pixel(target.y() * dpr) / dpr
        painter.drawPixmap(QPointF(x, y), pixmap)

    @staticmethod
    def _physical_edge_metrics(rect: QRectF, dpr: float) -> dict[str, float]:
        left = rect.left() * dpr
        top = rect.top() * dpr
        right = rect.right() * dpr
        bottom = rect.bottom() * dpr
        return {
            "left": left,
            "top": top,
            "right": right,
            "bottom": bottom,
            "width": rect.width() * dpr,
            "height": rect.height() * dpr,
            "left_fraction": abs(left - round(left)),
            "top_fraction": abs(top - round(top)),
            "right_fraction": abs(right - round(right)),
            "bottom_fraction": abs(bottom - round(bottom)),
        }

    def _button_glyph_rect_for_diagnostics(self, button: WindowButton) -> QRectF:
        # Duplicate the current OSBar 18 paint math without changing it. This
        # method is read-only and exists only to compare the clean OS glyph path
        # against the slightly soft brand path on the same runtime/DPI.
        p = button._press_progress
        scale = 1.0 - (0.055 * p)
        down = 1.25 * p
        width = button._glyph_size.width() * scale
        height = button._glyph_size.height() * scale
        x = (button.width() - width) / 2.0 + button._glyph_offset.x()
        y = (button.height() - height) / 2.0 + button._glyph_offset.y() + down
        if button._snap_glyph_y_to_device:
            dpr = max(1.0, button.devicePixelRatioF())
            absolute_y = button.y() + y
            snapped_y = round(absolute_y * dpr) / dpr
            y += snapped_y - absolute_y
        return QRectF(button.x() + x, button.y() + y, width, height)

    def _log_render_diagnostics(self, reason: str) -> None:
        try:
            self._render_diag_counter += 1
            screen = self.screen() or QGuiApplication.primaryScreen()
            dpr = float(self.devicePixelRatioF())
            target = self._brand_target_rect()
            brand_phys = self._physical_edge_metrics(target, dpr)
            brand_path = asset("brand_top_left.png")
            brand_sha = hashlib.sha256(open(brand_path, "rb").read()).hexdigest()
            source_dpr = float(self._brand_top_left.devicePixelRatio())
            source_logical_w = self._brand_top_left.width() / max(0.0001, source_dpr)
            source_logical_h = self._brand_top_left.height() / max(0.0001, source_dpr)

            RENDER_LOG.info("=" * 88)
            RENDER_LOG.info(
                "sample=%s reason=%s window_state=max:%s full:%s active:%s",
                self._render_diag_counter,
                reason,
                self.isMaximized(),
                self.isFullScreen(),
                self.isActiveWindow(),
            )
            RENDER_LOG.info(
                "qt platform=%s rounding_policy=%s env QT_SCALE_FACTOR=%r QT_SCREEN_SCALE_FACTORS=%r "
                "QT_AUTO_SCREEN_SCALE_FACTOR=%r QT_ENABLE_HIGHDPI_SCALING=%r QT_SCALE_FACTOR_ROUNDING_POLICY=%r",
                QGuiApplication.platformName(),
                QGuiApplication.highDpiScaleFactorRoundingPolicy(),
                os.environ.get("QT_SCALE_FACTOR"),
                os.environ.get("QT_SCREEN_SCALE_FACTORS"),
                os.environ.get("QT_AUTO_SCREEN_SCALE_FACTOR"),
                os.environ.get("QT_ENABLE_HIGHDPI_SCALING"),
                os.environ.get("QT_SCALE_FACTOR_ROUNDING_POLICY"),
            )
            RENDER_LOG.info(
                "window logical_geometry=x:%s y:%s w:%s h:%s widget_dpr=%.6f physical_size≈%.3fx%.3f",
                self.x(), self.y(), self.width(), self.height(), dpr, self.width() * dpr, self.height() * dpr
            )
            if screen is not None:
                sg = screen.geometry()
                ag = screen.availableGeometry()
                RENDER_LOG.info(
                    "screen name=%r geometry=%sx%s@%s,%s available=%sx%s@%s,%s "
                    "screen_dpr=%.6f logical_dpi=%.6fx%.6f physical_dpi=%.6fx%.6f refresh=%.3f",
                    screen.name(),
                    sg.width(), sg.height(), sg.x(), sg.y(),
                    ag.width(), ag.height(), ag.x(), ag.y(),
                    float(screen.devicePixelRatio()),
                    float(screen.logicalDotsPerInchX()), float(screen.logicalDotsPerInchY()),
                    float(screen.physicalDotsPerInchX()), float(screen.physicalDotsPerInchY()),
                    float(screen.refreshRate()),
                )

            RENDER_LOG.info(
                "brand asset=%s sha256=%s pixmap_pixels=%sx%s pixmap_dpr=%.6f pixmap_logical≈%.3fx%.3f",
                brand_path, brand_sha, self._brand_top_left.width(), self._brand_top_left.height(),
                source_dpr, source_logical_w, source_logical_h
            )
            RENDER_LOG.info(
                "brand scale_factor=%.9f target_logical=x:%.6f y:%.6f w:%.6f h:%.6f "
                "target_physical≈x:%.6f y:%.6f w:%.6f h:%.6f",
                self._brand_scale_factor(), target.x(), target.y(), target.width(), target.height(),
                brand_phys["left"], brand_phys["top"], brand_phys["width"], brand_phys["height"]
            )
            logical_w = int(round(target.width()))
            logical_h = int(round(target.height()))
            native = self._brand_native_pixmap(logical_w, logical_h, dpr)
            RENDER_LOG.info(
                "brand render_mode=native_physical_all_sizes source_pixels=%sx%s pixmap_dpr=%.6f "
                "native_logical≈%.6fx%.6f snapped_origin≈x:%.6f y:%.6f",
                native.width(), native.height(), float(native.devicePixelRatio()),
                native.width() / max(1.0, float(native.devicePixelRatio())),
                native.height() / max(1.0, float(native.devicePixelRatio())),
                self._round_physical_pixel(target.x() * dpr) / dpr,
                self._round_physical_pixel(target.y() * dpr) / dpr,
            )

            RENDER_LOG.info(
                "brand physical_edge_fraction left=%.6f top=%.6f right=%.6f bottom=%.6f "
                "source_to_target_logical_scale=%.9fx%.9f source_to_target_physical_scale=%.9fx%.9f",
                brand_phys["left_fraction"], brand_phys["top_fraction"],
                brand_phys["right_fraction"], brand_phys["bottom_fraction"],
                target.width() / max(1.0, source_logical_w),
                target.height() / max(1.0, source_logical_h),
                brand_phys["width"] / max(1.0, self._brand_top_left.width()),
                brand_phys["height"] / max(1.0, self._brand_top_left.height()),
            )

            for label, button in (("minimize", self.min_btn), ("maximize_restore", self.max_btn), ("close", self.close_btn)):
                glyph = self._button_glyph_rect_for_diagnostics(button)
                glyph_phys = self._physical_edge_metrics(glyph, dpr)
                pix = button._default
                pix_dpr = float(pix.devicePixelRatio())
                pix_path = asset(button._default_name)
                pix_sha = hashlib.sha256(open(pix_path, "rb").read()).hexdigest()
                RENDER_LOG.info(
                    "os_%s asset=%s sha256=%s source_pixels=%sx%s source_dpr=%.6f "
                    "button_logical=x:%s y:%s w:%s h:%s glyph_logical=x:%.6f y:%.6f w:%.6f h:%.6f "
                    "glyph_physical≈x:%.6f y:%.6f w:%.6f h:%.6f edge_fraction=L%.6f T%.6f R%.6f B%.6f "
                    "source_to_target_physical_scale=%.9fx%.9f y_snap=%s",
                    label, pix_path, pix_sha, pix.width(), pix.height(), pix_dpr,
                    button.x(), button.y(), button.width(), button.height(),
                    glyph.x(), glyph.y(), glyph.width(), glyph.height(),
                    glyph_phys["left"], glyph_phys["top"], glyph_phys["width"], glyph_phys["height"],
                    glyph_phys["left_fraction"], glyph_phys["top_fraction"],
                    glyph_phys["right_fraction"], glyph_phys["bottom_fraction"],
                    glyph_phys["width"] / max(1.0, pix.width()),
                    glyph_phys["height"] / max(1.0, pix.height()),
                    button._snap_glyph_y_to_device,
                )
            for handler in RENDER_LOG.handlers:
                try:
                    handler.flush()
                except Exception:
                    pass
        except Exception:
            LOG.exception("Could not record render diagnostics")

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
            self._paint_tpage(painter)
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
        self._paint_tpage(painter)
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
        self._log_render_diagnostics("show")

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "min_btn"):
            self._position_window_controls()
        if hasattr(self, "_mic_button"):
            self._position_mic_button()
        self.update()
        if hasattr(self, "_render_diag_counter"):
            self._log_render_diagnostics("resize")

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if hasattr(self, "min_btn"):
            self._position_window_controls()
            self._sync_maximize_asset()
            self._apply_native_corner_preference()
            self.update()
        if hasattr(self, "_render_diag_counter"):
            self._log_render_diagnostics(f"change:{event.type()}")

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

    def _open_media_browser(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Select media",
            "",
            "Media files (*.*)",
        )
        if paths:
            self._accept_media_paths(paths, source="browser")

    def _accept_media_paths(self, paths: list[str], *, source: str) -> None:
        files = [os.path.abspath(path) for path in paths if os.path.isfile(path)]
        if not files:
            return
        # Transcription currently has one Source slot. Keep the latest selected file.
        self._selected_media_paths = [files[-1]]
        self._tpage_save_dir = os.path.dirname(self._selected_media_paths[-1])
        LOG.info("CHECKPOINT SOURCE_SELECTED source=%s path=%s", source, self._selected_media_paths[-1])
        LOG.info("CHECKPOINT SOURCE_VALIDATED path=%s", self._selected_media_paths[-1])
        LOG.info("CHECKPOINT SAVE_TO_SET path=%s", self._tpage_save_dir)
        self.update()

    def _transcription_controls_locked(self) -> bool:
        return bool(self._transcribe_worker and self._transcribe_worker.isRunning())

    def _choose_transcription_source(self) -> None:
        if self._transcription_controls_locked():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Select transcription source", "", "Media files (*.*)")
        if path:
            self._selected_media_paths = [os.path.abspath(path)]
            self._tpage_save_dir = os.path.dirname(self._selected_media_paths[-1])
            LOG.info("CHECKPOINT SOURCE_SELECTED source=browser path=%s", self._selected_media_paths[-1])
            LOG.info("CHECKPOINT SOURCE_VALIDATED path=%s", self._selected_media_paths[-1])
            LOG.info("CHECKPOINT SAVE_TO_SET path=%s", self._tpage_save_dir)
            self.update(self._outline_section_rects()["source"].united(self._outline_section_rects()["output"]).toAlignedRect())

    def _choose_transcription_save_to(self) -> None:
        if self._transcription_controls_locked():
            return
        path = QFileDialog.getExistingDirectory(self, "Save transcription to", self._tpage_save_dir or "")
        if path:
            self._tpage_save_dir = os.path.abspath(path)
            LOG.info("Transcription save directory selected: %s", self._tpage_save_dir)
            self.update(self._outline_section_rects()["output"].toAlignedRect())

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        mime = event.mimeData()
        if self._point_in_function_bar(event.position()) and mime.hasUrls():
            paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
            if any(os.path.isfile(path) for path in paths):
                event.acceptProposedAction()
                return
        event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:  # noqa: N802
        mime = event.mimeData()
        if self._point_in_function_bar(event.position()) and mime.hasUrls():
            paths = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
            if any(os.path.isfile(path) for path in paths):
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        on_function_bar = self._point_in_function_bar(event.position())
        if not on_function_bar:
            event.ignore()
            return
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.isLocalFile() and os.path.isfile(url.toLocalFile())
        ]
        if paths:
            self._accept_media_paths(paths, source="drop")
            self._open_transcription_landing()
            event.acceptProposedAction()
            return
        event.ignore()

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

        # Tpage 4: the expanded landing workspace is an interactive application
        # surface, never a window-drag target. Previously a tab press fell through
        # to the global drag handler; the release then routed the tab but returned
        # before clearing _drag_global/_drag_window, leaving the mouse effectively
        # latched to the window. Consume landing presses before resize/window drag.
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._landing_open
            and self._landing_progress >= 0.999
            and self._landing_rect().contains(event.position())
        ):
            self._drag_global = None
            self._drag_window = None
            # Tabs 4: arm tactile feedback only when the press begins inside an
            # actual tab. Presses elsewhere in the landing remain simply consumed.
            rects = self._outline_section_rects()
            self._tab_pressed_key = next(
                (key for key in ("tab_1", "tab_2", "tab_3", "tab_4")
                 if rects[key].contains(event.position())),
                None,
            )
            self._tab_press_origin_key = self._tab_pressed_key
            self._tab_press_armed = self._tab_pressed_key is not None
            if self._tab_press_armed:
                self.update(rects[self._tab_pressed_key].toAlignedRect())
            event.accept()
            return

        if event.button() == Qt.MouseButton.LeftButton and not (
            self.isMaximized() or self.isFullScreen()
        ):
            edges = self._resize_edges_at(event.position())
            if edges:
                # Use Echo's own aspect-locked resize rather than the native
                # free-form loop, which allowed the background to distort.
                self._manual_resize_edges = edges
                self._resize_start_global = event.globalPosition()
                self._resize_start_geometry = self.geometry()
                event.accept()
                return

            # FBF 7: every non-interactive part of the Echo surface is a window-drag
            # surface, not only the title zone. Child controls (Mic and OS buttons)
            # receive their own mouse events, while edge hits above still retain resize.
            self._drag_global = event.globalPosition()
            self._drag_window = self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._tab_press_armed:
            rects = self._outline_section_rects()
            origin_key = self._tab_press_origin_key
            if origin_key is not None:
                inside = rects[origin_key].contains(event.position())
                next_key = origin_key if inside else None
                if next_key != self._tab_pressed_key:
                    self._tab_pressed_key = next_key
                    self.update(rects[origin_key].toAlignedRect())
            event.accept()
            return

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
            # Defensive release cleanup: no landing-page interaction may leave
            # a stale window-drag latch behind.
            self._drag_global = None
            self._drag_window = None
            pressed_key = self._tab_pressed_key
            origin_key = self._tab_press_origin_key
            self._tab_pressed_key = None
            self._tab_press_origin_key = None
            self._tab_press_armed = False
            if origin_key is not None:
                self.update(self._outline_section_rects()[origin_key].toAlignedRect())
                # A tab click activates only when press and release occur on the
                # same tab, matching the tactile behavior of a real button.
                if pressed_key == origin_key and self._handle_tpage_click(event.position()):
                    event.accept()
                    return
                event.accept()
                return
            if self._handle_tpage_click(event.position()):
                event.accept()
                return

        if event.button() == Qt.MouseButton.LeftButton and self._function_press_armed:
            activate = self._point_in_function_bar(event.position())
            self._function_pressed = False
            self._function_press_armed = False
            self.update(self._function_bar_rect().toAlignedRect())
            event.accept()
            # Landing 1: preserve the approved tactile press, then expand the
            # function surface into the blank replacement workspace.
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


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Echo Transcriber")
    app.setApplicationDisplayName("Echo Transcriber")
    app.setOrganizationName("Echo")
    app.setWindowIcon(QIcon(asset("app_icon.png")))

    window = EchoWindow()
    app.installEventFilter(window)
    window.show()
    LOG.info("Echo window shown")
    return app.exec()
