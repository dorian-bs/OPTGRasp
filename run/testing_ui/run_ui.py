"""Launch the interactive tactile grasp simulation dashboard.

Usage:
    python run/testing_ui/run_ui.py

Role in runtime architecture:
    Entry point for the full DearPyGui dashboard with physics simulation,
    sensor visualization, and optimization controls.
Key collaborators:
    - `robot_grasp.config.runtime_logging.configure_runtime_logging`
    - `robot_grasp.config.runtime_logging.log_event`
    - `robot_grasp.ui.runtime.app.run_interactive_ui`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


import logging

from robot_grasp.config.paths import ensure_dirs
from robot_grasp.config.runtime_logging import configure_runtime_logging, log_event
from robot_grasp.ui.runtime.app import run_interactive_ui


logger = logging.getLogger(__name__)


def main() -> None:
    """Run interactive UI runtime."""

    ensure_dirs()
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
