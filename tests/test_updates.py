"""Tests for in-app updates: the button, the update on launch switch, the card that
updates happen inside, what is remembered between runs, and that only a verified
installer is ever started.

A small web server on this PC stands in for GitHub, and nothing is installed.
Needs the real PyQt6 (runs offscreen, no window appears). Run directly:
    python tests/test_updates.py
or with pytest.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from test_drag_drop import _APP, Env, FakeWorker, la  # noqa: E402

from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

from echo_ui import APP_VERSION, updater  # noqa: E402
from echo_ui.light_splash import SplashCard  # noqa: E402
from echo_ui.light_updates import UpdateControls  # noqa: E402

INSTALLER = b"stand-in installer" * 50_000
CHECK, UPDATE = "CHECK FOR UPDATES", "UPDATE NOW"


class FakeGitHub:
    def __init__(self) -> None:
        self.tag: str | None = "v99.0.0"  # None: no releases yet
        self.digest = "sha256:" + hashlib.sha256(INSTALLER).hexdigest()
        self.asset_name = updater.INSTALLER_NAME
        self.requests: list[str] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                outer.requests.append(self.path)
                if self.path == "/latest" and outer.tag is None:
                    self.send_error(404)
                    return
                body = INSTALLER if self.path != "/latest" else json.dumps({
                    "tag_name": outer.tag,
                    "assets": [{"name": outer.asset_name, "digest": outer.digest,
                                "browser_download_url": outer.base + "download/" + outer.asset_name}],
                }).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_port}/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def downloads(self) -> int:
        return sum(path != "/latest" for path in self.requests)


class FakeInstaller:
    def poll(self):
        return None


def _run(body) -> None:
    github = FakeGitHub()
    started: list[Path] = []
    closed: list[bool] = []
    said: list[str] = []
    real_say = SplashCard.say

    def start(path, picture, place):
        started.append(path)
        assert picture.read_bytes()[:2] == b"BM", "the installer needs a picture of the card"
        return FakeInstaller()

    def say(card, label, progress):
        said.append(label)
        real_say(card, label, progress)

    env = Env()
    try:
        with patch.object(updater, "LATEST_RELEASE_URL", github.base + "latest"), \
             patch.object(updater, "DOWNLOAD_PREFIX", github.base + "download/"), \
             patch.object(updater, "start_installer", start), \
             patch.object(updater, "installer_card_shown", lambda: True), \
             patch.object(SplashCard, "say", say), \
             patch.object(SplashCard, "AT_LEAST_MS", 0), patch.object(SplashCard, "HOLD_MS", 0), \
             patch.object(la.EchoLightWindow, "close_for_update", lambda self: closed.append(True)):
            env.github, env.started, env.closed, env.said = github, started, closed, said
            body(env)
            assert len(started) == len(closed), "Echo Light must close exactly when an installer starts"
    finally:
        env.close()
        github.server.shutdown()
        github.server.server_close()


def _reopen(env) -> None:
    """Close the window and open a new one, with the same settings on disk."""
    env.window.hide()
    env.window.deleteLater()
    with patch.object(Path, "home", return_value=env.home):
        env.window = la.EchoLightWindow()
    env.window.show()
    _APP.processEvents()


def _open(env) -> SplashCard:
    """Open Echo Light as run() does for the installed app, card first."""
    env.window.hide()
    env.window.deleteLater()
    env.closed.clear()
    env.said.clear()
    card = SplashCard(APP_VERSION)
    card.show()
    with patch.object(Path, "home", return_value=env.home):
        env.window = la.EchoLightWindow()
    la._open_window(card, env.window, True)
    deadline = time.monotonic() + 15
    while not env.window.isVisible() and not env.closed:
        assert time.monotonic() < deadline, "Echo Light never opened"
        _APP.processEvents()
        time.sleep(0.005)
    return card


def _button(env):
    return env.window.updates.button


def _switch(env):
    return env.window.updates.switch


def _click(widget) -> None:
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=QPoint(widget.width() - 12, widget.height() // 2))


def _settle(env) -> None:
    deadline = time.monotonic() + 15
    while env.window.updates._busy and not env.closed:
        assert time.monotonic() < deadline, "the update did not finish"
        _APP.processEvents()
        time.sleep(0.005)


def _check(env) -> None:
    _click(_button(env))
    _settle(env)


# ---------------------------------------------------------------- the button
def test_button_says_update_now_once_an_update_is_found():
    def body(env):
        assert _button(env).text() == CHECK
        _check(env)
        assert _button(env).text() == UPDATE
        assert not env.started and not env.github.downloads(), "checking must not install anything"
    _run(body)


def test_update_now_survives_closing_and_reopening():
    def body(env):
        _check(env)
        for _ in range(2):
            _reopen(env)
            assert _button(env).text() == UPDATE
    _run(body)


def test_update_now_installs_the_verified_download():
    def body(env):
        _check(env)
        _reopen(env)
        _check(env)
        assert len(env.started) == 1 and env.started[0].read_bytes() == INSTALLER
    _run(body)


def test_button_returns_to_check_after_the_update_is_installed():
    def body(env):
        _check(env)
        _check(env)
        with patch.object(la, "APP_VERSION", "v99.0.0 Alpha"):
            _reopen(env)
        assert _button(env).text() == CHECK
        assert not list((env.home / "AppData/Local/Echo Light/updates").glob("*")), "the installer was left behind"
    _run(body)


def test_no_update_when_the_latest_release_is_not_newer():
    def body(env):
        for tag in (APP_VERSION.split()[0], "v0.0.1", None, "nightly"):
            env.github.tag = tag
            _check(env)
            assert _button(env).text() == CHECK, tag
            assert "UP TO DATE" in env.window._activity_message, tag
    _run(body)


def test_a_release_without_an_installer_is_not_offered():
    def body(env):
        env.github.asset_name = "notes.txt"
        _check(env)
        assert _button(env).text() == CHECK
    _run(body)


def test_a_download_that_does_not_match_is_never_started():
    def body(env):
        env.github.digest = "sha256:" + "0" * 64
        _check(env)
        _check(env)
        assert env.github.downloads() == 1 and not env.started
        assert _button(env).text() == UPDATE
        assert "DID NOT DOWNLOAD CORRECTLY" in env.window._activity_message
    _run(body)


def test_offline_keeps_a_known_update():
    def body(env):
        _check(env)
        with patch.object(updater, "LATEST_RELEASE_URL", "http://127.0.0.1:1/latest"):
            _check(env)
        assert _button(env).text() == UPDATE and _button(env).isEnabled()
        assert "COULD NOT REACH GITHUB" in env.window._activity_message
    _run(body)


def test_update_now_waits_for_a_running_transcription():
    def body(env):
        _check(env)
        env.window._transcribe_worker = FakeWorker()
        _click(_button(env))
        assert not env.window.updates._busy and not env.started
        assert "TRANSCRIPTION" in env.window._activity_message
        env.window._transcribe_worker = None
    _run(body)


# ---------------------------------------------------------------- update on launch
def test_update_on_launch_is_on_by_default_and_remembered():
    def body(env):
        assert _switch(env).isChecked()
        _click(_switch(env))
        _reopen(env)
        assert not _switch(env).isChecked()
        _click(_switch(env))
        _reopen(env)
        assert _switch(env).isChecked()
    _run(body)


def test_opening_installs_a_new_version_inside_the_card():
    def body(env):
        _open(env)
        assert len(env.started) == 1 and not env.window.isVisible(), "the window must not show before the update"
        assert env.said[0] == "Looking for updates…" and env.said[-1] == "Installing…"
        assert "Updating to 99.0.0… 100%" in env.said, env.said
    _run(body)


def test_opening_after_an_update_says_so():
    def body(env):
        _open(env)
        with patch.object(la, "APP_VERSION", "v99.0.0 Alpha"):
            _open(env)
        assert env.said[0] == "Updated to 99.0.0" and env.window.isVisible()
        _open(env)
        assert "Updated to 99.0.0" not in env.said, "it is only said once"
        env.closed.append(True)
    _run(body)


def test_opening_does_not_look_when_switched_off():
    def body(env):
        _click(_switch(env))
        _open(env)
        assert env.window.isVisible() and not env.github.requests
    _run(body)


def test_an_update_that_does_not_take_is_reported_and_not_repeated():
    def body(env):
        _open(env)
        for _ in range(2):  # opens again, still the old version
            _open(env)
            assert env.window.isVisible() and _button(env).text() == UPDATE
        assert len(env.started) == 1, "the app would restart in a loop"
        env.closed.append(True)
    _run(body)


def test_opening_offline_just_opens():
    def body(env):
        with patch.object(updater, "LATEST_RELEASE_URL", "http://127.0.0.1:1/latest"):
            _open(env)
        assert env.window.isVisible() and not env.window._activity_message and _button(env).text() == CHECK
    _run(body)


def test_opening_does_not_wait_long_for_github():
    def body(env):
        real = updater.find_update
        with patch.object(UpdateControls, "LOOK_WAIT_MS", 50), \
             patch.object(updater, "find_update", lambda v: (time.sleep(0.6), real(v))[1]):
            _open(env)
            assert env.window.updates._busy, "it waited for the answer"
            _settle(env)
        assert not env.started and _button(env).text() == UPDATE, "a late update is offered, not installed"
        assert "IS AVAILABLE" in env.window._activity_message
    _run(body)


def test_update_now_swaps_the_window_for_the_card_and_back_if_it_fails():
    def body(env):
        _check(env)
        env.github.digest = "sha256:" + "0" * 64
        _click(_button(env))
        assert not env.window.isVisible() and env.window.updates._card.isVisible()
        _settle(env)
        assert env.window.isVisible() and env.window.updates._card is None
    _run(body)


# ---------------------------------------------------------------- details
def test_controls_hide_while_the_file_browser_is_open():
    def body(env):
        env.window._set_landing_progress(1.0)
        assert not _button(env).isVisible() and not _switch(env).isVisible()
        env.window._set_landing_progress(0.0)
        assert _button(env).isVisible() and _switch(env).isVisible()
    _run(body)


def test_versions_compare_as_numbers():
    assert updater.is_newer("v0.0.10", "v0.0.9 Alpha")
    assert not updater.is_newer("v0.0.9", "v0.0.9 Alpha")
    assert not updater.is_newer("latest", "v0.0.9 Alpha")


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
