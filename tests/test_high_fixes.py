"""Behavior tests for the Tier 2 (High) fixes.

Covers:
  H1  Dragging a media file onto the Function Bar must start verification. The Echo
      Light window itself has to accept drops; the OS-bar buttons must not.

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

from PyQt6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl  # noqa: E402
from PyQt6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

import echo_ui.app as app_mod  # noqa: E402
import echo_ui.light_app as la  # noqa: E402

_APP = QApplication.instance() or QApplication([])


class Env:
    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="echo_light_high_"))
        self.home = self.tmp / "home"
        self.home.mkdir()
        with patch.object(Path, "home", return_value=self.home):
            self.window = la.EchoLightWindow()
        self.window.resize(la.EchoLightWindow.INITIAL_W, la.EchoLightWindow.INITIAL_H)

    def close(self) -> None:
        self.window.deleteLater()
        shutil.rmtree(self.tmp, ignore_errors=True)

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
