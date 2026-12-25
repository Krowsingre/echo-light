from __future__ import annotations

import logging
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QEvent, QEasingCurve, QPointF, QRectF, Qt, QThread, QTimer, QUrl, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QFontMetricsF, QIcon, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QDialogButtonBox

from .app import EchoWindow, TranscriptionWorker, GlassPanelSurface
from . import APP_VERSION
from .assets import asset
from .light_file_browser import EchoLightFileBrowser, documents_dir
from .light_model import MODEL_REPO, find_local_model

LOG = logging.getLogger("echo.light")

AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma"}
VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".mpeg", ".mpg", ".ts"}

MEDIA_EXTENSIONS = {
    ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma",
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".mpeg", ".mpg", ".ts",
}


class MediaValidationWorker(QThread):
    verified = pyqtSignal(str, float)
    incompatible = pyqtSignal(str, str)

    def __init__(self, path: str, parent=None) -> None:
        super().__init__(parent)
        self.path = path

    def run(self) -> None:
        try:
            import av
            with av.open(self.path) as container:
                audio = [s for s in container.streams if s.type == "audio"]
                if not audio:
                    self.incompatible.emit(self.path, "This media file contains no usable audio stream.")
                    return
                duration = float(container.duration / av.time_base) if container.duration else 0.0
            self.verified.emit(self.path, duration)
        except Exception as exc:
            LOG.exception("MEDIA_VERIFY_FAILED path=%s", self.path)
            self.incompatible.emit(self.path, f"The media file was incompatible: {exc}")


class EchoLightWindow(EchoWindow):
    UBAR_SECONDARY_TEXT = "OR CLICK HERE TO BROWSE"

    """Condensed Echo shell. Heavy work remains outside the GUI thread."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Echo Light")
        # The Function Bar is painted, not a child widget, so the window itself must
        # accept drops or Qt never delivers dragEnterEvent/dropEvent to the drag gate.
        self.setAcceptDrops(True)
        # Echo Light currently treats the approved default window as its minimum.
        self.setMinimumSize(self.INITIAL_W, self.INITIAL_H)
        self._landing_open = False
        self._landing_progress = 0.0
        self._light_state = "idle"  # idle, verifying, fast, message
        # Activity Bar is a permanent container. Views are contextual and mutually exclusive.
        self._activity_view = "history"
        self._activity_expanded = False
        self._activity_message = ""  # one transient message only; never navigable history
        self._activity_return_view = "history"
        self._activity_anim_offset = 0.0
        self._activity_anim_direction = 0
        self._activity_previous_view: str | None = None
        self._activity_anim_timer = QTimer(self)
        self._activity_anim_timer.setInterval(16)
        self._activity_anim_timer.timeout.connect(self._advance_activity_animation)
        self._terminate_confirmation_pending = False
        self._termination_confirmation_kind: str | None = None
        self._terminate_button_pressed = False
        self._activity_pointer_pos: QPointF | None = None
        self._history_button_pressed_path: str | None = None
        self._light_message = ""
        self._light_source = ""
        self._light_output_dir = ""
        # Folder of the job still in progress. Empty once that job has delivered
        # its output or ended, so emergency exit can never discard a finished job.
        self._active_output_dir = ""
        self._light_progress = 0.0
        self._light_started = False
        self._completion_ready = False
        self._history_scroll_index = 0
        self._cancel_requested = False
        self._validation_worker: MediaValidationWorker | None = None
        self._validation_cancel_requested = False
        # Light owns a file-browser-only Landing surface.
        # The browser is created when expansion begins, never at application launch.
        self._light_file_browser: EchoLightFileBrowser | None = None
        # The experimental embedded IExplorerBrowser path is intentionally parked.
        self._message_outside_press_global: QPointF | None = None
        self._landing_outside_press_global: QPointF | None = None
        # The browser prepares during expansion but is revealed only
        # after the approved Landing animation reaches its final state.
        self._landing_anim.finished.connect(self._light_landing_animation_finished)
        self._esc_count = 0
        self._esc_last = 0.0
        self._pending_close = False
        self._discard_on_finish = False
        self._history_root = documents_dir() / "Echo Light"
        self._storage_error = ""
        try:
            self._history_root.mkdir(parents=True, exist_ok=True)
        except OSError:
            # Launch must not stop here: show a message once the window is ready.
            LOG.exception("HISTORY_ROOT_CREATE_FAILED path=%s", self._history_root)
            self._storage_error = "Echo Light cannot save to your Documents folder. Check that it is available, then restart Echo Light."
        self._refresh_light_history()
        # Activity Bar uses the exact Function Bar glass material. The renderer is stateless,
        # so sharing it preserves identical compositing without applying opacity to text/controls.
        # Activity Bar keeps the Function Bar material family/opacity, but uses
        # the approved gentler inverse vertical progression.
        self._session_surface = GlassPanelSurface(
            (
                (0.00, (29, 33, 33, 225)),
                (0.22, (27, 32, 32, 232)),
                (0.48, (31, 37, 37, 240)),
                (0.72, (39, 46, 46, 248)),
                (1.00, (52, 59, 59, 255)),
            ),
            (
                (0.00, (33, 40, 40, 145)),
                (0.35, (46, 54, 53, 160)),
                (0.70, (65, 73, 72, 180)),
                (1.00, (88, 97, 95, 198)),
            ),
        )
        LOG.info("ECHO_LIGHT initialized version=%s output_root=%s", APP_VERSION, self._history_root)
        if self._storage_error:
            self._add_activity_message(self._storage_error, activate=True)

    def _light_scale(self) -> float:
        return max(1.0, min(1.32, min(self.width()/self.INITIAL_W, self.height()/self.INITIAL_H)))

    def _function_bar_rect(self) -> QRectF:
        scale = self._light_scale()
        w = self.FUNCTION_BAR_W * scale
        h = self.FUNCTION_BAR_H * scale
        top = self.FUNCTION_BAR_TOP * scale
        return QRectF((self.width()-w)/2.0, top, w, h)

    def _landing_rect(self) -> QRectF:
        # Landing keeps the same responsive top edge as the Function Bar it grows from.
        margin = self.width() * self.LANDING_SHELL_MARGIN_RATIO
        top = self._function_bar_rect().top()
        return QRectF(margin, top, max(1.0, self.width()-(2.0*margin)), max(1.0, self.height()-top-margin))

    def _paint_ubar_prompt(self, painter: QPainter) -> None:
        normal_primary = self.UBAR_PRIMARY_TEXT
        normal_secondary = self.UBAR_SECONDARY_TEXT
        try:
            if self._light_state == "fast" and self._transcribe_worker and self._transcribe_worker.isRunning():
                self.UBAR_PRIMARY_TEXT = "TRANSCRIBING • CLICK MIC TO CANCEL"
                self.UBAR_SECONDARY_TEXT = "VERIFY TRANSCRIPT BEFORE USE"
            elif self._light_state == "live":
                self.UBAR_PRIMARY_TEXT = "RECORDING • CLICK MIC TO STOP"
                self.UBAR_SECONDARY_TEXT = "VERIFY TRANSCRIPT BEFORE USE"
            super()._paint_ubar_prompt(painter)
        finally:
            self.UBAR_PRIMARY_TEXT = normal_primary
            self.UBAR_SECONDARY_TEXT = normal_secondary

    # ---------- history / storage ----------
    def _refresh_light_history(self) -> None:
        sessions = []
        try:
            for folder in sorted(self._history_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if not folder.is_dir():
                    continue
                transcripts = list(folder.glob("*.txt")) + list(folder.glob("*.srt")) + list(folder.glob("*.vtt"))
                if transcripts:
                    sessions.append(str(folder))
        except Exception:
            LOG.exception("HISTORY_RECONCILE_FAILED")
        self._recent_sessions = sessions[:50]

    @staticmethod
    def _safe_source_name(path: str) -> str:
        # Preserve the original media extension in new session folder names so
        # History can identify the source format without a separate icon/column.
        name = Path(path).name.strip() or "source"
        for ch in '<>:"/\\|?*':
            name = name.replace(ch, "_")
        return name[:90].rstrip(" .") or "source"

    def _new_fast_output_dir(self, media: str) -> str:
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        folder = self._history_root / f"{stamp} ({self._safe_source_name(media)})"
        suffix = 2
        candidate = folder
        while candidate.exists():
            candidate = Path(f"{folder} [{suffix}]")
            suffix += 1
        candidate.mkdir(parents=True, exist_ok=False)
        return str(candidate)

    # ---------- Function Bar / Fast transcription ----------
    def _ensure_light_file_browser(self) -> None:
        """Create Echo Light's filesystem-backed browser when expansion begins."""
        if self._light_file_browser is not None:
            return
        browser = EchoLightFileBrowser(self)
        browser.fileChosen.connect(self._light_browser_selected)
        browser.cancelRequested.connect(self._close_light_landing)
        self._light_file_browser = browser
        self._layout_light_file_browser()
        browser.hide()
        LOG.info("LIGHT_ECHO_BROWSER_PREPARED_DURING_EXPAND")

    def _layout_light_file_browser(self) -> None:
        browser = self._light_file_browser
        if browser is None:
            return
        # Preserve the approved rounded Landing frame. The browser is inset content,
        # never a replacement for the Landing's outer geometry.
        r = self._landing_rect().adjusted(14.0, 14.0, -14.0, -14.0)
        browser.setGeometry(r.toAlignedRect())

    def _light_browser_selected(self, path: str) -> None:
        if not path:
            return
        self._close_light_landing()
        self._accept_media_paths([path], source="landing-browser")

    def _open_transcription_landing(self) -> None:
        """Expand Function Bar into Echo Light's file-browser-only Landing."""
        if self._transcribe_worker and self._transcribe_worker.isRunning():
            return
        if self._validation_worker and self._validation_worker.isRunning():
            return
        self._ensure_light_file_browser()
        self._landing_open = True
        self._function_pressed = False
        self._function_press_armed = False
        if self._light_file_browser is not None:
            self._light_file_browser.hide()
        self._animate_landing_to(1.0)
        LOG.info("LIGHT_ECHO_BROWSER_LANDING_EXPAND")

    def _light_landing_animation_finished(self) -> None:
        browser = self._light_file_browser
        if browser is None:
            return
        if self._landing_open and self._landing_progress >= 0.999:
            self._layout_light_file_browser()
            browser.show(); browser.raise_(); browser.setFocus()
            LOG.info("LIGHT_ECHO_BROWSER_REVEALED_AFTER_LANDING_ANIMATION")
        else:
            browser.hide()

    def _close_light_landing(self) -> None:
        if not self._landing_open and self._landing_progress <= 0.001:
            return
        self._landing_open = False
        if self._light_file_browser is not None:
            self._light_file_browser.hide()
        self._mic_button.setVisible(True)
        self._animate_landing_to(0.0)
        LOG.info("LIGHT_ECHO_BROWSER_LANDING_COLLAPSE")

    def _paint_tpage(self, painter: QPainter) -> None:
        """Echo Light has no full-Echo landing tabs or landing pages."""
        return

    def _set_landing_progress(self, value) -> None:
        super()._set_landing_progress(value)
        self._layout_light_file_browser()
        if self._light_file_browser is not None and self._landing_progress < 0.999:
            self._light_file_browser.hide()

    def _accept_media_paths(self, paths: list[str], *, source: str) -> None:
        if self._transcription_controls_locked() or (self._validation_worker and self._validation_worker.isRunning()):
            return
        files = [os.path.abspath(p) for p in paths if os.path.isfile(p) and Path(p).suffix.lower() in MEDIA_EXTENSIONS]
        if not files:
            return
        media = files[-1]
        self._selected_media_paths = [media]
        self._light_source = media
        self._light_state = "verifying"
        self._validation_cancel_requested = False
        self._activity_view = "status"
        self._activity_expanded = True
        self._light_message = "Verifying audio…"
        LOG.info("LIGHT_SOURCE_ACCEPTED source=%s path=%s", source, media)
        worker = MediaValidationWorker(media, self)
        self._validation_worker = worker
        worker.verified.connect(self._on_media_verified)
        worker.incompatible.connect(self._on_media_incompatible)
        worker.finished.connect(self._on_validation_finished)
        worker.start()
        self.update()

    def _on_validation_finished(self) -> None:
        self._validation_worker = None
        if self._validation_cancel_requested:
            self._validation_cancel_requested = False
            self._selected_media_paths = []
            self._light_source = ""
            self._light_state = "idle"
            self._activity_view = "history"
            self._activity_expanded = False
            self._transcribe_status = ""
            LOG.info("LIGHT_MEDIA_VERIFY_CANCELLED")
        if self._pending_close:
            self._pending_close = False
            QTimer.singleShot(0, self.close)
        self.update()

    def _on_media_incompatible(self, path: str, message: str) -> None:
        if self._validation_cancel_requested:
            return
        LOG.warning("LIGHT_MEDIA_EJECTED path=%s reason=%s", path, message)
        self._clear_termination_confirmation()
        self._selected_media_paths = []
        self._light_source = ""
        self._light_state = "message"
        self._add_activity_message(message, activate=True)
        self.update()

    def _on_media_verified(self, path: str, duration: float) -> None:
        if self._validation_cancel_requested:
            LOG.info("LIGHT_MEDIA_VERIFIED_IGNORED_AFTER_CANCEL path=%s", path)
            return
        LOG.info("LIGHT_MEDIA_VERIFIED path=%s duration=%.3f", path, duration)
        self._start_fast_transcription(path)

    def _start_fast_transcription(self, media: str) -> None:
        # Echo Light never lets the engine resolve a model name (that downloads in the
        # background and looks like a hang). The installer fetches the model once; if it
        # is not there, say so plainly instead of starting a job that cannot run.
        model_dir = find_local_model()
        if model_dir is None:
            LOG.error("LIGHT_MODEL_MISSING repo=%s", MODEL_REPO)
            self._light_state = "message"
            self._add_activity_message(
                "The Whisper Small speech model is not installed. Run install_windows.bat to download it, then try again.",
                activate=True,
            )
            self.update()
            return
        try:
            out = self._new_fast_output_dir(media)
        except Exception as exc:
            LOG.exception("LIGHT_OUTPUT_CREATE_FAILED")
            self._light_state = "message"
            self._add_activity_message(f"Could not create the Echo Light session folder: {exc}", activate=True)
            self.update()
            return
        self._light_output_dir = out
        self._active_output_dir = out
        self._tpage_save_dir = out
        self._light_state = "fast"
        self._activity_view = "status"
        self._activity_expanded = True
        self._light_progress = 0.0
        self._light_started = False
        self._completion_ready = False
        self._history_scroll_index = 0
        self._discard_on_finish = False
        self._cancel_requested = False
        self._transcribe_status = "Starting engine"
        # Echo Light Fast is fixed to the proven Small/Auto-Fast profile.
        worker = TranscriptionWorker(media, out, ("TXT", "SRT", "VTT"), language=None, model_name=str(model_dir), parent=self)
        self._transcribe_worker = worker
        worker.progress.connect(self._light_worker_progress)
        worker.status.connect(self._light_worker_status)
        worker.completed.connect(self._light_worker_complete)
        worker.failed.connect(self._light_worker_failed)
        worker.finished.connect(self._light_worker_finished)
        LOG.info("LIGHT_FAST_START source=%s output=%s", media, out)
        worker.start()
        self._mic_button.setActiveRed(True)
        self.update()

    def _light_worker_progress(self, percent: float, elapsed: float, processed: float) -> None:
        self._light_progress = float(percent)
        self._transcribe_elapsed = elapsed
        self._transcribe_processed = processed
        if percent > 0:
            self._light_started = True
        self.update()

    def _light_worker_status(self, message: str) -> None:
        self._transcribe_status = message
        self.update()

    def _light_worker_complete(self, output_dir: str) -> None:
        # Output is delivered: from here on this folder belongs to the user.
        self._active_output_dir = ""
        if self._discard_on_finish:
            self._delete_session_folder(output_dir)
            return
        self._clear_termination_confirmation()
        self._light_progress = 100.0
        self._light_state = "message"
        self._completion_ready = True
        self._activity_return_view = "history"
        self._activity_view = "message"
        self._activity_message = "Transcription complete."
        self._light_message = self._activity_message
        self._activity_expanded = True
        self._mic_button.setActiveRed(False)
        self._refresh_light_history()
        LOG.info("LIGHT_FAST_COMPLETE output=%s", output_dir)
        self.update()

    def _light_worker_failed(self, error: str) -> None:
        if self._cancel_requested:
            LOG.info("LIGHT_FAST_CANCEL_WORKER_EXIT_SUPPRESSED %s", error)
            return
        self._clear_termination_confirmation()
        self._completion_ready = False
        self._mic_button.setActiveRed(False)
        self._light_state = "message"
        if not self._session_has_output(self._light_output_dir):
            self._delete_session_folder(self._light_output_dir)
        self._add_activity_message(f"Transcription failed. {error}", activate=True)
        LOG.error("LIGHT_FAST_FAILED %s", error)
        self.update()

    def _light_worker_finished(self) -> None:
        self._active_output_dir = ""
        self._mic_button.setActiveRed(False)
        if self._discard_on_finish:
            self._delete_session_folder(self._light_output_dir)
            self._light_state = "idle"
            self._activity_view = "history"
            self._light_message = ""
            self._discard_on_finish = False
        elif self._light_state == "fast" and self._cancel_requested:
            # Intentional user cancellation is not a worker failure.
            partial = self._session_has_output(self._light_output_dir)
            self._completion_ready = False
            self._light_state = "message"
            self._add_activity_message("TRANSCRIPTION CANCELLED • NO FILE CREATED", activate=True)
            if partial:
                self._delete_session_folder(self._light_output_dir)
            else:
                self._delete_session_folder(self._light_output_dir)
            self._cancel_requested = False
        elif self._light_state == "fast":
            # The worker ended but never reported a result or an error.
            LOG.error("LIGHT_FAST_ENDED_WITHOUT_RESULT output=%s", self._light_output_dir)
            self._light_worker_failed("The transcription engine stopped unexpectedly. Please try again.")
        self._refresh_light_history()
        if self._pending_close:
            self._pending_close = False
            QTimer.singleShot(0, self.close)
        self.update()

    @staticmethod
    def _session_has_output(folder: str) -> bool:
        if not folder or not os.path.isdir(folder):
            return False
        return any(Path(folder).glob("*.txt")) or any(Path(folder).glob("*.srt")) or any(Path(folder).glob("*.vtt"))

    @staticmethod
    def _delete_session_folder(folder: str) -> None:
        if folder and os.path.isdir(folder):
            shutil.rmtree(folder, ignore_errors=True)

    def _request_stop(self) -> None:
        if self._transcribe_worker and self._transcribe_worker.isRunning():
            LOG.info("LIGHT_STOP_REQUESTED")
            self._cancel_requested = True
            self._transcribe_status = "Cancelling…"
            self._transcribe_worker.cancel()
            self.update()

    # ---------- MIC / STOP ----------
    def _open_live_transcription_landing(self) -> None:
        if self._transcribe_worker and self._transcribe_worker.isRunning():
            self._request_stop()
            return
        self._light_state = "message"
        self._add_activity_message("Live Transcription is not enabled in this build.", activate=True)
        self.update()

    # ---------- ESC / close semantics ----------
    def _request_termination_confirmation(self, *, closing: bool = False) -> None:
        active = bool((self._transcribe_worker and self._transcribe_worker.isRunning()) or (self._validation_worker and self._validation_worker.isRunning()))
        if not active and not closing:
            return
        kind = "app" if closing else "process"
        # Showing the prompt never schedules a close. _pending_close is set only
        # by _confirm_termination, after the user presses CONFIRM CLOSE.
        self._terminate_confirmation_pending = True
        self._termination_confirmation_kind = kind
        self._terminate_button_pressed = False
        message = (
            "Close Echo Light? Confirm below to close the application."
            if closing else
            "Terminate the active transcription? Confirm below to stop the process."
        )
        self._add_activity_message(message, activate=True)
        self._activity_expanded = True
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        LOG.info("LIGHT_TERMINATE_CONFIRMATION_REQUESTED kind=%s active=%s", kind, active)
        self.update()

    def _clear_termination_confirmation(self) -> None:
        """Drop a pending prompt whose job has just ended; there is nothing left to confirm."""
        if not self._terminate_confirmation_pending:
            return
        LOG.info("LIGHT_TERMINATE_CONFIRMATION_CLEARED kind=%s", self._termination_confirmation_kind)
        self._terminate_confirmation_pending = False
        self._termination_confirmation_kind = None
        self._terminate_button_pressed = False

    def _confirm_termination(self) -> None:
        if not self._terminate_confirmation_pending:
            return
        kind = self._termination_confirmation_kind
        self._terminate_confirmation_pending = False
        self._termination_confirmation_kind = None
        self._terminate_button_pressed = False
        LOG.info("LIGHT_TERMINATE_CONFIRMED kind=%s", kind)
        if kind == "app":
            if self._transcribe_worker and self._transcribe_worker.isRunning():
                self._pending_close = True
                self._request_stop()
            elif self._validation_worker and self._validation_worker.isRunning():
                self._pending_close = True
                self._validation_cancel_requested = True
                self._transcribe_status = "Cancelling verification…"
            else:
                self._pending_close = False
                QTimer.singleShot(0, self.close)
        else:
            if self._transcribe_worker and self._transcribe_worker.isRunning():
                self._request_stop()
            elif self._validation_worker and self._validation_worker.isRunning():
                self._validation_cancel_requested = True
                self._transcribe_status = "Cancelling verification…"
        self.update()
        self.update()

    def _hard_exit_light(self) -> None:
        """Emergency exit: never wait synchronously for workers or cleanup."""
        LOG.critical("LIGHT_TRIPLE_ESC_HARD_EXIT")
        # Only the unfinished folder of a job that is still running is discarded.
        # A completed (or already ended) job's folder is never touched here.
        discard = ""
        try:
            if self._transcribe_worker and self._transcribe_worker.isRunning():
                discard = self._active_output_dir
                self._discard_on_finish = True
                self._transcribe_worker.cancel()
        except Exception:
            LOG.exception("LIGHT_HARD_EXIT_CANCEL_FAILED")
        # Best-effort removal only. The emergency path must not block on a worker.
        if discard:
            try:
                LOG.critical("LIGHT_HARD_EXIT_DISCARD_ACTIVE folder=%s", discard)
                self._delete_session_folder(discard)
            except Exception:
                LOG.exception("LIGHT_HARD_EXIT_CLEANUP_FAILED")
        for handler in logging.getLogger().handlers:
            try:
                handler.flush()
            except Exception:
                pass
        os._exit(0)

    def _reset_escape_sequence(self) -> None:
        if (time.monotonic() - self._esc_last) > self.ESC_DOUBLE_TAP_SECONDS:
            self._esc_count = 0

    def _handle_escape_press(self, alt_active: bool) -> None:
        if self._landing_open or self._landing_progress > 0.001:
            self._close_light_landing()
            self._esc_count = 0
            self._esc_last = 0.0
            return
        now = time.monotonic()
        if (now - self._esc_last) > self.ESC_DOUBLE_TAP_SECONDS:
            self._esc_count = 0
        self._esc_last = now
        self._esc_count += 1
        QTimer.singleShot(int(self.ESC_DOUBLE_TAP_SECONDS * 1000) + 40, self._reset_escape_sequence)

        if self._esc_count >= 3:
            self._esc_count = 0
            self._hard_exit_light()
            return
        if self._esc_count == 2:
            self._request_termination_confirmation(closing=True)
            return
        # Single ESC is inert while idle. During Fast it requests process termination.
        if (self._transcribe_worker and self._transcribe_worker.isRunning()) or (self._validation_worker and self._validation_worker.isRunning()):
            self._request_termination_confirmation(closing=False)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        if (self._transcribe_worker and self._transcribe_worker.isRunning()) or (self._validation_worker and self._validation_worker.isRunning()):
            event.ignore()
            self._request_termination_confirmation(closing=True)
            return
        if self._terminate_confirmation_pending and self._termination_confirmation_kind == "app":
            self._terminate_confirmation_pending = False
            self._termination_confirmation_kind = None
        super().closeEvent(event)

    # ---------- drag gate ----------
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if self._point_in_function_bar(event.position()) and event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if any(os.path.isfile(p) and Path(p).suffix.lower() in MEDIA_EXTENSIONS for p in paths):
                event.acceptProposedAction(); return
        event.ignore()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event) -> None:  # noqa: N802
        if not self._point_in_function_bar(event.position()):
            event.ignore(); return
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        valid = [p for p in paths if os.path.isfile(p) and Path(p).suffix.lower() in MEDIA_EXTENSIONS]
        if not valid:
            event.ignore(); return
        self._accept_media_paths([valid[-1]], source="drop")
        event.acceptProposedAction()

    # ---------- Activity Bar ----------
    ACTIVITY_COLLAPSED_H = 34.0
    ACTIVITY_ACTIVE_H = 142.0

    def _add_activity_message(self, message: str, *, activate: bool = False) -> None:
        """Show exactly one transient message. A new message replaces the old one."""
        message = " ".join(str(message).strip().split()).upper()
        if not message:
            return
        if self._activity_view != "message":
            self._activity_return_view = self._activity_view
        # This message replaces the completion message, so its OPEN FOLDER action is gone too.
        self._completion_ready = False
        self._activity_message = message
        self._light_message = message
        if activate:
            self._activity_view = "message"
            self._activity_expanded = True
        LOG.info("LIGHT_ACTIVITY_MESSAGE message=%s", message)
        self.update()

    def _dismiss_activity_message(self) -> None:
        if self._terminate_confirmation_pending:
            return
        self._activity_message = ""
        self._light_message = ""
        views = self._available_activity_views()
        preferred = self._activity_return_view
        self._activity_view = preferred if preferred in views else ("status" if "status" in views else "history")
        self._activity_expanded = bool(self._activity_view == "status" and self._light_state in {"verifying", "fast"})
        self.update()

    def _cancel_confirmation(self) -> None:
        if not self._terminate_confirmation_pending:
            return
        LOG.info("LIGHT_TERMINATE_CONFIRMATION_CANCELLED kind=%s", self._termination_confirmation_kind)
        self._terminate_confirmation_pending = False
        self._termination_confirmation_kind = None
        self._pending_close = False
        self._activity_message = ""
        self._light_message = ""
        views = self._available_activity_views()
        preferred = self._activity_return_view
        self._activity_view = preferred if preferred in views else ("status" if "status" in views else "history")
        self._activity_expanded = bool(self._activity_view == "status" and self._light_state in {"verifying", "fast"})
        self.update()

    def _available_activity_views(self) -> list[str]:
        views = ["history"]
        if self._light_state in {"verifying", "fast"}:
            views.append("status")
        return views

    def _normalize_activity_view(self) -> None:
        # A transient message is presentation state, not part of the navigable view list.
        if self._activity_view == "message" and self._activity_message:
            return
        views = self._available_activity_views()
        if self._activity_view not in views:
            self._activity_view = "status" if "status" in views else "history"

    def _cycle_activity_view(self, direction: int) -> None:
        views = self._available_activity_views()
        self._normalize_activity_view()
        if len(views) <= 1 or self._activity_anim_timer.isActive():
            return
        idx = views.index(self._activity_view)
        self._activity_previous_view = self._activity_view
        self._activity_view = views[(idx + direction) % len(views)]
        self._activity_anim_direction = 1 if direction > 0 else -1
        self._activity_anim_offset = float(self._activity_anim_direction * 20)
        self._activity_anim_timer.start()
        LOG.info("LIGHT_ACTIVITY_VIEW view=%s", self._activity_view)
        self.update()

    def _advance_activity_animation(self) -> None:
        self._activity_anim_offset *= 0.62
        if abs(self._activity_anim_offset) < 0.6:
            self._activity_anim_offset = 0.0
            self._activity_anim_timer.stop()
            self._activity_previous_view = None
        self.update()

    def _message_activity_height(self) -> float:
        # Message instances size to their actual content instead of inheriting the
        # taller Status/History workspace. The collapsed bar geometry is untouched.
        content_w = max(80.0, self._session_bar_rect(self.ACTIVITY_COLLAPSED_H).width() - 54.0)
        font = QFont("Segoe UI")
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.Normal)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.45)
        metrics = QFontMetricsF(font)
        bounds = metrics.boundingRect(QRectF(0, 0, content_w, 500), Qt.TextFlag.TextWordWrap, self._activity_message or " ")
        message_h = max(18.0, bounds.height())
        # 6 px top body padding + message + balanced 12 px gap around an action.
        if self._completion_ready:
            return max(86.0, self.ACTIVITY_COLLAPSED_H + 6.0 + message_h + 12.0 + 22.0 + 12.0)
        if self._terminate_confirmation_pending:
            return max(86.0, self.ACTIVITY_COLLAPSED_H + 6.0 + message_h + 12.0 + 22.0 + 12.0)
        return max(64.0, self.ACTIVITY_COLLAPSED_H + 6.0 + message_h + 12.0)

    def _session_bar_rect(self, height: float | None = None) -> QRectF:
        scale = self._light_scale()
        if height is None:
            if not self._activity_expanded:
                height = self.ACTIVITY_COLLAPSED_H
            elif self._activity_view == "message":
                height = self._message_activity_height()
            elif self._activity_view == "history":
                count = min(5, max(1, len(self._recent_sessions)))
                height = self.ACTIVITY_COLLAPSED_H + 4.0 + (count * 34.0) + 4.0
            else:
                height = self.ACTIVITY_ACTIVE_H
        # Activity Bar width is locked for every view, including expanded History.
        # History expands vertically only.
        w = min(self.SESSION_BAR_W * scale, self.width() - 48.0)
        top = self.SESSION_BAR_TOP * scale
        return QRectF((self.width()-w)/2.0, top, w, float(height)*scale)

    def _activity_up_rect(self, rect: QRectF) -> QRectF:
        return QRectF(rect.left()+12, rect.top()+6, 18, 11)

    def _activity_down_rect(self, rect: QRectF) -> QRectF:
        return QRectF(rect.left()+12, rect.top()+16, 18, 11)

    def _activity_expand_rect(self, rect: QRectF) -> QRectF:
        return QRectF(rect.right()-34, rect.top()+5, 22, 24)

    @staticmethod
    def _paint_chevron(painter: QPainter, rect: QRectF, *, up: bool, enabled: bool = True) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(184,158,103,220 if enabled else 62)
        pen = QPen(color, 1.45)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        cx, cy = rect.center().x(), rect.center().y()
        hw, hh = min(5.0, rect.width()/3.0), 2.7
        if up:
            painter.drawLine(QPointF(cx-hw, cy+hh), QPointF(cx, cy-hh))
            painter.drawLine(QPointF(cx, cy-hh), QPointF(cx+hw, cy+hh))
        else:
            painter.drawLine(QPointF(cx-hw, cy-hh), QPointF(cx, cy+hh))
            painter.drawLine(QPointF(cx, cy+hh), QPointF(cx+hw, cy-hh))
        painter.restore()

    def _history_items(self) -> list[tuple[str, str, str, str, str]]:
        self._refresh_light_history()
        items = []
        for raw in self._recent_sessions:
            folder = Path(raw)
            name = folder.name
            stamp = name[:19]
            try:
                # History intentionally shows the date only.
                shown = datetime.strptime(stamp, "%Y-%m-%d %H-%M-%S").strftime("%Y-%m-%d")
            except ValueError:
                shown = stamp[:10]
            kind = "LIVE" if name.lower().endswith("(live)") else "FAST"
            source = name[20:].strip() if len(name) > 20 else name
            if source.startswith("(") and source.endswith(")"):
                source = source[1:-1]
            source = (source or "Transcription").upper()
            formats = []
            for ext in ("txt", "srt", "vtt"):
                if any(folder.glob(f"*.{ext}")):
                    formats.append(ext.upper())
            fmt = "/".join(formats) if formats else "TRANSCRIPT"
            items.append((source, shown, fmt, kind, raw))
        return items

    def _history_row_rects(self, rect: QRectF) -> list[tuple[QRectF, str]]:
        if not self._activity_expanded or self._activity_view != "history":
            return []
        body = rect.adjusted(38, 40, -16, -12)
        items = self._history_items()
        max_start = max(0, len(items) - 5)
        self._history_scroll_index = max(0, min(self._history_scroll_index, max_start))
        rows = []
        for index, item in enumerate(items[self._history_scroll_index:self._history_scroll_index + 5]):
            row = QRectF(rect.left(), body.top() + index * 34, rect.width(), 32)
            scale_w = row.width() / 360.0
            gap = 10.0 * scale_w
            widths = [70.0, 72.0, 74.0, 36.0]
            x = row.left() + gap
            for width in widths:
                x += width * scale_w + gap
            open_rect = QRectF(x, row.top()+5, 48.0*scale_w, 22.0)
            rows.append((open_rect, item[4]))
        return rows

    @staticmethod
    def _open_history_location(path: str) -> None:
        if path and os.path.isdir(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _paint_session_bar(self, painter: QPainter) -> None:
        """Paint Activity Bar unless the expanded Function Bar owns that layer."""
        if getattr(self, "_landing_progress", 0.0) > 0.001:
            return
        self._normalize_activity_view()
        rect=self._session_bar_rect()
        self._session_surface.paint(painter, rect, self.SESSION_BAR_RADIUS)
        painter.save(); painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        views=self._available_activity_views()
        cycle_enabled = (len(views)>1 or (self._activity_view == "message" and bool(self._activity_message))) and not self._terminate_confirmation_pending
        history_has_content = bool(self._recent_sessions)
        current_has_content = (self._activity_view == "status") or (self._activity_view == "message" and bool(self._activity_message)) or history_has_content
        expand_enabled = current_has_content and not self._terminate_confirmation_pending
        self._paint_chevron(painter, self._activity_up_rect(rect), up=True, enabled=cycle_enabled)
        self._paint_chevron(painter, self._activity_down_rect(rect), up=False, enabled=cycle_enabled)
        self._paint_chevron(painter, self._activity_expand_rect(rect), up=self._activity_expanded, enabled=expand_enabled)

        # Activity headers exactly inherit the Function Bar primary typography.
        header_font=QFont("Segoe UI")
        header_font.setPixelSize(11)
        header_font.setWeight(QFont.Weight.Normal)
        header_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,1.45)
        painter.setFont(header_font); painter.setPen(self.UBAR_PRIMARY_COLOR)
        label_rect=QRectF(rect.left()+38,rect.top()+5,rect.width()-82,22)
        if self._activity_previous_view and self._activity_anim_timer.isActive():
            travel=22.0
            frac=min(1.0, abs(self._activity_anim_offset)/20.0)
            old_rect=QRectF(label_rect)
            old_rect.translate(0, -self._activity_anim_direction * travel * (1.0-frac))
            painter.setPen(QColor(self.UBAR_PRIMARY_COLOR.red(), self.UBAR_PRIMARY_COLOR.green(), self.UBAR_PRIMARY_COLOR.blue(), int(self.UBAR_PRIMARY_COLOR.alpha()*frac)))
            painter.drawText(old_rect, Qt.AlignmentFlag.AlignHCenter|Qt.AlignmentFlag.AlignVCenter, self._activity_previous_view.upper())
            new_rect=QRectF(label_rect)
            new_rect.translate(0, self._activity_anim_offset)
            painter.setPen(QColor(self.UBAR_PRIMARY_COLOR.red(), self.UBAR_PRIMARY_COLOR.green(), self.UBAR_PRIMARY_COLOR.blue(), int(self.UBAR_PRIMARY_COLOR.alpha()*(1.0-frac))))
            painter.drawText(new_rect, Qt.AlignmentFlag.AlignHCenter|Qt.AlignmentFlag.AlignVCenter, self._activity_view.upper())
        else:
            header_color = self.UBAR_PRIMARY_COLOR
            if self._activity_view == "history" and not history_has_content:
                header_color = self.UBAR_SECONDARY_COLOR
            painter.setPen(header_color)
            painter.drawText(label_rect, Qt.AlignmentFlag.AlignHCenter|Qt.AlignmentFlag.AlignVCenter, self._activity_view.upper())

        if self._activity_expanded:
            # Expanded-only zoning. The approved collapsed Activity Bar is unchanged.
            zone_y = rect.top() + self.ACTIVITY_COLLAPSED_H
            painter.fillRect(QRectF(rect.left()+1, zone_y, rect.width()-2, rect.bottom()-zone_y-1), QColor(0,0,0,18))
            painter.setPen(QPen(QColor(255,255,255,22), 1.0))
            painter.drawLine(QPointF(rect.left()+10, zone_y), QPointF(rect.right()-10, zone_y))
            body=rect.adjusted(38,40,-16,-12)
            body.translate(0,self._activity_anim_offset)
            content_font = QFont("Segoe UI")
            content_font.setPixelSize(9)
            content_font.setWeight(QFont.Weight.Normal)
            content_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,1.2)
            painter.setFont(content_font); painter.setPen(self.UBAR_SECONDARY_COLOR)
            if self._activity_view=="history":
                items = self._history_items()
                if not items:
                    painter.drawText(body, Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft, "No transcription history")
                else:
                    visible = items[self._history_scroll_index:self._history_scroll_index + 5]
                    history_font = QFont("Segoe UI")
                    history_font.setPixelSize(9)
                    history_font.setWeight(QFont.Weight.Normal)
                    history_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
                    painter.setFont(history_font); painter.setPen(self.UBAR_PRIMARY_COLOR)
                    for i, (source, shown, fmt, kind, _raw) in enumerate(visible):
                        # Locked row: NAME | DATE | TRANSCRIPTION FORMAT | TRANSCRIPTION TYPE | OPEN.
                        # Five allocated columns with the same P at all six widget boundaries.
                        row = QRectF(rect.left(), body.top() + i*34, rect.width(), 32)
                        metrics = QFontMetricsF(history_font)

                        # At the locked 360px logical Activity width:
                        # columns = 70+72+74+36+48 = 300; six P=10 gaps = 60.
                        # The left inset, every inter-section gap, and right inset are identical.
                        base_width = 360.0
                        scale_w = row.width() / base_width
                        gap = 10.0 * scale_w
                        source_w = 70.0 * scale_w
                        date_w = 72.0 * scale_w
                        format_w = 74.0 * scale_w
                        mode_w = 36.0 * scale_w
                        open_w = 48.0 * scale_w

                        x = row.left() + gap
                        source_rect = QRectF(x, row.top(), source_w, row.height()); x = source_rect.right() + gap
                        date_rect = QRectF(x, row.top(), date_w, row.height()); x = date_rect.right() + gap
                        format_rect = QRectF(x, row.top(), format_w, row.height()); x = format_rect.right() + gap
                        mode_rect = QRectF(x, row.top(), mode_w, row.height()); x = mode_rect.right() + gap
                        open_rect = QRectF(x, row.top()+5, open_w, 22.0)

                        painter.setPen(self.UBAR_PRIMARY_COLOR)
                        source_text = metrics.elidedText(source, Qt.TextElideMode.ElideRight, max(0, int(source_rect.width())))
                        painter.drawText(source_rect, Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter, source_text)
                        painter.drawText(date_rect, Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter, shown)
                        painter.drawText(format_rect, Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter, fmt)
                        painter.drawText(mode_rect, Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter, kind)
                        self._paint_activity_button(
                            painter, open_rect, "OPEN", radius=4, border_alpha=150,
                            pressed=self._history_button_pressed_path == _raw,
                        )
                    if len(items) > 5:
                        track = QRectF(rect.right()-8, body.top(), 2, min(body.height(), 5*34))
                        painter.fillRect(track, QColor(255,255,255,24))
                        thumb_h = max(18.0, track.height() * 5.0 / len(items))
                        max_start = max(1, len(items)-5)
                        y = track.top() + (track.height()-thumb_h) * (self._history_scroll_index/max_start)
                        painter.fillRect(QRectF(track.left(), y, track.width(), thumb_h), QColor(184,158,103,150))
            elif self._activity_view=="message":
                # Match OR CLICK HERE TO BROWSE: Segoe UI, 9px, normal,
                # absolute 1.2px tracking, with the same Qt kerning behavior.
                message_font = QFont("Segoe UI")
                message_font.setPixelSize(9)
                message_font.setWeight(QFont.Weight.Normal)
                message_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
                message_font.setKerning(True)
                painter.setFont(message_font); painter.setPen(self.UBAR_PRIMARY_COLOR)
                painter.drawText(body, Qt.AlignmentFlag.AlignHCenter|Qt.AlignmentFlag.AlignTop|Qt.TextFlag.TextWordWrap, self._activity_message)
                if self._completion_ready and not self._terminate_confirmation_pending:
                    button = self._completion_button_rect(rect)
                    painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(QColor(184,158,103,235))
                    painter.drawRoundedRect(button,5,5)
                    painter.setFont(content_font); painter.setPen(QColor(255,255,255,245))
                    painter.drawText(button, Qt.AlignmentFlag.AlignCenter, "OPEN FOLDER")
                if self._terminate_confirmation_pending:
                    button=self._terminate_button_rect(rect)
                    painter.setFont(content_font)
                    label = "CONFIRM CLOSE" if self._termination_confirmation_kind == "app" else "CONFIRM TERMINATION"
                    self._paint_activity_button(
                        painter, button, label, radius=5, border_alpha=135,
                        pressed=self._terminate_button_pressed,
                    )
            elif self._activity_view=="status":
                source_name=Path(self._light_source).name if self._light_source else "Preparing media"
                status_font = QFont("Segoe UI")
                status_font.setPixelSize(9)
                status_font.setWeight(QFont.Weight.Normal)
                status_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,1.2)
                painter.setFont(status_font); painter.setPen(self.UBAR_PRIMARY_COLOR)
                painter.drawText(QRectF(body.left(),body.top(),body.width(),18),Qt.AlignmentFlag.AlignLeft,source_name)
                status="Verifying audio…" if self._light_state=="verifying" else "Transcribing audio to text…"
                line_gap = 8.0
                status_top = body.top()+18+line_gap
                painter.drawText(QRectF(body.left(),status_top,body.width(),18),Qt.AlignmentFlag.AlignLeft,status)
                bar_top = status_top+18+line_gap
                bar=QRectF(body.left(),bar_top,body.width(),8)
                painter.setPen(QPen(QColor(255,255,255,45),1)); painter.setBrush(QColor(255,255,255,20)); painter.drawRoundedRect(bar,4,4)
                pct=max(0.0,min(100.0,self._light_progress))
                fill=QRectF(bar.left(),bar.top(),bar.width()*pct/100.0,bar.height())
                painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(QColor(190,165,103,190)); painter.drawRoundedRect(fill,4,4)
                elapsed=max(0.0,float(getattr(self,"_transcribe_elapsed",0.0)))
                remaining=(elapsed*(100.0-pct)/pct) if pct>0.5 else 0.0
                def _clock(seconds: float) -> str:
                    total=max(0,int(round(seconds))); return f"{total//3600:02d}:{(total%3600)//60:02d}:{total%60:02d}"
                metrics_top=bar.bottom()+7
                painter.setPen(self.UBAR_PRIMARY_COLOR)
                painter.drawText(QRectF(body.left(),metrics_top,body.width()*0.28,18),Qt.AlignmentFlag.AlignLeft,f"{pct:.0f}% complete")
                eta = f"ETA {_clock(remaining)}" if pct>0.5 else "ETA calculating…"
                painter.drawText(QRectF(body.left()+body.width()*0.29,metrics_top,body.width()*0.42,18),Qt.AlignmentFlag.AlignCenter,eta)
                painter.drawText(QRectF(body.left()+body.width()*0.72,metrics_top,body.width()*0.28,18),Qt.AlignmentFlag.AlignRight,f"Elapsed {_clock(elapsed)}")
        painter.restore()

    def _paint_activity_button(
        self, painter: QPainter, rect: QRectF, label: str, *,
        radius: float, border_alpha: int, pressed: bool,
    ) -> None:
        hovered = self._activity_pointer_pos is not None and rect.contains(self._activity_pointer_pos)
        painter.save()
        # Resting colors, borders, radii and geometry are the approved normal state.
        painter.setPen(QPen(QColor(184, 158, 103, 255 if hovered else border_alpha), 1.0))
        painter.setBrush(QColor(184, 158, 103, 255) if hovered else QColor(255, 255, 255, 12))
        painter.drawRoundedRect(rect, radius, radius)
        if hovered and pressed:
            # Reuse the Function Bar circular-control three-layer micro-relief:
            # lower/right shadow, upper/left highlight, unchanged live glyphs.
            alpha = self.MIC_RING_ALPHAS[0]
            painter.setPen(QColor(0, 0, 0, max(12, int(alpha * 0.85))))
            painter.drawText(rect.translated(1.10, 1.10), Qt.AlignmentFlag.AlignCenter, label)
            painter.setPen(QColor(224, 229, 226, max(10, int(alpha * 0.72))))
            painter.drawText(rect.translated(-0.95, -0.95), Qt.AlignmentFlag.AlignCenter, label)
        painter.setPen(QColor(255, 255, 255, 255) if hovered else self.UBAR_PRIMARY_COLOR)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._activity_pointer_pos = event.position()
        self.update()
        if self._terminate_button_pressed or self._history_button_pressed_path is not None:
            event.accept()
            return
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._activity_pointer_pos = None
        self.update()
        super().leaveEvent(event)

    def _completion_button_rect(self, rect: QRectF) -> QRectF:
        return QRectF(rect.right()-136, rect.bottom()-34, 120, 22)

    def _terminate_button_rect(self, rect: QRectF) -> QRectF:
        return QRectF(rect.right()-156, rect.bottom()-34, 140, 22)

    def _paint_empty_session_slots(self, painter: QPainter) -> None:
        return

    def _paint_session_header(self, painter: QPainter) -> None:
        return

    def _paint_center_identity(self, painter: QPainter) -> None:
        title_font = QFont("Segoe UI")
        title_font.setPixelSize(20)
        title_font.setWeight(QFont.Weight.Normal)
        title_metrics = QFontMetricsF(title_font)
        tracking = 5.0
        echo, light = "ECHO", "LIGHT"
        word_gap = 17.0
        echo_w = self._tracked_text_width(title_metrics, echo, tracking)
        light_w = self._tracked_text_width(title_metrics, light, tracking)
        x = (self.width() - (echo_w + word_gap + light_w)) / 2.0
        self._draw_tracked_text(painter, echo, x, self.CENTER_TITLE_BASELINE_Y, title_font,
                                QColor(240, 242, 240, 238), tracking)
        self._draw_tracked_text(painter, light, x + echo_w + word_gap, self.CENTER_TITLE_BASELINE_Y,
                                title_font, QColor(245, 245, 245, 120), tracking)
        subtitle_font = QFont("Segoe UI")
        subtitle_font.setPixelSize(9)
        subtitle_font.setWeight(QFont.Weight.Medium)
        subtitle = "CAPTURE EVERY WORD"
        subtitle_tracking = 4.0
        subtitle_metrics = QFontMetricsF(subtitle_font)
        subtitle_w = self._tracked_text_width(subtitle_metrics, subtitle, subtitle_tracking)
        self._draw_tracked_text(painter, subtitle, (self.width()-subtitle_w)/2.0,
                                self.CENTER_SUBTITLE_BASELINE_Y, subtitle_font,
                                QColor(177,182,179,205), subtitle_tracking)
        painter.save()
        pen = QPen(QColor(184,158,103,225)); pen.setWidthF(self.CENTER_DIVIDER_THICKNESS)
        painter.setPen(pen)
        cx=self.width()/2.0; hw=self.CENTER_DIVIDER_W/2.0
        painter.drawLine(QPointF(cx-hw,self.CENTER_DIVIDER_Y), QPointF(cx+hw,self.CENTER_DIVIDER_Y))
        painter.restore()

    def _paint_brand_top_left(self, painter: QPainter) -> None:
        """Keep the approved icon/location while changing the lockup copy to ECHO LIGHT."""
        target = self._brand_target_rect()
        dpr = max(1.0, self.devicePixelRatioF())
        x = self._round_physical_pixel(target.x()*dpr)/dpr
        y = self._round_physical_pixel(target.y()*dpr)/dpr
        # Reuse only the approved concentric Echo icon from the existing asset.
        # The raster's Echo icon ends before x=32. Cropping wider would carry the
        # old lockup's first glyph into the Light lockup.
        icon_src_w = 31.0
        icon_src = QRectF(0, 0, icon_src_w, self._brand_top_left.height())
        icon_h = target.height()
        icon_w = icon_h * (icon_src_w / max(1.0, self._brand_top_left.height()))
        painter.drawPixmap(QRectF(x, y, icon_w, icon_h), self._brand_top_left, icon_src)
        font = QFont("Segoe UI")
        font.setPixelSize(max(7, round(8*self._brand_scale_factor())))
        font.setWeight(QFont.Weight.Medium)
        tracking = max(2.0, 2.8*self._brand_scale_factor())
        metrics=QFontMetricsF(font)
        echo="ECHO"; light="LIGHT"; gap=9.0*self._brand_scale_factor()
        tx=x+icon_w+8.0*self._brand_scale_factor()
        baseline=y+(target.height()+metrics.ascent()-metrics.descent())/2.0
        end=self._draw_tracked_text(painter, echo, tx, baseline, font, QColor(240,242,240,238), tracking)
        self._draw_tracked_text(painter, light, end+gap, baseline, font, QColor(245,245,245,120), tracking)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if self._activity_expanded and self._activity_view == "history" and self._session_bar_rect().contains(event.position()):
            count = len(self._recent_sessions)
            if count > 5:
                step = -1 if event.angleDelta().y() > 0 else 1
                self._history_scroll_index = max(0, min(count-5, self._history_scroll_index + step))
                self.update(); event.accept(); return
        super().wheelEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self._terminate_confirmation_pending and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._confirm_termination()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._layout_light_file_browser()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._landing_open or self._landing_progress > 0.001:
            # The expanded Function Bar owns the Activity-Bar layer. A press on
            # exposed background may become either a click-to-close or a window
            # drag; decide only on release so dragging never collapses Landing.
            if event.button() == Qt.MouseButton.LeftButton and not self._landing_rect().contains(event.position()):
                self._landing_outside_press_global = event.globalPosition()
                super().mousePressEvent(event)
                return
            # Landing itself remains interactive through the inherited routing.
            super().mousePressEvent(event)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            rect = self._session_bar_rect()
            pos = event.position()
            self._activity_pointer_pos = pos

            # Function Bar is always an explicit action surface. Any current
            # message is cleared first, then the normal browse interaction runs.
            if self._activity_view == "message" and self._activity_message and self._point_in_function_bar(pos):
                if self._terminate_confirmation_pending:
                    self._cancel_confirmation()
                else:
                    self._dismiss_activity_message()

            if (self._completion_ready and not self._terminate_confirmation_pending
                    and self._activity_view == "message" and self._completion_button_rect(rect).contains(pos)):
                self._open_history_location(self._light_output_dir)
                event.accept(); return

            if self._terminate_confirmation_pending:
                if self._terminate_button_rect(rect).contains(pos):
                    # Arm on press; execute only on release over the same button.
                    self._terminate_button_pressed = True
                    self.update()
                    event.accept(); return
                if rect.contains(pos):
                    event.accept(); return
                # Do not clear on mouse-down. A background press may become a
                # window drag, and dragging must preserve every kind of message.
                self._message_outside_press_global = event.globalPosition()
                super().mousePressEvent(event)
                return

            if self._activity_view == "message" and self._activity_message and not rect.contains(pos):
                # Ordinary messages follow the same click-vs-drag rule as modal
                # confirmations. The release decides whether this was a click.
                self._message_outside_press_global = event.globalPosition()
                super().mousePressEvent(event)
                return

            views = self._available_activity_views()
            if self._activity_up_rect(rect).contains(pos):
                if self._activity_view == "message":
                    self._dismiss_activity_message()
                elif len(views) > 1:
                    self._cycle_activity_view(-1)
                event.accept(); return
            if self._activity_down_rect(rect).contains(pos):
                if self._activity_view == "message":
                    self._dismiss_activity_message()
                elif len(views) > 1:
                    self._cycle_activity_view(1)
                event.accept(); return
            if self._activity_expand_rect(rect).contains(pos):
                self._refresh_light_history()
                can_expand = (self._activity_view == "status") or (self._activity_view == "message" and bool(self._activity_message)) or bool(self._recent_sessions)
                if can_expand:
                    self._activity_expanded = not self._activity_expanded
                    LOG.info("LIGHT_ACTIVITY_EXPANDED expanded=%s", self._activity_expanded)
                    self.update()
                event.accept(); return
            if self._activity_expanded and self._activity_view == "history":
                self._refresh_light_history()
                for row_rect, path in self._history_row_rects(rect):
                    if row_rect.contains(pos):
                        self._history_button_pressed_path = path
                        self.update()
                        event.accept(); return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._activity_pointer_pos = event.position()
        if event.button() == Qt.MouseButton.LeftButton and self._history_button_pressed_path is not None:
            path = self._history_button_pressed_path
            self._history_button_pressed_path = None
            should_open = (
                not self._landing_open and self._landing_progress <= 0.001
                and any(row_path == path and row_rect.contains(event.position())
                        for row_rect, row_path in self._history_row_rects(self._session_bar_rect()))
            )
            self.update()
            event.accept()
            if should_open:
                LOG.info("LIGHT_HISTORY_OPEN path=%s", path)
                self._open_history_location(path)
            return
        if event.button() == Qt.MouseButton.LeftButton and self._terminate_button_pressed:
            self._terminate_button_pressed = False
            should_confirm = (
                self._terminate_confirmation_pending
                and self._activity_view == "message"
                and self._terminate_button_rect(self._session_bar_rect()).contains(event.position())
            )
            self.update()
            event.accept()
            if should_confirm:
                self._confirm_termination()
            return
        landing_press = self._landing_outside_press_global
        self._landing_outside_press_global = None
        if event.button() == Qt.MouseButton.LeftButton and landing_press is not None and (self._landing_open or self._landing_progress > 0.001):
            delta = event.globalPosition() - landing_press
            super().mouseReleaseEvent(event)
            if abs(delta.x()) <= 4.0 and abs(delta.y()) <= 4.0:
                self._close_light_landing()
                event.accept()
            return
        pending_press = self._message_outside_press_global
        self._message_outside_press_global = None
        if event.button() == Qt.MouseButton.LeftButton and pending_press is not None and self._activity_view == "message" and self._activity_message:
            delta = event.globalPosition() - pending_press
            # A true background click clears every message type. A drag only
            # moves the window and deliberately leaves the message intact.
            if abs(delta.x()) <= 4.0 and abs(delta.y()) <= 4.0:
                super().mouseReleaseEvent(event)
                if self._terminate_confirmation_pending:
                    self._cancel_confirmation()
                else:
                    self._dismiss_activity_message()
                event.accept()
                return
        super().mouseReleaseEvent(event)


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Echo Light")
    app.setApplicationDisplayName("Echo Light")
    app.setOrganizationName("Echo")
    app.setWindowIcon(QIcon(asset("app_icon.png")))
    window = EchoLightWindow()
    app.installEventFilter(window)
    window.show()
    LOG.info("Echo Light %s shown", APP_VERSION)
    return app.exec()
