"""Interactive UI application entrypoint.

This module is the composition root for interactive runtime execution:
it restores persisted state defaults, starts the physics thread,
and launches the dashboard UI.
"""

from robot_grasp.ui.runtime.shared import SharedState
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.dashboard import UIManager
from robot_grasp.ui.dashboard.mixins.common import UICommonMixin
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds


def main() -> None:
    """Bootstrap and run the interactive UI + physics runtime pair."""

    state = SharedState()

    try:
        startup_profile = SharedState.get_last_used_profile() or "default_config"
        state.load_controller(startup_profile)
    except Exception:
        pass

    available_xmls = UICommonMixin.discover_xmls()
    if not available_xmls:
        raise RuntimeError("No XML files found under the project assets directory")

    last_xml = SharedState.get_last_used_xml()
    if isinstance(last_xml, str) and last_xml in available_xmls:
        state.xml_file = last_xml
    else:
        state.xml_file = available_xmls[0]

    state.set_last_used_xml(state.xml_file)
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(state.xml_file)
    state.scenario_id = "manual_hold"

    state.target_force = 0.0
    state.position_target = 0.0
    state.lift_target = 0.0

    physics_worker = PhysicsThread(state)
    physics_worker.start()

    ui = UIManager(state, available_xmls)
    ui.build()
    ui.run()


__all__ = ["main"]


if __name__ == "__main__":
    main()
