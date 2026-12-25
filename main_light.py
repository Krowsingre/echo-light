from __future__ import annotations
import logging
from echo_ui.logging_setup import configure_logging

configure_logging()
LOG = logging.getLogger("echo.light.main")

if __name__ == "__main__":
    try:
        from echo_ui.light_app import run
        raise SystemExit(run())
    except Exception:
        LOG.exception("Echo Light terminated with an exception")
        raise
