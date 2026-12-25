"""Behavior tests for the Tier 2 (High) fixes.

Covers:
  H1  Dragging a media file onto the Function Bar must start verification. The Echo
      Light window itself has to accept drops; the OS-bar buttons must not.
  H2  A new message replaces the completion state, and a confirmation prompt never
      outlives the job it was asking about. OPEN FOLDER and CONFIRM CLOSE are never
      painted or clickable together.

Needs real PyQt6 (offscreen). Run with pytest from the app folder:
    python -m pytest tests/test_high_fixes.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(os.environ.get("ECHO_LIGHT_ROOT", Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl  # noqa: E402
from PyQt6.QtGui import QDragEnterEvent, QDropEvent, QMouseEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import echo_ui.app as app_mod  # noqa: E402
import echo_ui.light_app as la  # noqa: E402

_APP = QApplication.instance() or QApplication([])


class FakeWorker:
    def __init__(self) -> None:
        self.running = True
        self.cancel_calls = 0

    def isRunning(self) -> bool:  # noqa: N802
        return self.running

    def cancel(self) -> None:
        self.cancel_calls += 1


class TimerRecorder:
    """Replaces QTimer inside light_app; records deferred calls instead of running them."""
    calls: list[str] = []

    @classmethod
    def singleShot(cls, _ms, fn):  # noqa: N802
        cls.calls.append(getattr(fn, "__name__", repr(fn)))

    @classmethod
    def closes(cls) -> int:
        return cls.calls.count("close")


class Env:
    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="echo_light_high_"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        with patch.object(Path, "home", return_value=self.home):
            self.window = la.EchoLightWindow()
        self.window.resize(la.EchoLightWindow.INITIAL_W, la.EchoLightWindow.INITIAL_H)
        TimerRecorder.calls = []
        self._timer_patch = patch.object(la, "QTimer", TimerRecorder)
        self._timer_patch.start()

    def close(self) -> None:
        self._timer_patch.stop()
        self.window.deleteLater()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- simulated job lifecycle (signals delivered in the order Qt delivers them)
    def start_job(self, name: str = "meeting.mp3") -> tuple[FakeWorker, Path]:
        w = self.window
        out = Path(w._new_fast_output_dir(str(self.tmp / name)))
        worker = FakeWorker()
        w._light_output_dir = str(out)
        w._active_output_dir = str(out)
        w._light_state = "fast"
        w._activity_view = "status"
        w._activity_expanded = True
        w._completion_ready = False
        w._cancel_requested = False
        w._discard_on_finish = False
        w._transcribe_worker = worker
        return worker, out

    def complete_job(self, worker: FakeWorker, out: Path) -> None:
        (out / f"{out.name}.txt").write_text("hello world\n", encoding="utf-8")
        worker.running = False
        self.window._light_worker_complete(str(out))
        self.window._light_worker_finished()

    def fail_job(self, worker: FakeWorker) -> None:
        worker.running = False
        self.window._light_worker_failed("RuntimeError: decoder crashed")
        self.window._light_worker_finished()

    def start_verification(self) -> FakeWorker:
        w = self.window
        worker = FakeWorker()
        w._validation_worker = worker
        w._validation_cancel_requested = False
        w._light_state = "verifying"
        return worker

    def double_esc(self) -> None:
        for _ in range(2):
            self.window._handle_escape_press(False)

    def click(self, point: QPointF) -> None:
        """A real left-button press and release at a window position."""
        kind = QEvent.Type
        press = QMouseEvent(kind.MouseButtonPress, point, point, Qt.MouseButton.LeftButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        release = QMouseEvent(kind.MouseButtonRelease, point, point, Qt.MouseButton.LeftButton,
                              Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        self.window.mousePressEvent(press)
        self.window.mouseReleaseEvent(release)

    def make_file(self, name: str) -> str:
        path = self.tmp / name
        path.write_bytes(b"x")
        return str(path)

    def bar_point(self) -> QPointF:
        return self.window._function_bar_rect().center()

    def outside_point(self) -> QPointF:
        # Bottom-left corner of the window is well clear of the Function Bar.
        return QPointF(5.0, self.window.height() - 5.0)

    @staticmethod
    def mime(*paths: str) -> QMimeData:
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths])
        return data

    def drag_enter(self, data: QMimeData, point: QPointF):
        event = QDragEnterEvent(
            point.toPoint(), Qt.DropAction.CopyAction, data,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        )
        event.ignore()  # Qt delivers drag events pre-accepted; make the handler prove it.
        self.window.dragEnterEvent(event)
        return event

    def drop(self, data: QMimeData, point: QPointF):
        event = QDropEvent(
            point, Qt.DropAction.CopyAction, data,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
        )
        event.ignore()
        self.window.dropEvent(event)
        return event


def _run(fn):
    env = Env()
    try:
        fn(env)
    finally:
        env.close()


# ---------------------------------------------------------------- H1 tests
def test_h1_window_accepts_drops():
    def body(env: Env):
        assert env.window.acceptDrops(), "Echo Light window must accept drops or Qt never delivers them"
    _run(body)


def test_h1_os_bar_buttons_do_not_accept_drops():
    def body(env: Env):
        buttons = env.window.findChildren(app_mod.WindowButton)
        assert buttons, "expected the OS-bar buttons to exist"
        stealing = [b for b in buttons if b.acceptDrops()]
        assert not stealing, f"{len(stealing)} OS-bar button(s) accept drops but have no drop handler"
    _run(body)


def test_h1_media_file_over_function_bar_is_accepted():
    def body(env: Env):
        mp3 = env.make_file("talk.mp3")
        assert env.drag_enter(env.mime(mp3), env.bar_point()).isAccepted()
    _run(body)


def test_h1_text_file_over_function_bar_is_refused():
    def body(env: Env):
        txt = env.make_file("notes.txt")
        assert not env.drag_enter(env.mime(txt), env.bar_point()).isAccepted()
    _run(body)


def test_h1_media_file_outside_function_bar_is_refused():
    def body(env: Env):
        mp3 = env.make_file("talk.mp3")
        assert not env.drag_enter(env.mime(mp3), env.outside_point()).isAccepted()
    _run(body)


def test_h1_drop_on_function_bar_starts_verification():
    def body(env: Env):
        mp3 = env.make_file("talk.mp3")
        with patch.object(la, "MediaValidationWorker") as worker_cls:
            event = env.drop(env.mime(mp3), env.bar_point())
        assert event.isAccepted()
        assert env.window._light_state == "verifying"
        assert env.window._light_message == "Verifying audio…"
        assert env.window._light_source == os.path.abspath(mp3)
        worker_cls.return_value.start.assert_called_once()
    _run(body)


def test_h1_drop_of_text_file_does_nothing():
    def body(env: Env):
        txt = env.make_file("notes.txt")
        with patch.object(la, "MediaValidationWorker") as worker_cls:
            event = env.drop(env.mime(txt), env.bar_point())
        assert not event.isAccepted()
        assert env.window._light_state == "idle"
        worker_cls.assert_not_called()
    _run(body)


# ---------------------------------------------------------------- H2 tests
def test_h2_new_message_replaces_completion_state():
    def body(env: Env):
        worker, out = env.start_job()
        env.complete_job(worker, out)
        assert env.window._completion_ready
        env.window._add_activity_message("Something else happened.", activate=True)
        assert not env.window._completion_ready, "OPEN FOLDER must not outlive the completion message"
    _run(body)


def test_h2_double_esc_after_finished_job_shows_only_confirm_close():
    def body(env: Env):
        worker, out = env.start_job()
        env.complete_job(worker, out)
        env.double_esc()
        w = env.window
        assert w._terminate_confirmation_pending and w._termination_confirmation_kind == "app"
        assert not w._completion_ready, "OPEN FOLDER and CONFIRM CLOSE must never be live together"
    _run(body)


def test_h2_confirm_close_click_after_finished_job_closes_the_app():
    def body(env: Env):
        worker, out = env.start_job()
        env.complete_job(worker, out)
        env.double_esc()
        w = env.window
        with patch.object(w, "_open_history_location") as open_folder:
            env.click(w._terminate_button_rect(w._session_bar_rect()).center())
        open_folder.assert_not_called()
        assert TimerRecorder.closes() == 1, "clicking CONFIRM CLOSE must close the app"
    _run(body)


def test_h2_completion_clears_pending_termination_prompt():
    def body(env: Env):
        worker, out = env.start_job()
        env.window._handle_escape_press(False)  # single ESC during a job asks to terminate
        assert env.window._terminate_confirmation_pending
        env.complete_job(worker, out)
        w = env.window
        assert not w._terminate_confirmation_pending and w._termination_confirmation_kind is None
        assert w._completion_ready and w._activity_message == "Transcription complete."
        assert TimerRecorder.closes() == 0
    _run(body)


def test_h2_failure_clears_pending_termination_prompt():
    def body(env: Env):
        worker, _out = env.start_job()
        env.window._handle_escape_press(False)
        assert env.window._terminate_confirmation_pending
        env.fail_job(worker)
        w = env.window
        assert not w._terminate_confirmation_pending and w._termination_confirmation_kind is None
        assert "TRANSCRIPTION FAILED" in w._activity_message
        assert not w._completion_ready
    _run(body)


def test_h2_incompatible_media_clears_pending_termination_prompt():
    def body(env: Env):
        env.start_verification()
        env.window._handle_escape_press(False)
        assert env.window._terminate_confirmation_pending
        env.window._on_media_incompatible("broken.mp3", "This file could not be read.")
        w = env.window
        assert not w._terminate_confirmation_pending and w._termination_confirmation_kind is None
        assert w._activity_message == "THIS FILE COULD NOT BE READ."
    _run(body)


def test_h2_completion_button_is_not_painted_while_confirmation_is_pending():
    def body(env: Env):
        w = env.window
        w._activity_view = "message"
        w._activity_expanded = True
        w._activity_message = "CLOSE ECHO LIGHT? CONFIRM BELOW TO CLOSE THE APPLICATION."
        w._completion_ready = True              # forced inconsistent state: both flags set
        w._terminate_confirmation_pending = True
        w._termination_confirmation_kind = "app"
        painted = []
        original = w._completion_button_rect
        w._completion_button_rect = lambda rect: painted.append(1) or original(rect)
        w.grab()                                # renders the window through paintEvent
        assert not painted, "the completion button was painted together with the confirmation button"
    _run(body)
