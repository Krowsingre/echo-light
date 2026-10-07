from __future__ import annotations

import sys
from pathlib import Path


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


ASSET_DIR = app_root() / "assets"


def asset(name: str) -> str:
    return str(ASSET_DIR / name)
