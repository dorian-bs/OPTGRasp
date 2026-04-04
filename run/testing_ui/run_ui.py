"""Interactive UI launcher entrypoint.

This file is intentionally minimal and delegates application composition
to the runtime package.
"""

import logging

from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event
from robot_grasp.ui.runtime.app import run_interactive_ui


logger = logging.getLogger(__name__)


def main() -> None:
    """Run interactive UI runtime."""

    configure_runtime_logging(component="interactive_ui")
    log_event(
        logger,
        logging.INFO,
        "interactive_ui_entrypoint_start",
        "Starting interactive UI runtime",
        entrypoint="run/testing_ui/run_ui.py",
    )
    run_interactive_ui()


__all__ = ["main"]


if __name__ == "__main__":
    main()
