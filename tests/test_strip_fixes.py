"""Tests for the Tier 3 (Strip to Echo Light) tasks done so far.

  S1  The full Echo Transcriber launchers are gone; Light has its own self-test.
  S2  The parked Windows Explorer host files are gone and nothing imports them.
  S3  The full-app model picker is gone and nothing references it.

Run from the app folder:  python -m pytest tests/test_strip_fixes.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(os.environ.get("ECHO_LIGHT_ROOT", Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SOURCE_SUFFIXES = {".py", ".bat", ".md", ".txt"}


def source_files():
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix in SOURCE_SUFFIXES and "__pycache__" not in path.parts \
                and "logs" not in path.parts and "tests" not in path.parts:
            yield path


# ---------------------------------------------------------------- S1

@pytest.mark.parametrize("name", ["main.py", "run_windows.bat", "run_windows_debug.bat", "self_test_windows.bat"])
def test_s1_full_app_launcher_is_gone(name):
    assert not (ROOT / name).exists()


@pytest.mark.parametrize("name", ["main_light.py", "run_echo_light.bat", "self_test_echo_light.bat"])
def test_s1_light_entry_points_exist(name):
    assert (ROOT / name).is_file()


def test_s1_self_test_passes_on_the_shipped_assets():
    import echo_ui.light_selftest as st
    assert st.check_assets(ROOT / "assets") == []


def test_s1_self_test_reports_a_missing_or_broken_asset(tmp_path):
    import echo_ui.light_selftest as st
    assets = tmp_path / "assets"
    shutil.copytree(ROOT / "assets", assets)
    (assets / "app_icon.png").unlink()
    (assets / "window_close.png").write_bytes(b"not a png")
    failures = st.check_assets(assets)
    assert any("missing asset: app_icon.png" in f for f in failures)
    assert any("window_close.png" in f for f in failures)


def test_s1_self_test_command_runs_and_passes():
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    try:
        done = subprocess.run([sys.executable, "main_light.py", "--self-test"], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        pytest.fail("main_light.py --self-test started the application instead of testing it")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Echo Light self-test: PASS" in done.stdout


# ---------------------------------------------------------------- S2

@pytest.mark.parametrize("name", ["windows_explorer_browser.py", "windows_shell_browser_host.py"])
def test_s2_parked_explorer_file_is_gone(name):
    assert not (ROOT / "echo_ui" / name).exists()


def test_s2_nothing_references_the_explorer_host():
    hits = [str(p.relative_to(ROOT)) for p in source_files()
            if "windows_explorer_browser" in p.read_text(encoding="utf-8", errors="ignore")
            or "windows_shell_browser_host" in p.read_text(encoding="utf-8", errors="ignore")]
    assert hits == []


# ---------------------------------------------------------------- S3

def test_s3_model_picker_file_is_gone():
    assert not (ROOT / "echo_ui" / "model_catalog.py").exists()


def test_s3_nothing_references_the_model_picker():
    hits = [str(p.relative_to(ROOT)) for p in source_files()
            if "model_catalog" in p.read_text(encoding="utf-8", errors="ignore")]
    assert hits == []


def test_s3_app_module_still_imports_without_the_picker():
    import echo_ui.app as app_mod
    assert not hasattr(app_mod, "discover_installed_whisper_models")
    assert not hasattr(app_mod.EchoWindow, "_show_model_menu")
    assert not hasattr(app_mod.EchoWindow, "_refresh_installed_models")
