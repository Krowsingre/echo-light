"""Tests for the last strip tasks: S8 (README), S9 (tests) and S10 (dead code in Light).

These read the source and the README, so they need no PyQt6 window. Run directly:
    python tests/test_cleanup.py
or with pytest.
"""
from __future__ import annotations

import ast
import inspect
import os
import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("ECHO_LIGHT_ROOT", HERE.parent)).resolve()
sys.path.insert(0, str(ROOT))

PKG = ROOT / "echo_ui"
LIGHT_MODULES = ["light_app.py", "light_file_browser.py", "light_shell.py"]
# Names that were assigned but never read, or only existed for the full app.
DEAD_NAMES = ["_light_message", "_light_started", "_discard_on_finish", "_selected_media_paths",
              "_save_dir", "AUDIO_EXTENSIONS", "VIDEO_EXTENSIONS"]


def _tree(name: str) -> ast.Module:
    return ast.parse((PKG / name).read_text(encoding="utf-8"))


def _classes(tree: ast.Module):
    return [n for n in tree.body if isinstance(n, ast.ClassDef)]


# ---------------------------------------------------------------- S10: dead code
def test_s10_no_unused_imports():
    for path in sorted(PKG.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        lines = source.splitlines()
        imported = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)) and "noqa: F401" in lines[node.lineno - 1]:
                continue  # imported on purpose to check that it loads
            if isinstance(node, ast.Import):
                for a in node.names:
                    imported[(a.asname or a.name).split(".")[0]] = node.lineno
            elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
                for a in node.names:
                    imported[a.asname or a.name] = node.lineno
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        used |= {n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
        # names listed in __all__ or re-exported by __init__ count as used
        exported = set(re.findall(r"['\"](\w+)['\"]", " ".join(
            ast.get_source_segment(path.read_text(encoding="utf-8"), n) or ""
            for n in ast.walk(tree) if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "__all__" for t in n.targets))))
        unused = sorted(n for n in imported if n not in used and n not in exported)
        assert not unused, f"{path.name} imports names it never uses: {unused}"


def test_s10_no_method_defined_twice_in_a_class():
    for name in LIGHT_MODULES:
        for cls in _classes(_tree(name)):
            seen: dict[str, int] = {}
            for node in cls.body:
                if isinstance(node, ast.FunctionDef):
                    # a property setter legitimately repeats its name
                    if any(isinstance(d, ast.Attribute) and d.attr in {"setter", "getter", "deleter"} for d in node.decorator_list):
                        continue
                    assert node.name not in seen, f"{name}: {cls.name}.{node.name} defined at lines {seen[node.name]} and {node.lineno}"
                    seen[node.name] = node.lineno


def test_s10_media_extensions_defined_once():
    owners = []
    for path in sorted(PKG.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "MEDIA_EXTENSIONS" for t in node.targets):
                owners.append(path.name)
    assert len(owners) == 1, f"MEDIA_EXTENSIONS is defined in {owners}"
    for name in ("light_app.py", "light_file_browser.py"):
        text = (PKG / name).read_text(encoding="utf-8")
        assert re.search(r"from \.\w+ import [^\n]*MEDIA_EXTENSIONS", text), f"{name} does not import MEDIA_EXTENSIONS"


def test_s10_file_browser_filter_lists_every_supported_extension():
    from echo_ui.media_types import MEDIA_EXTENSIONS
    text = (PKG / "light_file_browser.py").read_text(encoding="utf-8")
    assert "*.mp3" not in text, "the browser's filter label still hard-codes extensions"
    from echo_ui import media_types
    label = media_types.MEDIA_FILTER_LABEL
    for ext in MEDIA_EXTENSIONS:
        assert f"*{ext}" in label, f"{ext} missing from the browser filter label"


def test_s10_filter_label_text_is_unchanged_from_v006():
    from echo_ui import media_types
    assert media_types.MEDIA_FILTER_LABEL == (
        "Media files (*.mp3 *.wav *.m4a *.aac *.flac *.ogg *.opus *.wma *.mp4 *.m4v "
        "*.mov *.avi *.mkv *.webm *.wmv *.mpeg *.mpg *.ts)")


def test_s10_vestigial_names_are_gone():
    for name in LIGHT_MODULES:
        text = (PKG / name).read_text(encoding="utf-8")
        for dead in DEAD_NAMES:
            assert dead not in text, f"{name} still contains {dead}"


def test_s10_no_unreachable_live_state():
    text = (PKG / "light_app.py").read_text(encoding="utf-8")
    assert '_light_state == "live"' not in text and "RECORDING" not in text, "the unreachable live-recording prompt is still there"


def test_s10_no_if_with_identical_branches():
    for name in LIGHT_MODULES:
        for node in ast.walk(_tree(name)):
            if isinstance(node, ast.If) and node.orelse and not (len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If)):
                body = [ast.dump(n) for n in node.body]
                other = [ast.dump(n) for n in node.orelse]
                assert body != other, f"{name} line {node.lineno}: if and else do the same thing"


def test_s10_no_statement_repeated_back_to_back():
    for name in LIGHT_MODULES:
        for node in ast.walk(_tree(name)):
            body = getattr(node, "body", None)
            if not isinstance(body, list):
                continue
            for a, b in zip(body, body[1:]):
                if isinstance(a, ast.Expr) and isinstance(a.value, ast.Call) and ast.dump(a) == ast.dump(b):
                    raise AssertionError(f"{name} line {b.lineno}: the same call is made twice in a row")


def test_s10_empty_paint_hooks_removed():
    for name in LIGHT_MODULES:
        text = (PKG / name).read_text(encoding="utf-8")
        for dead in ("_paint_empty_session_slots", "_paint_session_header"):
            assert dead not in text, f"{name} still has the empty hook {dead}"


def test_s10_window_class_docstring_is_a_docstring():
    cls = _classes(_tree("light_app.py"))[-1]
    assert cls.name == "EchoLightWindow"
    assert ast.get_docstring(cls), "EchoLightWindow has no class docstring (a string after an attribute is not one)"
    first = cls.body[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant), "the docstring must come first in the class"


def test_s10_escape_handler_takes_no_unused_argument():
    from echo_ui.light_app import EchoLightWindow
    params = list(inspect.signature(EchoLightWindow._handle_escape_press).parameters)
    assert params == ["self"], params


def test_s10_tracked_text_helpers_do_not_need_a_class():
    from echo_ui.light_shell import LightShell
    assert isinstance(inspect.getattr_static(LightShell, "_draw_tracked_text"), staticmethod)


def test_s10_light_scale_uses_one_min():
    text = (PKG / "light_app.py").read_text(encoding="utf-8")
    assert "min(1.32, min(" not in text.replace(" ", "")


# ---------------------------------------------------------------- S9: tests
def test_s9_only_current_tests_remain():
    names = sorted(p.name for p in HERE.glob("*.py"))
    for gone in ("static_validation.py", "model_catalog_validation.py", "diagnostic_visual_lock_validation.py",
                 "echo_light_fast_hardening_validation.py"):
        assert gone not in names, f"{gone} still ships"
    assert "shortcut_registry_validation.py" in names


def test_s9_no_test_reads_the_full_app_or_its_assets():
    banned = ["echo_ui/app.py", '"app.py"', "'app.py'", "brand_variants", "tpage_icon", "landing_section_background",
              "model_catalog", "Pillow", "from PIL"]
    for path in sorted(HERE.glob("*.py")):
        if path.name == "test_cleanup.py":
            continue
        text = path.read_text(encoding="utf-8")
        for token in banned:
            if path.name in {"test_strip.py", "test_shell.py"} and token in {"model_catalog", "brand_variants", "tpage_icon",
                                                                               "landing_section_background", '"app.py"', "'app.py'", "echo_ui/app.py"}:
                continue  # these two tests assert the removed things are gone
            assert token not in text, f"{path.name} still mentions {token}"


def test_s9_every_test_script_is_a_runnable_script_or_pytest_file():
    for path in sorted(HERE.glob("test_*.py")):
        text = path.read_text(encoding="utf-8")
        assert "def test_" in text, f"{path.name} has no tests"


# ---------------------------------------------------------------- S8: README
def _readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_s8_readme_mentions_no_full_app_features():
    text = _readme().lower()
    for banned in ("echo transcriber", "settings panel", "model picker", "model menu", "language menu", "upload bar",
                   "tabs", "live transcription", "view all", "render_diagnostics", "main.py",
                   "run_windows", "static_validation", "model_catalog"):
        assert banned not in text, f"README still mentions {banned!r}"
    assert not re.search(r"(?<![\w])app\.py", text), "README still mentions the full app's app.py"


def test_s8_readme_covers_install_run_output_escape_logs_selftest_and_tests():
    text = _readme()
    for needed in ("install_windows.bat", "run_echo_light.bat", "Documents\\Echo Light", "ESC", "logs", "echo.log",
                   "self_test_echo_light.bat", "tests", "VERSION.txt", "CHANGELOG.md", "faster-whisper"):
        assert needed in text, f"README does not mention {needed}"


def test_s8_readme_lists_the_supported_formats_from_the_code():
    from echo_ui.media_types import MEDIA_EXTENSIONS
    text = _readme()
    for ext in MEDIA_EXTENSIONS:
        assert ext.lstrip(".") in text, f"README omits supported format {ext}"


def test_s8_readme_names_every_test_script():
    text = _readme()
    for path in sorted(HERE.glob("test_*.py")) + [HERE / "shortcut_registry_validation.py"]:
        assert path.name in text, f"README does not list tests/{path.name}"


def test_s8_changelog_replaces_the_pass1_notes():
    assert not (ROOT / "ECHO_LIGHT_PASS1.md").exists()
    assert (ROOT / "CHANGELOG.md").is_file()


# ---------------------------------------------------------------- runner
TESTS = [obj for name, obj in sorted(globals().items()) if name.startswith("test_") and callable(obj)]

if __name__ == "__main__":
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
