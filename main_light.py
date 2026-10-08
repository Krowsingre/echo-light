from __future__ import annotations
import logging
import sys

if "--self-test" in sys.argv[1:]:
    from echo_ui.light_selftest import run_self_test
    raise SystemExit(run_self_test())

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
