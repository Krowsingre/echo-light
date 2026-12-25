"""Tests for the Tier 3 (Strip to Echo Light) tasks done so far.

  S1  The full Echo Transcriber launchers are gone; Light has its own self-test.
  S2  The parked Windows Explorer host files are gone and nothing imports them.
  S3  The full-app model picker is gone and nothing references it.
  S5  The shortcut registry holds only keys Echo Light uses; each one does something.
  S7  The package root holds only Light's own files, with a manifest of its 12 assets.
  S8  The README describes Echo Light as it works now.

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


# ---------------------------------------------------------------- S5

def test_s5_registry_has_no_escape_shortcuts_or_force_quit_functions():
    from echo_ui.shortcuts import FunctionIds, ShortcutIds, build_default_registry
    registry = build_default_registry()
    for name in ("ESC", "ESC_DOUBLE", "ALT_ESC"):
        assert not hasattr(ShortcutIds, name)
    for name in ("FORCE_EXIT_APP", "CANCEL_CURRENT_PROCESS"):
        assert not hasattr(FunctionIds, name)
    assert not any("ESC" in designation for designation in registry.shortcuts)


def test_s5_alt_navigation_shortcuts_are_kept():
    from echo_ui.shortcuts import ShortcutIds, build_default_registry
    registry = build_default_registry()
    for name in ("ALT_MODE", "ALT_BACKSPACE", "ALT_LEFT", "ALT_RIGHT", "ALT_ENTER"):
        assert registry.shortcuts[getattr(ShortcutIds, name)].active


def test_s5_every_active_shortcut_has_a_working_handler_in_light(tmp_path):
    from unittest.mock import patch
    from PyQt6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    import echo_ui.light_app as la
    home = tmp_path / "home"
    (home / "Documents").mkdir(parents=True)
    with patch.object(Path, "home", return_value=home), \
            patch.object(la, "documents_dir", lambda: home / "Documents", create=True):
        window = la.EchoLightWindow()
    try:
        registry = window.shortcut_registry
        active = [s for s in registry.shortcuts.values() if s.active]
        assert active, "no active shortcuts"
        for spec in active:
            assert registry.functions[spec.function_designation].handler is not None, spec.designation
    finally:
        window.deleteLater()


def test_s5_removed_force_exit_and_cancel_handlers_are_gone_from_the_shell():
    import echo_ui.app as app_mod
    for name in ("_force_exit_app", "_cancel_current_process", "set_current_process_cancel_handler"):
        assert not hasattr(app_mod.EchoWindow, name)


# ---------------------------------------------------------------- S7

KEPT_ASSETS = {
    "app_icon.png", "background_square.png", "brand_top_left.png", "landing_workspace_reference.png",
    "window_close.png", "window_close_hover.png", "window_maximize.png", "window_maximize_hover.png",
    "window_minimize.png", "window_minimize_hover.png", "window_restore.png", "window_restore_hover.png",
}


@pytest.mark.parametrize("name", ["shell_preview.png", "fbar_reference_preview.png", "UPDATE_26_BUTTON_STATES.png",
                                  "DIAGNOSTIC_INSTRUCTIONS.txt", "APPROVED_BACKGROUND.sha256",
                                  "LANDING_REFERENCE_SPEC.txt"])
def test_s7_non_shipping_file_is_not_in_the_package_root(name):
    assert not (ROOT / name).exists()


def test_s7_landing_spec_is_kept_under_docs():
    assert (ROOT / "docs" / "LANDING_REFERENCE_SPEC.txt").is_file()


def test_s7_package_root_holds_only_lights_own_files():
    allowed = {"CHANGELOG.md", "LOCKED_VISUAL_ASSETS.sha256", "README.md", "VERSION.txt", "assets", "docs",
               "echo_ui", "install_windows.bat", "logs", "main_light.py", "requirements.txt",
               "run_echo_light.bat", "self_test_echo_light.bat", "tests"}
    present = {p.name for p in ROOT.iterdir() if not p.name.startswith(".") and p.name != "__pycache__"}
    assert present <= allowed, sorted(present - allowed)


def test_s7_manifest_lists_exactly_the_twelve_kept_assets_and_they_match():
    import hashlib
    lines = [l for l in (ROOT / "LOCKED_VISUAL_ASSETS.sha256").read_text(encoding="utf-8").splitlines() if l.strip()]
    listed = {}
    for line in lines:
        digest, rel = line.split(None, 1)
        listed[Path(rel.strip()).name] = (digest, ROOT / rel.strip())
    assert set(listed) == KEPT_ASSETS
    for name, (digest, path) in listed.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name


def test_s7_self_test_detects_a_changed_asset(tmp_path):
    import echo_ui.light_selftest as st
    copy = tmp_path / "pkg"
    shutil.copytree(ROOT / "assets", copy / "assets")
    shutil.copy(ROOT / "LOCKED_VISUAL_ASSETS.sha256", copy)
    assert st.check_manifest(copy) == []
    data = bytearray((copy / "assets" / "app_icon.png").read_bytes())
    data[-1] ^= 0xFF
    (copy / "assets" / "app_icon.png").write_bytes(bytes(data))
    assert any("app_icon.png" in f for f in st.check_manifest(copy))


# ---------------------------------------------------------------- S8

def readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_s8_readme_describes_the_installer_download_and_self_test():
    text = readme()
    assert "downloads the Whisper Small speech model" in text
    assert "self_test_echo_light.bat" in text
    assert "install_windows.bat" in text


def test_s8_readme_no_longer_says_the_first_transcription_downloads_the_model():
    assert "first transcription downloads" not in readme().lower()


def test_s8_readme_mentions_no_full_app_features():
    text = readme().lower()
    for word in ("echo transcriber", "run_windows", "main.py", "live transcription", "recent sessions",
                 "model picker", "select model"):
        assert word not in text, word


def test_s8_readme_names_the_real_documents_location_and_logs():
    text = readme()
    assert "Documents" in text and "OneDrive" in text
    assert "`logs`" in text


def test_s8_changelog_records_the_unreleased_changes():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Unreleased" in text
