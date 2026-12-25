"""Behavior tests for Echo Light's emergency exit and close confirmation.

Covers:
  C1  Triple-ESC emergency exit must never delete a finished transcript. Only the
      unfinished folder of a job that is still running may be discarded.
  C2  Echo Light closes only after CONFIRM CLOSE is pressed. Showing the prompt
      must never schedule a close on its own.

Runs with the real PyQt6 (offscreen) when it is installed, otherwise with a small
stand-in so the state logic can still be checked. Run directly:
    python tests/test_critical_fixes.py
or with pytest.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path
from unittest.mock import patch

ROOT = Path(os.environ.get("ECHO_LIGHT_ROOT", Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    import PyQt6.QtWidgets  # noqa: F401
    REAL_QT = True
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import _qt_stub
    _qt_stub.install()
    REAL_QT = False

import echo_ui.light_app as la  # noqa: E402

_APP = None
if REAL_QT:
    from PyQt6.QtWidgets import QApplication
    _APP = QApplication.instance() or QApplication([])


# ---------------------------------------------------------------- test doubles
class HardExit(BaseException):
    """Raised in place of os._exit so the test process survives."""


class TimerRecorder:
    """Replaces QTimer inside light_app; records deferred calls instead of running them."""
    calls: list[str] = []

    @classmethod
    def singleShot(cls, _ms, fn):  # noqa: N802
        cls.calls.append(getattr(fn, "__name__", repr(fn)))

    @classmethod
    def closes(cls) -> int:
        return cls.calls.count("close")


class FakeWorker:
    def __init__(self) -> None:
        self.running = True
        self.cancel_calls = 0

    def isRunning(self) -> bool:  # noqa: N802
        return self.running

    def cancel(self) -> None:
        self.cancel_calls += 1


class FakeMic:
    def setActiveRed(self, _value) -> None:  # noqa: N802
        pass

    def setVisible(self, _value) -> None:  # noqa: N802
        pass


class FakeCloseEvent:
    def __init__(self) -> None:
        self.ignored = False
        self.accepted = False

    def ignore(self) -> None:
        self.ignored = True

    def accept(self) -> None:
        self.accepted = True


# ---------------------------------------------------------------- fixtures
class Env:
    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="echo_light_test_"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.window = self._make_window()
        self.root = Path(self.window._history_root)
        TimerRecorder.calls = []
        self._timer_patch = patch.object(la, "QTimer", TimerRecorder)
        self._timer_patch.start()

    def _make_window(self):
        if REAL_QT:
            with patch.object(Path, "home", return_value=self.home), \
                    patch.object(la, "documents_dir", lambda: self.home / "Documents", create=True):
                return la.EchoLightWindow()
        w = object.__new__(la.EchoLightWindow)
        w.__dict__.update(
            _history_root=self.home / "Documents" / "Echo Light", _recent_sessions=[],
            _light_state="idle", _activity_view="history", _activity_expanded=False,
            _activity_message="", _activity_return_view="history",
            _terminate_confirmation_pending=False, _termination_confirmation_kind=None,
            _terminate_button_pressed=False, _light_message="", _light_source="",
            _light_output_dir="", _active_output_dir="", _light_progress=0.0,
            _light_started=False, _completion_ready=False, _history_scroll_index=0,
            _cancel_requested=False, _validation_worker=None,
            _validation_cancel_requested=False, _pending_close=False,
            _discard_on_finish=False, _transcribe_worker=None, _mic_button=FakeMic(),
            _transcribe_status="", _selected_media_paths=[], _esc_count=0, _esc_last=0.0,
            _landing_open=False, _landing_progress=0.0, _light_file_browser=None,
            _tpage_save_dir="",
        )
        w._history_root.mkdir(parents=True, exist_ok=True)

        def close():  # stands in for QWidget.close so deferred closes are recognisable
            return True
        w.close = close
        return w

    def close(self) -> None:
        self._timer_patch.stop()
        if REAL_QT:
            self.window.deleteLater()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- simulated job lifecycle (signals delivered in the order Qt delivers them)
    def start_job(self, name: str = "meeting.mp3") -> tuple[FakeWorker, Path]:
        w = self.window
        out = Path(w._new_fast_output_dir(str(self.tmp / name)))
        worker = FakeWorker()
        # Same state transitions as _start_fast_transcription, with a fake worker.
        w._light_output_dir = str(out)
        if hasattr(w, "_active_output_dir"):
            w._active_output_dir = str(out)
        w._light_state = "fast"
        w._activity_view = "status"
        w._activity_expanded = True
        w._completion_ready = False
        w._cancel_requested = False
        w._discard_on_finish = False
        w._transcribe_worker = worker
        return worker, out

    def write_transcript(self, out: Path) -> None:
        (out / f"{out.name}.txt").write_text("hello world\n", encoding="utf-8")
        (out / f"{out.name}.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")

    def complete_job(self, worker: FakeWorker, out: Path) -> None:
        self.write_transcript(out)
        worker.running = False
        self.window._light_worker_complete(str(out))
        self.window._light_worker_finished()

    def fail_job(self, worker: FakeWorker) -> None:
        worker.running = False
        self.window._light_worker_failed("RuntimeError: decoder crashed")
        self.window._light_worker_finished()

    def cancel_job(self, worker: FakeWorker) -> None:
        self.window._request_stop()
        worker.running = False
        self.window._light_worker_finished()

    def start_verification(self) -> FakeWorker:
        w = self.window
        worker = FakeWorker()
        w._validation_worker = worker
        w._validation_cancel_requested = False
        w._light_state = "verifying"
        return worker

    def triple_esc(self) -> bool:
        """Press ESC three times quickly. Returns True if the app hard-exited."""
        with patch.object(la.os, "_exit", side_effect=HardExit):
            try:
                for _ in range(3):
                    self.window._handle_escape_press(False)
            except HardExit:
                return True
        return False


def _run(fn):
    env = Env()
    try:
        fn(env)
    finally:
        env.close()


# ---------------------------------------------------------------- C1 tests
def test_c1_triple_esc_keeps_completed_transcript():
    def body(env: Env):
        worker, out = env.start_job()
        env.complete_job(worker, out)
        assert out.is_dir()
        assert env.triple_esc(), "third ESC must still perform the emergency exit"
        assert out.is_dir(), "finished transcript folder was deleted by triple-ESC"
        assert (out / f"{out.name}.txt").is_file()
    _run(body)


def test_c1_esc_mash_after_closing_browser_keeps_completed_transcript():
    def body(env: Env):
        worker, out = env.start_job()
        env.complete_job(worker, out)
        w = env.window
        w._landing_open, w._landing_progress = True, 1.0
        with patch.object(la.os, "_exit", side_effect=HardExit):
            exited = False
            try:
                w._handle_escape_press(False)  # closes the browser
                w._landing_open, w._landing_progress = False, 0.0  # collapse animation done
                for _ in range(3):
                    w._handle_escape_press(False)
            except HardExit:
                exited = True
        assert exited
        assert out.is_dir(), "finished transcript folder was deleted after ESC mashing"
    _run(body)


def test_c1_triple_esc_after_failed_and_cancelled_jobs_deletes_nothing_else():
    def body(env: Env):
        w1, done = env.start_job("first.mp3")
        env.complete_job(w1, done)
        w2, _failed = env.start_job("second.mp3")
        env.fail_job(w2)
        w3, _cancelled = env.start_job("third.mp3")
        env.cancel_job(w3)
        assert env.triple_esc()
        assert done.is_dir(), "an earlier finished transcript was deleted"
    _run(body)


def test_c1_triple_esc_during_job_discards_only_the_active_folder():
    def body(env: Env):
        w1, done = env.start_job("earlier.mp3")
        env.complete_job(w1, done)
        worker, active = env.start_job("running.mp3")
        assert env.triple_esc()
        assert worker.cancel_calls == 1, "running job was not cancelled"
        assert not active.exists(), "unfinished folder of the running job was not discarded"
        assert done.is_dir(), "an earlier finished transcript was deleted"
    _run(body)


def test_c1_triple_esc_while_idle_with_no_jobs_exits_cleanly():
    def body(env: Env):
        before = sorted(p.name for p in env.root.iterdir())
        assert env.triple_esc()
        assert sorted(p.name for p in env.root.iterdir()) == before
    _run(body)


# ---------------------------------------------------------------- C2 tests
def test_c2_unconfirmed_close_does_not_close_when_job_completes():
    def body(env: Env):
        worker, out = env.start_job()
        event = FakeCloseEvent()
        env.window.closeEvent(event)  # user clicks X during the job
        assert event.ignored, "close during a job must be intercepted"
        assert env.window._terminate_confirmation_pending
        assert not env.window._pending_close, "prompt alone scheduled a close"
        env.complete_job(worker, out)
        assert TimerRecorder.closes() == 0, "app closed without CONFIRM CLOSE"
        assert env.window._activity_view == "message"
        assert env.window._completion_ready, "completion state should be shown"
    _run(body)


def test_c2_unconfirmed_double_esc_does_not_close_when_job_completes():
    def body(env: Env):
        worker, out = env.start_job()
        env.window._handle_escape_press(False)
        env.window._handle_escape_press(False)  # double ESC -> close prompt
        assert env.window._termination_confirmation_kind == "app"
        env.complete_job(worker, out)
        assert TimerRecorder.closes() == 0, "app closed without CONFIRM CLOSE"
    _run(body)


def test_c2_unconfirmed_close_does_not_close_when_job_fails():
    def body(env: Env):
        worker, _out = env.start_job()
        env.window.closeEvent(FakeCloseEvent())
        env.fail_job(worker)
        assert TimerRecorder.closes() == 0, "app closed without CONFIRM CLOSE"
    _run(body)


def test_c2_unconfirmed_close_does_not_close_when_job_is_cancelled_by_mic():
    def body(env: Env):
        worker, _out = env.start_job()
        env.window.closeEvent(FakeCloseEvent())
        env.cancel_job(worker)
        assert TimerRecorder.closes() == 0, "app closed without CONFIRM CLOSE"
    _run(body)


def test_c2_unconfirmed_close_during_verification_does_not_close():
    def body(env: Env):
        worker = env.start_verification()
        env.window.closeEvent(FakeCloseEvent())
        worker.running = False
        env.window._on_media_incompatible("bad.mp4", "This media file contains no usable audio stream.")
        env.window._on_validation_finished()
        assert TimerRecorder.closes() == 0, "app closed without CONFIRM CLOSE"
    _run(body)


def test_c2_confirmed_close_during_job_closes_after_worker_stops():
    def body(env: Env):
        worker, _out = env.start_job()
        env.window.closeEvent(FakeCloseEvent())
        env.window._confirm_termination()
        assert worker.cancel_calls == 1, "confirmed close must stop the job"
        assert TimerRecorder.closes() == 0, "must not close before the worker stops"
        worker.running = False
        env.window._light_worker_finished()
        assert TimerRecorder.closes() == 1, "confirmed close did not close the app"
    _run(body)


def test_c2_confirmed_close_during_verification_closes_after_verifier_stops():
    def body(env: Env):
        worker = env.start_verification()
        env.window.closeEvent(FakeCloseEvent())
        env.window._confirm_termination()
        worker.running = False
        env.window._on_validation_finished()
        assert TimerRecorder.closes() == 1, "confirmed close did not close the app"
    _run(body)


def test_c2_confirmed_close_when_idle_closes_immediately():
    def body(env: Env):
        env.window._handle_escape_press(False)
        env.window._handle_escape_press(False)
        assert env.window._terminate_confirmation_pending
        env.window._confirm_termination()
        assert TimerRecorder.closes() == 1
    _run(body)


def test_c2_cancelled_close_prompt_never_closes():
    def body(env: Env):
        worker, out = env.start_job()
        env.window.closeEvent(FakeCloseEvent())
        env.window._cancel_confirmation()
        env.complete_job(worker, out)
        assert TimerRecorder.closes() == 0
        assert not env.window._pending_close
    _run(body)


def test_c2_process_confirmation_does_not_close_app():
    def body(env: Env):
        worker, _out = env.start_job()
        env.window._handle_escape_press(False)  # single ESC -> stop-job prompt
        assert env.window._termination_confirmation_kind == "process"
        env.window._confirm_termination()
        worker.running = False
        env.window._light_worker_finished()
        assert TimerRecorder.closes() == 0, "stopping a job must not close the app"
    _run(body)


# ---------------------------------------------------------------- runner
TESTS = [obj for name, obj in sorted(globals().items()) if name.startswith("test_") and callable(obj)]

if __name__ == "__main__":
    print(f"Qt mode: {'real PyQt6 (offscreen)' if REAL_QT else 'stand-in (PyQt6 not installed)'}")
    failed = 0
    for test in TESTS:
        try:
            test()
            print(f"PASS {test.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL {test.__name__}: {exc}")
            if os.environ.get("ECHO_TEST_VERBOSE"):
                traceback.print_exc()
    print(f"{len(TESTS) - failed}/{len(TESTS)} passed")
    raise SystemExit(1 if failed else 0)
