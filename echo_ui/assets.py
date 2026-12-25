from __future__ import annotations

from pathlib import Path


def app_root() -> Path:
    # Also right in the installed app, where PyInstaller keeps this layout.
    return Path(__file__).resolve().parents[1]


ASSET_DIR = app_root() / "assets"


def asset(name: str) -> str:
    return str(ASSET_DIR / name)
