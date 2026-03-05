"""Legacy bench_lift entrypoint.

This benchmark flow is now configured directly in the interactive UI.
Use setup recipe: `bench_lift_ui.json`.
"""

from run_ui import main as launch_tuning_ui


def main() -> None:
    """Launch the interactive UI pre-oriented for bench-lift workflows."""

    print("[bench_lift] Moved to interactive UI setup.")
    print("[bench_lift] Open setup recipe 'bench_lift_ui.json' (or select scenario 'Bench Lift').")
    launch_tuning_ui()


if __name__ == "__main__":
    main()
