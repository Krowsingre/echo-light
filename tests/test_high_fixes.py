"""Behavior tests for the Tier 2 (High) fixes.

Covers:
  H1  Dragging a media file onto the Function Bar must start verification. The Echo
      Light window itself has to accept drops; the OS-bar buttons must not.
  H2  A new message replaces the completion state, and a confirmation prompt never
      outlives the job it was asking about. OPEN FOLDER and CONFIRM CLOSE are never
      painted or clickable together.
  H3  The engine is always handed a local model folder, never the name "small" (which
      downloads silently). A missing model shows a plain message and starts nothing.
  H5  Transcripts are saved to the Documents folder Windows reports (OneDrive-aware), and a
      folder that cannot be created shows a message instead of stopping launch.
  H4  When the engine cannot start (a missing package) or the worker ends without a
      result, the job shows "Transcription failed" and the app returns to a usable state.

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

import pytest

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
        with patch.object(Path, "home", return_value=self.home), \
                patch.object(la, "documents_dir", lambda: self.home / "Documents", create=True):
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


# ---------------------------------------------------------------- H3 tests
MODEL_REPO_DIR = "models--Systran--faster-whisper-small"


def import_light_model():
    import echo_ui.light_model as lm
    return lm


def make_cached_model(cache_dir: Path, *, files=("model.bin", "config.json", "tokenizer.json"),
                      commit: str = "abc123") -> Path:
    """Build the on-disk layout huggingface_hub uses for a downloaded model."""
    repo = cache_dir / MODEL_REPO_DIR
    snapshot = repo / "snapshots" / commit
    snapshot.mkdir(parents=True)
    (repo / "refs").mkdir()
    (repo / "refs" / "main").write_text(commit, encoding="utf-8")
    for name in files:
        (snapshot / name).write_bytes(b"x")
    return snapshot


def test_h3_missing_model_shows_plain_message_and_starts_nothing():
    def body(env: Env):
        mp3 = env.make_file("talk.mp3")
        with patch.object(la, "find_local_model", return_value=None), \
                patch.object(la, "TranscriptionWorker") as worker_cls:
            env.window._start_fast_transcription(mp3)
        w = env.window
        worker_cls.assert_not_called()
        assert w._light_state == "message"
        assert "NOT INSTALLED" in w._activity_message and "INSTALL_WINDOWS.BAT" in w._activity_message
        assert list(w._history_root.iterdir()) == [], "no empty session folder may be left behind"
    _run(body)


def test_h3_engine_gets_the_local_model_folder_not_a_model_name():
    def body(env: Env):
        mp3 = env.make_file("talk.mp3")
        model_dir = make_cached_model(env.tmp / "hub")
        with patch.object(la, "find_local_model", return_value=model_dir), \
                patch.object(la, "TranscriptionWorker") as worker_cls:
            env.window._start_fast_transcription(mp3)
        worker_cls.assert_called_once()
        assert worker_cls.call_args.kwargs["model_name"] == str(model_dir)
        assert worker_cls.call_args.kwargs["model_name"] != "small"
        worker_cls.return_value.start.assert_called_once()
        assert env.window._light_state == "fast"
    _run(body)


def test_h3_find_local_model_returns_complete_cached_model():
    def body(env: Env):
        import echo_ui.light_model as lm
        snapshot = make_cached_model(env.tmp / "hub")
        assert lm.find_local_model(cache_dir=env.tmp / "hub") == snapshot.resolve()
    _run(body)


def test_h3_find_local_model_accepts_cache_that_has_the_hub_file_listing():
    """Regression: huggingface_hub 1.x stores the repo's full file list next to a download and
    judges completeness against it. README.md and .gitattributes are never downloaded, so the
    lookup must apply the same file filter as the download or a complete model looks missing."""
    def body(env: Env):
        import json
        import echo_ui.light_model as lm
        cache = env.tmp / "hub"
        snapshot = make_cached_model(cache, files=("model.bin", "config.json", "tokenizer.json", "vocabulary.txt"))
        trees = cache / MODEL_REPO_DIR / "trees"
        trees.mkdir()
        listing = {name: {"size": 1, "blob_id": "0" * 40} for name in
                   (".gitattributes", "README.md", "config.json", "model.bin", "tokenizer.json", "vocabulary.txt")}
        (trees / "abc123.json").write_text(json.dumps({"format_version": 1, "files": listing}), encoding="utf-8")
        assert lm.find_local_model(cache_dir=cache) == snapshot.resolve()
    _run(body)


def test_h3_find_local_model_rejects_model_without_tokenizer():
    def body(env: Env):
        import echo_ui.light_model as lm
        make_cached_model(env.tmp / "hub", files=("model.bin", "config.json"))
        # Without tokenizer.json faster-whisper would fetch one from the Hub.
        assert lm.find_local_model(cache_dir=env.tmp / "hub") is None
    _run(body)


def test_h3_find_local_model_returns_none_for_empty_cache():
    def body(env: Env):
        import echo_ui.light_model as lm
        (env.tmp / "empty").mkdir()
        assert lm.find_local_model(cache_dir=env.tmp / "empty") is None
    _run(body)


def test_h3_installer_downloads_the_model_after_the_packages():
    text = (ROOT / "install_windows.bat").read_text(encoding="utf-8")
    assert "echo_ui.light_model" in text, "install_windows.bat must download the speech model"
    assert text.index("pip install -r requirements.txt") < text.index("echo_ui.light_model")


def test_h3_installer_downloads_into_empty_cache_and_model_loads_without_network():
    cache = os.environ.get("ECHO_TEST_MODEL_CACHE")
    if not cache:
        pytest.skip("set ECHO_TEST_MODEL_CACHE to run the real download test")
    import subprocess
    repo = "Systran/faster-whisper-tiny.en"  # smallest model, ~78 MB; production uses Small
    os.makedirs(cache, exist_ok=True)
    # A fresh empty folder every run, so the download path is always exercised.
    with tempfile.TemporaryDirectory(dir=cache, ignore_cleanup_errors=True) as empty_cache:
        assert import_light_model().find_local_model(repo, cache_dir=empty_cache) is None
        result = subprocess.run(
            [sys.executable, "-m", "echo_ui.light_model", "--repo", repo, "--cache-dir", empty_cache],
            cwd=str(ROOT), capture_output=True, text=True, timeout=900,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "installed" in result.stdout
        folder = import_light_model().find_local_model(repo, cache_dir=empty_cache)
        assert folder is not None, "a model the installer just downloaded must be found as installed"
        # Run the installer again: it must recognise the model and not download twice.
        again = subprocess.run(
            [sys.executable, "-m", "echo_ui.light_model", "--repo", repo, "--cache-dir", empty_cache],
            cwd=str(ROOT), capture_output=True, text=True, timeout=300,
        )
        assert again.returncode == 0 and "already installed" in again.stdout, again.stdout + again.stderr
        # Load straight from the folder with the Hub made unreachable: what a transcription
        # does with the network off.
        import huggingface_hub
        from faster_whisper import WhisperModel
        with patch.object(huggingface_hub, "snapshot_download", side_effect=AssertionError("network used")):
            WhisperModel(str(folder), device="cpu", compute_type="int8")


# ---------------------------------------------------------------- H4: engine stops without a result

def run_worker_with_broken_import(tmp: Path, broken: dict) -> list[str]:
    """Run TranscriptionWorker.run() directly while some module cannot be imported."""
    failures: list[str] = []
    worker = app_mod.TranscriptionWorker(str(tmp / "a.mp3"), str(tmp / "out"), ["txt"])
    worker.failed.connect(failures.append)
    with patch.dict(sys.modules, broken):
        if "echo_ui.whisper_engine" not in broken:
            sys.modules.pop("echo_ui.whisper_engine", None)  # force a fresh import
        worker.run()
    return failures


def test_h4_missing_package_reaches_the_failure_handler(tmp_path):
    failures = run_worker_with_broken_import(tmp_path, {"psutil": None})
    assert len(failures) == 1
    assert "could not start" in failures[0]


def test_h4_unimportable_engine_module_reaches_the_failure_handler(tmp_path):
    failures = run_worker_with_broken_import(tmp_path, {"echo_ui.whisper_engine": None})
    assert len(failures) == 1
    assert "could not start" in failures[0]


def test_h4_worker_ending_without_result_shows_failed_and_returns_to_usable_state():
    env = Env()
    try:
        w = env.window
        worker, out = env.start_job()
        w._mic_button.setActiveRed(True)
        worker.running = False
        w._light_worker_finished()  # no completed and no failed signal arrived
        assert w._light_state == "message"
        assert w._activity_message.upper().startswith("TRANSCRIPTION FAILED.")
        assert w._completion_ready is False
        assert w._mic_button._active_red is False
        assert not out.exists(), "empty session folder must be removed"
        assert w._active_output_dir == ""
    finally:
        env.close()


def test_h4_normal_completion_is_not_turned_into_a_failure():
    env = Env()
    try:
        worker, out = env.start_job()
        env.complete_job(worker, out)
        assert env.window._activity_message == "Transcription complete."
        assert env.window._completion_ready is True
        assert out.exists()
    finally:
        env.close()


def test_h4_reported_failure_is_not_reported_twice():
    env = Env()
    try:
        worker, _out = env.start_job()
        env.fail_job(worker)
        assert env.window._activity_message.upper() == "TRANSCRIPTION FAILED. RUNTIMEERROR: DECODER CRASHED"
    finally:
        env.close()


def test_h4_user_cancel_is_still_a_cancel_not_a_failure():
    env = Env()
    try:
        w = env.window
        worker, _out = env.start_job()
        w._cancel_requested = True
        worker.running = False
        w._light_worker_finished()
        assert "CANCELLED" in w._activity_message.upper()
        assert "failed" not in w._activity_message.lower()
    finally:
        env.close()


# ---------------------------------------------------------------- H5: the real Documents folder

def make_redirected_documents(tmp: Path):
    """A home folder plus a separate 'OneDrive' Documents folder, as on a backed-up PC."""
    home = tmp / "home"
    (home / "Documents").mkdir(parents=True)
    redirected = tmp / "OneDrive" / "Documents"
    redirected.mkdir(parents=True)
    return home, redirected


def build_window(home: Path, reported: str):
    from PyQt6.QtCore import QStandardPaths
    with patch.object(Path, "home", return_value=home), \
            patch.object(QStandardPaths, "writableLocation", return_value=reported):
        return la.EchoLightWindow()


def test_h5_transcripts_go_to_the_documents_folder_windows_reports(tmp_path):
    home, redirected = make_redirected_documents(tmp_path)
    window = build_window(home, str(redirected))
    try:
        assert Path(window._history_root) == redirected / "Echo Light"
        assert (redirected / "Echo Light").is_dir()
        assert not (home / "Documents" / "Echo Light").exists()
    finally:
        window.deleteLater()


def test_h5_falls_back_to_home_documents_when_windows_reports_nothing(tmp_path):
    home, _redirected = make_redirected_documents(tmp_path)
    window = build_window(home, "")
    try:
        assert Path(window._history_root) == home / "Documents" / "Echo Light"
    finally:
        window.deleteLater()


def test_h5_unusable_documents_folder_shows_a_message_and_launch_continues(tmp_path):
    home, _redirected = make_redirected_documents(tmp_path)
    blocker = tmp_path / "not_a_folder.txt"
    blocker.write_text("x", encoding="utf-8")  # a file where the folder should be
    window = build_window(home, str(blocker))
    try:
        assert window._activity_view == "message"
        assert "DOCUMENTS" in window._activity_message
        assert window._recent_sessions == []
    finally:
        window.deleteLater()


def test_h5_file_browser_documents_shortcut_follows_the_real_folder(tmp_path):
    from PyQt6.QtCore import QStandardPaths
    import echo_ui.light_file_browser as lfb
    home, redirected = make_redirected_documents(tmp_path)
    with patch.object(Path, "home", return_value=home), \
            patch.object(QStandardPaths, "writableLocation", return_value=str(redirected)):
        browser = lfb.EchoLightFileBrowser()
    try:
        targets = {browser.sidebar.item(i).text(): browser.sidebar.item(i).data(Qt.ItemDataRole.UserRole)
                   for i in range(browser.sidebar.count())}
        assert Path(targets["DOCUMENTS"]) == redirected
    finally:
        browser.deleteLater()
