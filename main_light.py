from __future__ import annotations
import logging
import sys

if "--self-test" in sys.argv[1:]:
    from echo_ui.light_selftest import run_self_test
    raise SystemExit(run_self_test())

if "--transcribe-worker" in sys.argv[1:]:
    # The installed app has no separate Python, so it runs its own worker process.
    sys.argv.remove("--transcribe-worker")
    sys.stdout.reconfigure(encoding="utf-8")
    from echo_ui.transcribe_worker import main as run_worker
    raise SystemExit(run_worker())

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
