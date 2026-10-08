"""Tests for Echo Light's own window shell (task S4) and the asset cleanup it unlocks (rest of S6).

Echo Light used to inherit the full Echo Transcriber window (echo_ui/app.py). Its shell
now lives in echo_ui/light_shell.py and app.py is gone. These tests check that the full
app's leftovers are really gone and that the window behaviors Light keeps still work:
dragging, aspect-locked resizing, the OS buttons, Alt navigation and the Function Bar /
Landing expansion. Real mouse and key events are sent to the window. Needs the real
PyQt6 (runs offscreen, no window appears). Run directly:
    python tests/test_shell.py
or with pytest.
"""
from __future__ import annotations

import ast
import os
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = Path(os.environ.get("ECHO_LIGHT_ROOT", HERE.parent)).resolve()
sys.path.insert(0, str(ROOT))

from test_drag_drop import _APP, Env, _run  # noqa: E402
from test_strip import KEPT_ASSETS, _py_sources  # noqa: E402

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QKeyEvent, QMouseEvent  # noqa: E402

LEFT = Qt.MouseButton.LeftButton
NONE = Qt.MouseButton.NoButton
NO_MOD = Qt.KeyboardModifier.NoModifier

GONE_METHODS = [
    "_outline_section_rects", "_tset_rects", "_start_or_cancel_transcription", "_handle_tpage_click",
    "_source_save_control_rects", "_choose_transcription_source", "_choose_transcription_save_to",
    "_show_language_menu", "_show_model_menu", "_supported_transcription_languages",
    "_selected_installed_model", "_refresh_installed_models", "_on_transcribe_progress",
    "_on_transcribe_status", "_on_transcribe_complete", "_on_transcribe_failed",
    "_on_transcribe_thread_finished", "_log_render_diagnostics", "_brand_native_pixmap",
    "_supported_brand_dpr", "_physical_edge_metrics", "_button_glyph_rect_for_diagnostics",
]
GONE_STATE = [
    "_tpage_icons", "_landing_section_background", "_brand_master", "_brand_native_cache",
    "_landing_page", "_tab_pressed_key", "_tab_press_origin_key", "_tab_press_armed",
    "_transcript_segments", "_transcribe_formats", "_transcribe_language", "_transcribe_model",
    "_transcribe_model_key", "_render_diag_counter",
]
GONE_CONSTANTS = [
    "UPLOAD_BAR_H", "UPLOAD_BAR_INSET", "UPLOAD_BAR_DASH", "SESSION_BAR_ZERO_H", "SESSION_BAR_THREE_ROW_H",
    "SESSION_SLOT_TOP", "SESSION_SLOT_BOTTOM", "SESSION_ROW_DIVIDER_COLOR", "SESSION_HEADER_LEFT_INSET",
    "SESSION_VIEW_ALL_ENABLED", "LANDING_REFERENCE_W", "LANDING_REFERENCE_H", "LANDING_REFERENCE_LEFT",
    "TITLE_ZONE_H",
]


def _mouse(env: Env, kind, pos: QPointF, button=LEFT, global_offset=QPointF(300, 200)):
    glob = pos + global_offset
    buttons = LEFT if kind != QEvent.Type.MouseButtonRelease and button == LEFT else NONE
    ev = QMouseEvent(kind, pos, pos, glob, button, buttons, NO_MOD)
    _APP.sendEvent(env.window, ev)
    _APP.processEvents()
    return ev


def _press(env, pos, **kw):
    return _mouse(env, QEvent.Type.MouseButtonPress, pos, **kw)


def _move(env, pos, **kw):
    return _mouse(env, QEvent.Type.MouseMove, pos, **kw)


def _release(env, pos, **kw):
    return _mouse(env, QEvent.Type.MouseButtonRelease, pos, **kw)


def _empty_spot(env: Env) -> QPointF:
    """A point on bare background: clear of the bars, the buttons and the resize margin."""
    w = env.window
    return QPointF(60, w.height() - 60)


# ---------------------------------------------------------------- S4: full app is gone
def test_s4_app_py_deleted_and_unreferenced():
    assert not (ROOT / "echo_ui" / "app.py").exists(), "echo_ui/app.py still ships"
    for path, text in _py_sources():
        if path.name == "test_shell.py":
            continue
        assert "echo_ui.app" not in text and "from .app" not in text, f"{path.name} still imports the full app"
        assert "EchoWindow" not in text, f"{path.name} still names EchoWindow"


def test_s4_shell_module_holds_the_shared_classes():
    from echo_ui import light_shell as ls
    for name in ("WindowButton", "MicButton", "GlassPanelSurface", "TranscriptionWorker", "LightShell"):
        assert hasattr(ls, name), f"light_shell lacks {name}"
    assert not hasattr(ls, "run"), "light_shell still has the full app's run()"


def test_s4_light_window_builds_on_the_shell():
    import echo_ui.light_app as la
    from echo_ui import light_shell as ls
    names = [c.__name__ for c in la.EchoLightWindow.__mro__]
    assert "LightShell" in names, names
    assert "EchoWindow" not in names, names
    assert issubclass(la.EchoLightWindow, ls.LightShell)


def test_s4_window_title_is_echo_light():
    from echo_ui import light_shell as ls
    tree = ast.parse((ROOT / "echo_ui" / "light_shell.py").read_text(encoding="utf-8"))
    titles = [n.args[0].value for n in ast.walk(tree)
              if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "setWindowTitle"
              and n.args and isinstance(n.args[0], ast.Constant)]
    assert titles == ["Echo Light"], titles
    assert ls  # imported


# ---------------------------------------------------------------- S4: nothing from the full app is left
def test_s4_full_app_methods_are_gone():
    from echo_ui.light_app import EchoLightWindow
    left = [m for m in GONE_METHODS if hasattr(EchoLightWindow, m)]
    assert not left, f"full-app methods still present: {left}"


def test_s4_full_app_state_is_gone():
    def body(env: Env):
        left = [a for a in GONE_STATE if hasattr(env.window, a)]
        assert not left, f"full-app state still present: {left}"
    _run(body)


def test_s4_full_app_constants_are_gone():
    from echo_ui.light_app import EchoLightWindow
    left = [c for c in GONE_CONSTANTS if hasattr(EchoLightWindow, c)]
    assert not left, f"full-app constants still present: {left}"


def test_s4_shell_has_no_file_dialogs_menus_or_model_code():
    text = (ROOT / "echo_ui" / "light_shell.py").read_text(encoding="utf-8")
    for token in ("QFileDialog", "QMenu", "model_catalog", "installed_models", "faster_whisper", "tpage", "\"TXT\"",
                  "RENDER_LOG", "brand_variants", "brand_top_left_master"):
        assert token not in text, f"light_shell still contains {token!r}"


def test_s4_render_diagnostics_removed():
    text = (ROOT / "echo_ui" / "logging_setup.py").read_text(encoding="utf-8")
    assert "render_diagnostics" not in text and "echo.render" not in text, "render diagnostics log still set up"
    for path, src in _py_sources():
        if path.name != "test_shell.py":
            assert "echo.render" not in src, f"{path.name} still uses the render log"


# ---------------------------------------------------------------- S6: assets, the part S4 unlocks
def test_s6_assets_folder_holds_exactly_the_twelve_loaded_assets():
    entries = sorted(p.name for p in (ROOT / "assets").iterdir())
    assert entries == sorted(KEPT_ASSETS), f"assets folder holds: {entries}"


def test_s6_removed_assets_are_not_named_anywhere():
    gone = ["landing_section_background", "brand_top_left_master", "tpage_icon_", "brand_variants"]
    for path, text in _py_sources():
        if path.name == "test_shell.py":
            continue
        for token in gone:
            assert token not in text, f"{path.name} still names {token}"


# ---------------------------------------------------------------- window behavior Light keeps
def test_dragging_bare_background_moves_the_window():
    def body(env: Env):
        w = env.window
        start = w.pos()
        p = _empty_spot(env)
        _press(env, p)
        _move(env, p + QPointF(40, 25))
        _release(env, p + QPointF(40, 25))
        assert w.pos() == start + QPoint(40, 25), f"window at {w.pos()} not {start + QPoint(40, 25)}"
    _run(body)


def test_move_without_a_press_does_not_drag():
    def body(env: Env):
        w = env.window
        start = w.pos()
        _move(env, _empty_spot(env) + QPointF(40, 25), button=NONE)
        assert w.pos() == start
    _run(body)


def test_dragging_a_right_edge_resizes_and_keeps_the_aspect():
    def body(env: Env):
        w = env.window
        w.setGeometry(100, 100, w.INITIAL_W, w.INITIAL_H)
        _APP.processEvents()
        start_w = w.width()
        p = QPointF(w.width() - 3, w.height() / 2)
        _press(env, p)
        _move(env, p + QPointF(120, 0))
        _release(env, p + QPointF(120, 0))
        assert w.width() == start_w + 120, w.width()
        assert abs(w.width() / w.height() - w.ASPECT) < 0.01, (w.width(), w.height())
    _run(body)


def test_resize_never_goes_below_the_minimum():
    def body(env: Env):
        w = env.window
        w.setGeometry(100, 100, w.INITIAL_W, w.INITIAL_H)
        _APP.processEvents()
        p = QPointF(w.width() - 3, w.height() / 2)
        _press(env, p)
        _move(env, p + QPointF(-5000, 0))
        _release(env, p + QPointF(-5000, 0))
        assert w.width() >= w.MIN_W and w.height() >= w.MIN_H, (w.width(), w.height())
    _run(body)


def test_maximize_button_toggles_maximized_and_its_icon():
    def body(env: Env):
        w = env.window
        before = w.max_btn._default_name
        w._toggle_maximize()
        _APP.processEvents()
        assert w.isMaximized()
        assert w.max_btn._default_name != before, "maximize button kept its maximize icon"
        w._toggle_maximize()
        _APP.processEvents()
        assert not w.isMaximized()
        assert w.max_btn._default_name == before
    _run(body)


def test_window_buttons_sit_in_the_top_right_in_order():
    def body(env: Env):
        w = env.window
        assert w.min_btn.x() < w.max_btn.x() < w.close_btn.x() < w.width()
        assert w.close_btn.y() < 60
    _run(body)


def test_alt_mode_moves_a_keyboard_selection_across_the_os_buttons():
    def body(env: Env):
        w = env.window

        def key(kind, k, mods=NO_MOD):
            ev = QKeyEvent(kind, k, mods)
            return w.eventFilter(w, ev)

        assert key(QEvent.Type.KeyPress, Qt.Key.Key_Alt), "Alt press not consumed"
        assert w._alt_mode
        assert key(QEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
        assert w._os_selection_index == len(w._os_buttons()) - 1
        assert key(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
        assert w._os_selection_index == 0
        assert key(QEvent.Type.KeyRelease, Qt.Key.Key_Alt)
        assert not w._alt_mode and w._os_selection_index is None
    _run(body)


def test_alt_backspace_restores_the_default_window_size():
    def body(env: Env):
        w = env.window
        original = (w.width(), w.height())
        w.resize(original[0] + 120, original[1] + 70)
        _APP.processEvents()
        assert (w.width(), w.height()) != original
        w._reset_default_geometry()
        _APP.processEvents()
        assert (w.width(), w.height()) == original, (w.width(), w.height())
    _run(body)


def test_clicking_the_function_bar_opens_the_file_landing():
    def body(env: Env):
        w = env.window
        p = w._function_bar_rect().center()
        _press(env, p)
        assert w._function_pressed, "bar did not press"
        _release(env, p)
        assert w._landing_open, "click on the Function Bar did not open the landing"
        assert not w._function_pressed
    _run(body)


def test_pressing_inside_the_open_landing_never_drags_the_window():
    def body(env: Env):
        env.open_browser()
        w = env.window
        start = w.pos()
        r = w._landing_rect()
        p = QPointF(r.left() + 5, r.top() + 5)  # the margin strip outside the file browser
        ev = _press(env, p)
        _move(env, p + QPointF(60, 40))
        _release(env, p + QPointF(60, 40))
        assert ev.isAccepted()
        assert w.pos() == start, "pressing inside the landing dragged the window"
        assert w._landing_open, "pressing in the landing margin closed the landing"
    _run(body)


def test_landing_margin_has_no_hidden_tab_exit():
    """The full app's tabs sat in the top-right of the landing and a click there closed it."""
    def body(env: Env):
        env.open_browser()
        w = env.window
        r = w._landing_rect()
        p = QPointF(r.right() - 6, r.top() + 6)
        _press(env, p)
        ev = _release(env, p)
        assert ev.isAccepted()
        assert w._landing_open, "a click in the landing's top-right margin closed the landing"
    _run(body)


def test_pressing_outside_the_landing_still_starts_a_window_drag():
    def body(env: Env):
        env.open_browser()
        w = env.window
        start = w.pos()
        p = QPointF(w._landing_rect().left() / 2 + 4, w.height() / 2)  # strip left of the landing, clear of the resize margin
        assert w.RESIZE_GRAB_MARGIN < p.x() < w._landing_rect().left(), p
        _press(env, p)
        _move(env, p + QPointF(30, 10))
        _release(env, p + QPointF(30, 10))
        assert w.pos() == start + QPoint(30, 10), f"window at {w.pos()}"
        assert w._landing_open, "dragging from outside the landing closed it"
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
