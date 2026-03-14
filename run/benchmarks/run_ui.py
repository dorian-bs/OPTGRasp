"""Interactive UI launcher entrypoint.

This file is intentionally minimal and delegates application composition
to the runtime package.
"""

from robot_grasp.ui.runtime.app import run_interactive_ui


def main() -> None:
    """Run interactive UI runtime."""

    run_interactive_ui()


__all__ = ["main"]


if __name__ == "__main__":
    main()
