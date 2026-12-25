from __future__ import annotations

import argparse
import logging
import struct
from pathlib import Path

from echo_ui.logging_setup import configure_logging

LOG_DIR = configure_logging()
LOG = logging.getLogger("echo.main")
ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

REQUIRED_ASSETS = {
    "background.png": True,
    "background_square.png": True,
    "window_minimize.png": True,
    "window_minimize_hover.png": True,
    "window_maximize.png": True,
    "window_maximize_hover.png": True,
    "window_restore.png": True,
    "window_restore_hover.png": True,
    "window_close.png": True,
    "window_close_hover.png": True,
    "app_icon.png": True,
    "brand_top_left.png": True,
}


def _png_info(path: Path) -> tuple[int, int, int]:
    data = path.read_bytes()[:33]
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    width, height, bit_depth, color_type = struct.unpack(">IIBB", data[16:26])
    return width, height, color_type


def self_test() -> int:
    failures: list[str] = []
    for name, needs_alpha in REQUIRED_ASSETS.items():
        path = ASSETS / name
        if not path.exists():
            failures.append(f"missing asset: {name}")
            continue
        try:
            width, height, color_type = _png_info(path)
            if width < 16 or height < 16:
                failures.append(f"asset too small: {name} = {width}x{height}")
            if needs_alpha and color_type not in (4, 6):
                failures.append(f"asset lacks alpha channel: {name}")
        except Exception as exc:
            failures.append(f"invalid asset {name}: {exc}")

    source = (ROOT / "echo_ui" / "app.py").read_text(encoding="utf-8")
    forbidden = [
        "FunctionPanel", "SessionPanel", "START LISTENING",
        "header_lockup",
    ]
    for token in forbidden:
        if token in source:
            failures.append(f"forbidden shell content present: {token}")

    for required in ["RECENT SESSIONS", "CAPTURE EVERY WORD", "ECHO", "TRANSCRIBER"]:
        if required not in source:
            failures.append(f"required approved shell content missing: {required}")

    if "setMask(" in source or "QRegion" in source:
        failures.append("hard native window mask found; rounded corners must use alpha")

    if failures:
        for item in failures:
            print("FAIL:", item)
            LOG.error("Self-test failure: %s", item)
        return 1

    print("Echo v0.0.1 Alpha background + interactive OS-bar self-test: PASS")
    print(f"Persistent logs: {LOG_DIR}")
    print(f"Render diagnostics: {LOG_DIR / 'render_diagnostics.log'}")
    LOG.info("v0.0.1 Alpha OS-bar self-test passed")
    return 0


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Echo Transcriber v0.0.1 Alpha")
    p.add_argument("--self-test", action="store_true")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if args.self_test:
        return self_test()
    try:
        from echo_ui.app import run
        return run()
    except Exception:
        LOG.exception("Echo GUI terminated with an exception")
        raise


if __name__ == "__main__":
    raise SystemExit(main())
