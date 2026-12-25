"""Echo Light self-test: checks Light's own assets and imports.

Run with:  python main_light.py --self-test   (or self_test_echo_light.bat)
"""
from __future__ import annotations

import importlib
import struct
from pathlib import Path

# name -> must have an alpha channel
REQUIRED_ASSETS = {
    "app_icon.png": True,
    "background_square.png": True,
    "brand_top_left.png": True,
    "landing_workspace_reference.png": True,
    "window_minimize.png": True,
    "window_minimize_hover.png": True,
    "window_maximize.png": True,
    "window_maximize_hover.png": True,
    "window_restore.png": True,
    "window_restore_hover.png": True,
    "window_close.png": True,
    "window_close_hover.png": True,
}

REQUIRED_IMPORTS = (
    "PyQt6.QtWidgets",
    "faster_whisper",
    "psutil",
    "echo_ui.whisper_engine",
    "echo_ui.light_model",
    "echo_ui.light_app",
)


def _png_info(path: Path) -> tuple[int, int, int]:
    data = path.read_bytes()[:33]
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    width, height, _bit_depth, color_type = struct.unpack(">IIBB", data[16:26])
    return width, height, color_type


def check_assets(asset_dir: Path) -> list[str]:
    failures: list[str] = []
    for name, needs_alpha in REQUIRED_ASSETS.items():
        path = Path(asset_dir) / name
        if not path.exists():
            failures.append(f"missing asset: {name}")
            continue
        try:
            width, height, color_type = _png_info(path)
        except Exception as exc:
            failures.append(f"invalid asset {name}: {exc}")
            continue
        if width < 16 or height < 16:
            failures.append(f"asset too small: {name} = {width}x{height}")
        if needs_alpha and color_type not in (4, 6):
            failures.append(f"asset lacks alpha channel: {name}")
    return failures


def check_manifest(root: Path) -> list[str]:
    """Every shipped asset must match the hash recorded in LOCKED_VISUAL_ASSETS.sha256."""
    import hashlib
    manifest = Path(root) / "LOCKED_VISUAL_ASSETS.sha256"
    if not manifest.exists():
        return ["missing LOCKED_VISUAL_ASSETS.sha256"]
    failures: list[str] = []
    listed = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split(None, 1)
        rel = rel.strip()
        listed.add(Path(rel).name)
        path = Path(root) / rel
        if not path.exists():
            failures.append(f"manifest lists a missing file: {rel}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            failures.append(f"asset changed from the approved version: {rel}")
    for name in REQUIRED_ASSETS:
        if name not in listed:
            failures.append(f"asset not in manifest: {name}")
    return failures


def check_imports() -> list[str]:
    failures: list[str] = []
    for name in REQUIRED_IMPORTS:
        try:
            importlib.import_module(name)
        except Exception as exc:
            failures.append(f"cannot import {name}: {exc}")
    return failures


def run_self_test(asset_dir: Path, log_dir: Path | None = None) -> int:
    failures = check_assets(asset_dir) + check_manifest(Path(asset_dir).parent) + check_imports()
    if failures:
        for item in failures:
            print("FAIL:", item)
        return 1
    print("Echo Light self-test: PASS")
    try:
        from .light_model import find_local_model
        folder = find_local_model()
        print(f"Speech model: {'installed' if folder else 'NOT installed (run install_windows.bat)'}")
    except Exception as exc:
        print(f"Speech model: could not check ({exc})")
    if log_dir is not None:
        print(f"Logs: {log_dir}")
    return 0
