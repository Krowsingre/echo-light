"""Behavior tests for dragging files onto Echo Light's Function Bar.

Covers:
  H1  Dropping a supported media file on the Function Bar starts "Verifying audio...".
      Anything else (text files, folders, missing files, web links, drops outside the
      Function Bar, drops while a job is running) is refused.

Drag events are sent to the window's native handle, so they go through Qt's own drop
dispatch: Qt picks the widget under the cursor and walks up to the first one that
accepts drops, exactly as it does for a drag from File Explorer.

Needs the real PyQt6 (runs offscreen, no window appears). Run directly:
    python tests/test_drag_drop.py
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
    from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
    from PyQt6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent
    from PyQt6.QtWidgets import QApplication
except ImportError:
    print("PyQt6 is required for these tests. Run install_windows.bat first.")
    raise SystemExit(1)

_APP = QApplication.instance() or QApplication([])

import echo_ui.light_app as la  # noqa: E402
from echo_ui.light_shell import WindowButton  # noqa: E402

ALL_MEDIA = [
    ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma",
    ".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".mpeg", ".mpg", ".ts",
]
COPY = Qt.DropAction.CopyAction
NO_BUTTON = Qt.MouseButton.NoButton
NO_MOD = Qt.KeyboardModifier.NoModifier


# ---------------------------------------------------------------- test doubles
class _Signal:
    def __init__(self) -> None:
        self.slots = []

    def connect(self, slot) -> None:
        self.slots.append(slot)


class FakeValidationWorker:
    """Stands in for MediaValidationWorker; records the file instead of decoding it."""
    started: list[str] = []

    def __init__(self, path: str, parent=None) -> None:
        self.path = path
        self.verified = _Signal()
        self.incompatible = _Signal()
        self.finished = _Signal()

    def start(self) -> None:
        FakeValidationWorker.started.append(self.path)

    def isRunning(self) -> bool:  # noqa: N802
        return True


class FakeWorker:
    def isRunning(self) -> bool:  # noqa: N802
        return True


# ---------------------------------------------------------------- fixtures
class Env:
    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="echo_light_drop_test_"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.media = self.tmp / "media"
        self.media.mkdir()
        FakeValidationWorker.started = []
        self._worker_patch = patch.object(la, "MediaValidationWorker", FakeValidationWorker)
        self._worker_patch.start()
        with patch.object(Path, "home", return_value=self.home):
            self.window = la.EchoLightWindow()
        self.window.show()
        _APP.processEvents()

    def close(self) -> None:
        self._worker_patch.stop()
        self.window.hide()
        self.window.deleteLater()
        _APP.processEvents()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def file(self, name: str) -> Path:
        p = self.media / name
        p.write_bytes(b"\0" * 16)
        return p

    def bar_center(self) -> QPointF:
        return self.window._function_bar_rect().center()

    @staticmethod
    def mime(*items) -> QMimeData:
        md = QMimeData()
        urls = [it if isinstance(it, QUrl) else QUrl.fromLocalFile(str(it)) for it in items]
        md.setUrls(urls)
        return md

    def drag_enter(self, md: QMimeData, pos: QPointF | None = None) -> bool:
        pos = self.bar_center() if pos is None else pos
        ev = QDragEnterEvent(QPoint(int(pos.x()), int(pos.y())), COPY, md, NO_BUTTON, NO_MOD)
        _APP.sendEvent(self.window.windowHandle(), ev)
        return _drop_offered(ev)

    def drag_move(self, md: QMimeData, pos: QPointF | None = None) -> bool:
        pos = self.bar_center() if pos is None else pos
        ev = QDragMoveEvent(QPoint(int(pos.x()), int(pos.y())), COPY, md, NO_BUTTON, NO_MOD)
        _APP.sendEvent(self.window.windowHandle(), ev)
        return _drop_offered(ev)

    def drop(self, md: QMimeData, pos: QPointF | None = None) -> bool:
        """Full gesture: drag enters, then the file is released at the same point."""
        pos = self.bar_center() if pos is None else pos
        self.drag_enter(md, pos)
        ev = QDropEvent(QPointF(pos), COPY, md, NO_BUTTON, NO_MOD)
        _APP.sendEvent(self.window.windowHandle(), ev)
        _APP.processEvents()
        return ev.isAccepted()

    def open_browser(self) -> None:
        w = self.window
        w._open_transcription_landing()
        w._landing_anim.stop()
        w._set_landing_progress(1.0)
        w._light_landing_animation_finished()
        _APP.processEvents()
        assert w._landing_open and w._light_file_browser is not None
        assert w._light_file_browser.isVisible(), "file browser did not open"


def _drop_offered(ev) -> bool:
    """True when the cursor would show that a drop is allowed here."""
    return ev.isAccepted() and ev.dropAction() != Qt.DropAction.IgnoreAction


def _run(fn):
    env = Env()
    try:
        fn(env)
    finally:
        env.close()


def _assert_started(env: Env, path: Path) -> None:
    w = env.window
    assert FakeValidationWorker.started == [os.path.abspath(path)], f"started {FakeValidationWorker.started}"
    assert w._light_state == "verifying", f"state is {w._light_state!r}"
    assert w._activity_view == "status" and w._activity_expanded, "the status panel did not open for the verifying file"


def _assert_nothing_started(env: Env) -> None:
    assert FakeValidationWorker.started == [], f"started {FakeValidationWorker.started}"
    assert env.window._light_state != "verifying"


# ---------------------------------------------------------------- setup of drop targets
def test_main_window_accepts_drops():
    _run(lambda env: _assert(env.window.acceptDrops(), "main window does not accept drops"))


def test_window_buttons_do_not_accept_drops():
    def body(env: Env):
        buttons = env.window.findChildren(WindowButton)
        assert len(buttons) == 3, f"expected 3 window buttons, found {len(buttons)}"
        for b in buttons:
            assert not b.acceptDrops(), "a minimize/maximize/close button still accepts drops"
    _run(body)


def test_drop_on_window_button_is_refused():
    def body(env: Env):
        f = env.file("talk.wav")
        btn = env.window.close_btn
        pos = QPointF(btn.geometry().center())
        assert not env.drop(env.mime(f), pos)
        _assert_nothing_started(env)
    _run(body)


# ---------------------------------------------------------------- accepted drops
def test_drag_wav_over_function_bar_is_accepted():
    _run(lambda env: _assert(env.drag_enter(env.mime(env.file("talk.wav"))), "drag of a .wav was refused"))


def test_drag_move_over_function_bar_is_accepted():
    def body(env: Env):
        md = env.mime(env.file("talk.wav"))
        env.drag_enter(md)
        assert env.drag_move(md), "moving a .wav over the Function Bar was refused"
    _run(body)


def test_drop_wav_starts_verification():
    def body(env: Env):
        f = env.file("talk.wav")
        assert env.drop(env.mime(f)), "drop of a .wav was refused"
        _assert_started(env, f)
    _run(body)


def test_every_supported_format_is_accepted():
    def body(env: Env):
        for ext in ALL_MEDIA:
            f = env.file(f"clip{ext}")
            assert env.drag_enter(env.mime(f)), f"drag of {ext} was refused"
    _run(body)
    for ext in ALL_MEDIA:
        def one(env: Env, ext=ext):
            f = env.file(f"clip{ext}")
            assert env.drop(env.mime(f)), f"drop of {ext} was refused"
            _assert_started(env, f)
        _run(one)


def test_uppercase_extension_is_accepted():
    def body(env: Env):
        f = env.file("LOUD.WAV")
        assert env.drop(env.mime(f)), "drop of .WAV was refused"
        _assert_started(env, f)
    _run(body)


def test_multiple_files_uses_last_media_file():
    def body(env: Env):
        first, notes, last, readme = env.file("a.mp3"), env.file("notes.txt"), env.file("b.wav"), env.file("z.txt")
        assert env.drop(env.mime(first, notes, last, readme))
        _assert_started(env, last)
    _run(body)


def test_drop_while_browser_open_closes_browser_and_starts():
    def body(env: Env):
        env.open_browser()
        f = env.file("talk.wav")
        assert env.drop(env.mime(f)), "drop over the open file browser was refused"
        assert not env.window._landing_open, "file browser stayed open after the drop"
        _assert_started(env, f)
    _run(body)


def test_drop_on_browser_search_box_starts_file():
    def body(env: Env):
        env.open_browser()
        box = env.window._light_file_browser.search
        pos = QPointF(box.mapTo(env.window, box.rect().center()))
        f = env.file("talk.wav")
        md = env.mime(f)
        md.setText(str(f))  # some apps send the path as text too; text boxes would take it
        assert env.drop(md, pos), "drop on the browser's search box was refused"
        assert box.text() == "", "the dropped file was typed into the search box"
        _assert_started(env, f)
    _run(body)


def test_file_entering_beside_bar_can_still_be_dropped_on_it():
    def body(env: Env):
        f = env.file("talk.wav")
        md = env.mime(f)
        bar = env.window._function_bar_rect()
        beside = QPointF(bar.left() - 60, bar.center().y())
        assert not env.drag_enter(md, beside), "drop shown as allowed beside the Function Bar"
        assert env.drag_move(md), "moving onto the Function Bar after entering beside it was refused"
        assert env.drop(md), "drop after entering beside the Function Bar was refused"
        _assert_started(env, f)
    _run(body)


# ---------------------------------------------------------------- refused drops
def test_text_file_is_refused():
    def body(env: Env):
        md = env.mime(env.file("notes.txt"))
        assert not env.drag_enter(md), "drag of a .txt was accepted"
        assert not env.drop(md)
        _assert_nothing_started(env)
    _run(body)


def test_folder_is_refused():
    def body(env: Env):
        folder = env.media / "music.mp3"  # a folder with a media-looking name
        folder.mkdir()
        assert not env.drop(env.mime(folder))
        _assert_nothing_started(env)
    _run(body)


def test_missing_file_is_refused():
    def body(env: Env):
        assert not env.drop(env.mime(env.media / "gone.wav"))
        _assert_nothing_started(env)
    _run(body)


def test_web_link_is_refused():
    def body(env: Env):
        assert not env.drop(env.mime(QUrl("https://example.com/talk.wav")))
        _assert_nothing_started(env)
    _run(body)


def test_plain_text_drag_is_refused():
    def body(env: Env):
        md = QMimeData()
        md.setText("C:/talk.wav")
        assert not env.drop(md)
        _assert_nothing_started(env)
    _run(body)


def test_drop_outside_function_bar_is_refused():
    def body(env: Env):
        f = env.file("talk.wav")
        bar = env.window._function_bar_rect()
        below = QPointF(bar.center().x(), bar.bottom() + 40)
        assert not env.drag_enter(env.mime(f), below), "drag outside the Function Bar was accepted"
        assert not env.drop(env.mime(f), below)
        _assert_nothing_started(env)
    _run(body)


def test_drag_refused_while_verifying():
    def body(env: Env):
        first = env.file("first.wav")
        assert env.drop(env.mime(first))
        second = env.mime(env.file("second.wav"))
        assert not env.drag_enter(second), "drag was accepted while a file was being verified"
        assert not env.drop(second)
        assert FakeValidationWorker.started == [os.path.abspath(first)]
    _run(body)


def test_drag_refused_while_transcribing():
    def body(env: Env):
        env.window._transcribe_worker = FakeWorker()
        env.window._light_state = "fast"
        md = env.mime(env.file("talk.wav"))
        assert not env.drag_enter(md), "drag was accepted while transcribing"
        assert not env.drop(md)
        assert FakeValidationWorker.started == []
        env.window._transcribe_worker = None
    _run(body)


# ---------------------------------------------------------------- runner
def _assert(cond, msg):
    assert cond, msg


TESTS = [obj for name, obj in sorted(globals().items()) if name.startswith("test_") and callable(obj)]

if __name__ == "__main__":
    print("Qt mode: real PyQt6 (offscreen)")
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
