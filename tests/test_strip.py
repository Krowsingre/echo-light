"""Tests for the strip-to-Echo-Light pass (tasks S1, S2, S3, S5, S6 in part, S7).

Checks that full Echo Transcriber leftovers are gone, that nothing still refers to
them, that Echo Light still builds a real window without them, and that the new
Light self-test catches the problems it exists to catch. Needs the real PyQt6
(runs offscreen, no window appears). Run directly:
    python tests/test_strip.py
or with pytest.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("ECHO_LIGHT_ROOT", HERE.parent)).resolve()
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

from test_drag_drop import Env, _run  # noqa: E402

THIS_FILE = Path(__file__).resolve()
KEPT_ASSETS = [
    "app_icon.png", "background_square.png", "landing_workspace_reference.png", "brand_top_left.png",
    "window_close.png", "window_close_hover.png", "window_maximize.png", "window_maximize_hover.png",
    "window_minimize.png", "window_minimize_hover.png", "window_restore.png", "window_restore_hover.png",
]
ROOT_ALLOWED = {
    "CHANGELOG.md", "LOCKED_VISUAL_ASSETS.sha256", "README.md", "VERSION.txt", "install_windows.bat",
    "main_light.py", "requirements.txt", "run_echo_light.bat", "self_test_echo_light.bat",
}
# Present in a git checkout, never in the release zip.
REPO_ONLY = {".git", ".gitignore", ".github", "packaging"}
ROOT_DIRS_ALLOWED = {"assets", "docs", "echo_ui", "tests", ".venv", "logs", "__pycache__", ".pytest_cache", ".ruff_cache"}


def _py_sources():
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).parts
        if rel[0] in {".venv", "logs", "__pycache__", "packaging"} or p.resolve() == THIS_FILE or p.name in {"test_shell.py", "test_cleanup.py"}:
            continue
        yield p, p.read_text(encoding="utf-8")


def _assert(cond, msg):
    assert cond, msg


# ---------------------------------------------------------------- S1 launchers + self-test
def test_s1_full_app_launchers_removed():
    for name in ("main.py", "run_windows.bat", "run_windows_debug.bat", "self_test_windows.bat"):
        assert not (ROOT / name).exists(), f"{name} still ships"


def test_s1_only_light_entry_points_remain():
    bats = sorted(p.name for p in ROOT.glob("*.bat"))
    assert bats == ["install_windows.bat", "run_echo_light.bat", "self_test_echo_light.bat"], bats
    text = (ROOT / "self_test_echo_light.bat").read_text(encoding="utf-8")
    assert "main_light.py --self-test" in text, "self_test_echo_light.bat does not run the Light self-test"
    assert "main.py " not in text.replace("main_light.py", "")


def test_s1_self_test_passes_on_this_package():
    from echo_ui import light_selftest as st
    assert st.check_assets(ROOT) == []
    assert st.check_manifest(ROOT) == []


def test_s1_self_test_catches_missing_asset():
    from echo_ui import light_selftest as st
    tmp = Path(tempfile.mkdtemp(prefix="echo_light_selftest_"))
    try:
        shutil.copytree(ROOT / "assets", tmp / "assets")
        shutil.copy(ROOT / "LOCKED_VISUAL_ASSETS.sha256", tmp)
        (tmp / "assets" / "window_close.png").unlink()
        problems = st.check_assets(tmp) + st.check_manifest(tmp)
        assert any("window_close.png" in p for p in problems), problems
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_s1_self_test_catches_changed_asset():
    from echo_ui import light_selftest as st
    tmp = Path(tempfile.mkdtemp(prefix="echo_light_selftest_"))
    try:
        shutil.copytree(ROOT / "assets", tmp / "assets")
        shutil.copy(ROOT / "LOCKED_VISUAL_ASSETS.sha256", tmp)
        target = tmp / "assets" / "app_icon.png"
        target.write_bytes(target.read_bytes() + b"\0")
        problems = st.check_manifest(tmp)
        assert any("app_icon.png" in p for p in problems), problems
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_s1_self_test_catches_missing_module():
    from echo_ui import light_selftest as st
    problems = st.check_imports(["os", "no_such_module_for_echo_light"])
    assert len(problems) == 1 and "no_such_module_for_echo_light" in problems[0], problems


def test_s1_self_test_command_exit_code():
    from echo_ui import light_selftest as st
    missing = [m for m in st.REQUIRED_MODULES if importlib.util.find_spec(m) is None]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    done = subprocess.run([sys.executable, str(ROOT / "main_light.py"), "--self-test"],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    out = done.stdout + done.stderr
    if missing:
        assert done.returncode != 0, "self-test passed although modules are missing: " + ", ".join(missing)
        assert missing[0].split(".")[0] in out, out
    else:
        assert done.returncode == 0, out
        assert "PASS" in out, out


# ---------------------------------------------------------------- S2 parked Explorer host
def test_s2_explorer_modules_removed_and_unreferenced():
    for name in ("windows_explorer_browser.py", "windows_shell_browser_host.py"):
        assert not (ROOT / "echo_ui" / name).exists(), f"{name} still ships"
    for path, text in _py_sources():
        assert "windows_explorer_browser" not in text, f"{path.name} still refers to windows_explorer_browser"
        assert "windows_shell_browser_host" not in text, f"{path.name} still refers to windows_shell_browser_host"


# ---------------------------------------------------------------- S3 model picker
def test_s3_model_catalog_removed_and_unreferenced():
    assert not (ROOT / "echo_ui" / "model_catalog.py").exists(), "model_catalog.py still ships"
    assert not (ROOT / "tests" / "model_catalog_validation.py").exists()
    for path, text in _py_sources():
        assert "model_catalog" not in text, f"{path.name} still refers to model_catalog"
        assert "discover_installed_whisper_models" not in text, f"{path.name} still discovers models"


def test_s3_light_window_still_builds():
    def body(env: Env):
        assert not hasattr(env.window, "_refresh_installed_models"), "model-picker helper still present"
        assert env.window.isVisible()
    _run(body)


# ---------------------------------------------------------------- S5 shortcut registry
def test_s5_registry_has_only_light_shortcuts():
    from echo_ui.shortcuts import FunctionIds, ShortcutIds, build_default_registry
    reg = build_default_registry()
    for gone in ("ESC", "ESC_DOUBLE", "ALT_ESC"):
        assert not hasattr(ShortcutIds, gone), f"ShortcutIds.{gone} still defined"
    for gone in ("FORCE_EXIT_APP", "CANCEL_CURRENT_PROCESS"):
        assert not hasattr(FunctionIds, gone), f"FunctionIds.{gone} still defined"
    assert not any("ESC" in k for k in reg.shortcuts), sorted(reg.shortcuts)
    for keep in (ShortcutIds.ALT_MODE, ShortcutIds.ALT_BACKSPACE, ShortcutIds.ALT_LEFT,
                 ShortcutIds.ALT_RIGHT, ShortcutIds.ALT_ENTER):
        assert reg.shortcuts[keep].active, f"{keep} lost its function"


def test_s5_every_bound_shortcut_does_something_in_light():
    def body(env: Env):
        reg = env.window.shortcut_registry
        bound = [s for s in reg.shortcuts.values() if s.function_designation]
        assert bound, "no shortcuts are bound"
        for s in bound:
            assert reg.functions[s.function_designation].handler is not None, f"{s.designation} has no handler"
        assert not any("ESC" in n for n in reg.shortcuts)
    _run(body)


def test_s5_window_has_no_force_exit_or_cancel_hooks():
    for path, text in _py_sources():
        if path.name == "light_app.py":
            continue
        assert "FORCE_EXIT_APP" not in text and "CANCEL_CURRENT_PROCESS" not in text, path.name
        assert "_force_exit_app" not in text and "_cancel_current_process" not in text, path.name


# ---------------------------------------------------------------- S6 assets (unloaded ones only)
def test_s6_unloaded_background_removed():
    assert not (ROOT / "assets" / "background.png").exists()
    for path, text in _py_sources():
        assert not re.search(r"(?<![\w])background\.png", text), f"{path.name} still names background.png"
    manifest = (ROOT / "LOCKED_VISUAL_ASSETS.sha256").read_text(encoding="utf-8")
    assert "assets/background.png" not in manifest


def test_s6_every_asset_the_code_names_exists():
    pat = re.compile(r"""asset\(\s*["']([^"']+)["']\s*\)""")
    for path, text in _py_sources():
        for name in pat.findall(text):
            assert (ROOT / "assets" / name).is_file(), f"{path.name} loads missing asset {name}"


def test_s6_kept_assets_all_present():
    for name in KEPT_ASSETS:
        assert (ROOT / "assets" / name).is_file(), name


# ---------------------------------------------------------------- S7 package root
def test_s7_package_root_holds_only_light_files():
    files = {p.name for p in ROOT.iterdir() if p.is_file()}
    extra = files - ROOT_ALLOWED - REPO_ONLY
    assert not extra, f"non-shipping files in the package root: {sorted(extra)}"
    dirs = {p.name for p in ROOT.iterdir() if p.is_dir()}
    assert not (dirs - ROOT_DIRS_ALLOWED - REPO_ONLY), sorted(dirs - ROOT_DIRS_ALLOWED - REPO_ONLY)


def test_s7_reference_spec_moved_to_docs():
    assert (ROOT / "docs" / "LANDING_REFERENCE_SPEC.txt").is_file()
    assert not (ROOT / "LANDING_REFERENCE_SPEC.txt").exists()


def test_s7_manifest_lists_exactly_the_kept_assets_and_matches():
    lines = [l for l in (ROOT / "LOCKED_VISUAL_ASSETS.sha256").read_text(encoding="utf-8").splitlines() if l.strip()]
    listed = {}
    for line in lines:
        digest, rel = line.split(None, 1)
        listed[rel.strip()] = digest
    assert set(listed) == {f"assets/{n}" for n in KEPT_ASSETS}, sorted(listed)
    for rel, digest in listed.items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == digest, rel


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
