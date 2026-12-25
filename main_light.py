from __future__ import annotations
import logging
import sys
from pathlib import Path
from echo_ui.logging_setup import configure_logging

LOG_DIR = configure_logging()
LOG = logging.getLogger("echo.light.main")
ROOT = Path(__file__).resolve().parent

if __name__ == "__main__":
    try:
        if "--self-test" in sys.argv[1:]:
            from echo_ui.light_selftest import run_self_test
            raise SystemExit(run_self_test(ROOT / "assets", LOG_DIR))
        from echo_ui.light_app import run
        raise SystemExit(run())
    except Exception:
        LOG.exception("Echo Light terminated with an exception")
        raise
