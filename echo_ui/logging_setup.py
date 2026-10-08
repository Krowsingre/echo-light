from __future__ import annotations

import faulthandler
import logging
import os
import sys
import traceback
from pathlib import Path
from typing import Optional, TextIO

_LOG_DIR: Optional[Path] = None
_NATIVE_FAULT_HANDLE: Optional[TextIO] = None


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def configure_logging() -> Path:
    """Start persistent logging before any GUI imports occur."""
    global _LOG_DIR, _NATIVE_FAULT_HANDLE
    if _LOG_DIR is not None:
        return _LOG_DIR

    log_dir = app_root() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    _LOG_DIR = log_dir

    log_file = log_dir / "echo.log"
    crash_file = log_dir / "crash.log"
    native_file = log_dir / "native_fault.log"

    log_format = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    logging.basicConfig(
        level=logging.INFO,
        format=log_format,
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
        force=True,
    )

    try:
        _NATIVE_FAULT_HANDLE = open(native_file, "a", encoding="utf-8")
        faulthandler.enable(file=_NATIVE_FAULT_HANDLE, all_threads=True)
    except Exception:
        logging.getLogger("echo.startup").exception("Could not enable native fault log")

    def _excepthook(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            with open(crash_file, "a", encoding="utf-8") as fh:
                fh.write("\n" + "=" * 80 + "\n")
                fh.write(text)
                fh.flush()
        except Exception:
            pass
        logging.getLogger("echo.crash").critical("Unhandled exception\n%s", text)
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook
    logging.getLogger("echo.startup").info(
        "Echo startup logging initialized | pid=%s | python=%s | cwd=%s",
        os.getpid(),
        sys.version.replace("\n", " "),
        os.getcwd(),
    )
    return log_dir


def log_dir() -> Path:
    return _LOG_DIR or configure_logging()
