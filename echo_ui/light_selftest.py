"""Echo Light self-test: checks that the package is complete and its libraries import.

Run through main_light.py --self-test (or self_test_echo_light.bat). Nothing here opens
a window or touches the user's Documents folder.
"""
from __future__ import annotations

import hashlib
import importlib
import struct
from pathlib import Path

REQUIRED_MODULES = ["PyQt6.QtCore", "PyQt6.QtGui", "PyQt6.QtWidgets", "faster_whisper", "ctranslate2", "av", "numpy", "psutil"]

# Every asset Echo Light loads. The window buttons need an alpha channel.
REQUIRED_ASSETS = {
    "app_icon.png": False,
    "background_square.png": True,
    "landing_workspace_reference.png": False,
    "brand_top_left.png": True,
    "window_close.png": True,
    "window_close_hover.png": True,
    "window_maximize.png": True,
    "window_maximize_hover.png": True,
    "window_minimize.png": True,
    "window_minimize_hover.png": True,
    "window_restore.png": True,
    "window_restore_hover.png": True,
}

MANIFEST = "LOCKED_VISUAL_ASSETS.sha256"


def default_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _png_info(path: Path) -> tuple[int, int, int]:
    data = path.read_bytes()[:33]
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    return width, height, data[25]


def check_assets(root: Path | None = None) -> list[str]:
    assets = (root or default_root()) / "assets"
    problems: list[str] = []
    for name, needs_alpha in REQUIRED_ASSETS.items():
        path = assets / name
        if not path.is_file():
            problems.append(f"missing asset: {name}")
            continue
        try:
            width, height, color_type = _png_info(path)
        except Exception as exc:  # noqa: BLE001
            problems.append(f"invalid asset {name}: {exc}")
            continue
        if width < 16 or height < 16:
            problems.append(f"asset too small: {name} = {width}x{height}")
        if needs_alpha and color_type not in (4, 6):
            problems.append(f"asset lacks alpha channel: {name}")
    return problems


def check_manifest(root: Path | None = None) -> list[str]:
    root = root or default_root()
    manifest = root / MANIFEST
    if not manifest.is_file():
        return [f"missing {MANIFEST}"]
    problems: list[str] = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split(None, 1)
        path = root / rel.strip()
        if not path.is_file():
            problems.append(f"missing asset: {rel.strip()}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            problems.append(f"asset changed from the approved version: {rel.strip()}")
    return problems


def check_imports(modules: list[str] | None = None) -> list[str]:
    problems: list[str] = []
    for name in modules if modules is not None else REQUIRED_MODULES:
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001
            problems.append(f"cannot import {name}: {exc}")
    return problems


def run_self_test() -> int:
    problems = check_assets() + check_manifest() + check_imports()
    if not problems:
        try:
            import echo_ui.light_app  # noqa: F401
        except Exception as exc:  # noqa: BLE001
            problems.append(f"cannot import echo_ui.light_app: {exc}")
    for problem in problems:
        print("FAIL", problem)
    if problems:
        print(f"Echo Light self-test: FAIL ({len(problems)} problem(s))")
        return 1
    print("Echo Light self-test: PASS")
    return 0
