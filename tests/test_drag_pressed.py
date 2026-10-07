"""Behavior tests for the Function Bar's pressed look while a file is dragged over it.

While a file Echo Light can open is held over the Function Bar, the bar shows the same
pressed state as a mouse press. It returns to normal when the file moves off the bar,
leaves the window, or is dropped.

Uses the drag helpers from test_drag_drop.py, so drags go through Qt's own drop
dispatch. Needs the real PyQt6 (runs offscreen, no window appears). Run directly:
    python tests/test_drag_pressed.py
or with pytest.
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_drag_drop import _APP, Env, FakeWorker, _run  # noqa: E402

from PyQt6.QtCore import QPointF  # noqa: E402
from PyQt6.QtGui import QDragLeaveEvent  # noqa: E402


def _pressed(env: Env) -> bool:
    return bool(env.window._function_pressed)


def _leave_window(env: Env) -> None:
    _APP.sendEvent(env.window.windowHandle(), QDragLeaveEvent())
    _APP.processEvents()


def _off_bar(env: Env) -> QPointF:
    bar = env.window._function_bar_rect()
    return QPointF(bar.center().x(), bar.bottom() + 40)


def _bar_image(env: Env):
    env.window.update()
    _APP.processEvents()
    return env.window.grab(env.window._function_bar_rect().toAlignedRect()).toImage()


# ---------------------------------------------------------------- pressed while held
def test_bar_presses_when_file_enters():
    def body(env: Env):
        assert not _pressed(env)
        env.drag_enter(env.mime(env.file("talk.wav")))
        assert _pressed(env), "Function Bar did not press when a file was dragged onto it"
    _run(body)


def test_bar_stays_pressed_while_file_moves_over_it():
    def body(env: Env):
        md = env.mime(env.file("talk.wav"))
        env.drag_enter(md)
        bar = env.window._function_bar_rect()
        for x in (bar.left() + 10, bar.center().x(), bar.right() - 10):
            env.drag_move(md, QPointF(x, bar.center().y()))
            assert _pressed(env), "Function Bar released while the file was still over it"
    _run(body)


def test_pressed_look_matches_mouse_press():
    def body(env: Env):
        normal = _bar_image(env)
        env.window._function_pressed = True  # what a mouse press sets
        mouse_pressed = _bar_image(env)
        env.window._function_pressed = False
        assert mouse_pressed != normal, "mouse-pressed look is not different from normal"
        env.drag_enter(env.mime(env.file("talk.wav")))
        drag_pressed = _bar_image(env)
        assert drag_pressed == mouse_pressed, "drag-pressed look differs from the mouse-pressed look"
    _run(body)


# ---------------------------------------------------------------- released
def test_bar_releases_when_file_moves_off():
    def body(env: Env):
        md = env.mime(env.file("talk.wav"))
        env.drag_enter(md)
        env.drag_move(md, _off_bar(env))
        assert not _pressed(env), "Function Bar stayed pressed after the file moved off it"
    _run(body)


def test_bar_presses_again_when_file_moves_back():
    def body(env: Env):
        md = env.mime(env.file("talk.wav"))
        env.drag_enter(md, _off_bar(env))
        assert not _pressed(env)
        env.drag_move(md)
        assert _pressed(env), "Function Bar did not press when the file moved back onto it"
        env.drag_move(md, _off_bar(env))
        env.drag_move(md)
        assert _pressed(env)
    _run(body)


def test_bar_releases_when_file_leaves_window():
    def body(env: Env):
        env.drag_enter(env.mime(env.file("talk.wav")))
        _leave_window(env)
        assert not _pressed(env), "Function Bar stayed pressed after the file left the window"
    _run(body)


def test_bar_releases_when_file_is_dropped():
    def body(env: Env):
        f = env.file("talk.wav")
        assert env.drop(env.mime(f))
        assert not _pressed(env), "Function Bar stayed pressed after the drop"
        assert env.window._light_state == "verifying"
    _run(body)


def test_mouse_click_still_works_after_a_drag():
    def body(env: Env):
        md = env.mime(env.file("talk.wav"))
        env.drag_enter(md)
        _leave_window(env)
        assert not _pressed(env)
        assert not env.window._function_press_armed, "a drag must not arm a mouse click"
    _run(body)


# ---------------------------------------------------------------- never pressed
def test_text_file_does_not_press():
    def body(env: Env):
        env.drag_enter(env.mime(env.file("notes.txt")))
        assert not _pressed(env), "a .txt the bar refuses still pressed it"
    _run(body)


def test_does_not_press_while_transcribing():
    def body(env: Env):
        env.window._transcribe_worker = FakeWorker()
        env.window._light_state = "fast"
        env.drag_enter(env.mime(env.file("talk.wav")))
        assert not _pressed(env), "Function Bar pressed while a job was running"
        env.window._transcribe_worker = None
    _run(body)


def test_does_not_press_while_browser_open():
    def body(env: Env):
        env.open_browser()
        env.drag_enter(env.mime(env.file("talk.wav")))
        assert not _pressed(env), "pressed look was drawn over the open file browser"
    _run(body)


# ---------------------------------------------------------------- runner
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
